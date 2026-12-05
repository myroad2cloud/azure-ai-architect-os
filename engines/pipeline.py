"""Estimate pipeline.

python -m engines.pipeline prepare  synthetic-demo
python -m engines.pipeline estimate synthetic-demo
python -m engines.pipeline import   synthetic-demo <edited.xlsx>
python -m engines.pipeline verify   synthetic-demo <recalculated.xlsx>
python -m engines.pipeline rl        synthetic-demo
python -m engines.pipeline verify-rl synthetic-demo <recalculated RL.xlsx>
python -m engines.pipeline deck      synthetic-demo
"""

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from engines.commercial import summarise
from engines.deck import DeckInputs, build_deck
from engines.estimation import WorkBreakdownSpec, build_work_breakdown
from engines.excel import ImportRejected, WorkbookData, build_workbook, read_inputs, reconcile
from engines.model import Artifact, CanonicalVersion, Classification, CommercialInputs, RoleRate
from engines.rl import RlInputs, build_rl, reconcile_rl
from engines.scheduling import Schedule, ScheduledPosition, SolverSettings, build_problem, solve, validate_schedule
from engines.storage import EngagementStore, StorageError
from engines.storage.jsonio import canonical_bytes, parse_strict, sha256_bytes, write_atomic
from engines.validation.registry import Assumptions, RlProfile, load_yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSUMPTIONS = "config/registry/illustrative-assumptions.yaml"
WBS = "config/registry/synthetic-wbs.yaml"
RL_PROFILE = "config/registry/synthetic-rl-profile.yaml"
OUTPUT = "outputs/internal"


class PipelineError(Exception):
    pass


def input_files(repo: Path, engagement_id: str) -> tuple[Path, Path]:
    """An engagement with its own snapshot (workbench) uses it; others use the shared registry files."""
    own = repo / "engagements" / engagement_id / "workspace" / "snapshot"
    if (own / "assumptions.yaml").is_file() and (own / "wbs.yaml").is_file():
        return own / "assumptions.yaml", own / "wbs.yaml"
    return repo / ASSUMPTIONS, repo / WBS


def load_inputs(repo: Path, engagement_id: str):
    assumptions_path, wbs_path = input_files(repo, engagement_id)
    assumptions = Assumptions.model_validate(load_yaml(assumptions_path))
    spec = WorkBreakdownSpec.model_validate(load_yaml(wbs_path))
    if spec.engagement_id != engagement_id:
        raise PipelineError(f"{wbs_path.name} belongs to {spec.engagement_id}, not {engagement_id}")
    # Line endings are normalised so the hash does not depend on how Git checked the files out.
    digest = hashlib.sha256()
    for path in (assumptions_path, wbs_path):
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return assumptions, spec, digest.hexdigest()


def estimate_stem(version: int, inputs_hash: str) -> str:
    """One name per canonical version and input files, so changed inputs never overwrite an estimate."""
    return f"estimate-v{version:04d}-{inputs_hash[:8]}"


def prepare(store: EngagementStore, assumptions: Assumptions) -> int:
    """Copy the confirmed illustrative commercial values into a new canonical version."""
    current = store.load_current()
    if current.commercial is not None:
        raise PipelineError(f"version {current.version} already has commercial inputs")
    if assumptions.status != "confirmed":
        raise PipelineError("assumptions are not confirmed")
    policy = assumptions.policy
    commercial = CommercialInputs(
        currency=assumptions.currency,
        provisional=True,
        source=f"{assumptions.id}, confirmed by delegation in {assumptions.confirmed_by_approval}; made-up values",
        rates=tuple(RoleRate(role=r.role, cost=r.cost, bill=r.bill) for r in assumptions.day_rates),
        contingency_rate=policy.contingency_rate,
        target_gross_margin=policy.target_gross_margin,
        minimum_gross_margin=policy.minimum_gross_margin,
    )
    return next_version(store, current, commercial, "Add illustrative commercial inputs").version


def next_version(store: EngagementStore, current: CanonicalVersion, commercial: CommercialInputs, reason: str):
    parent = store.manifest().current.sha256
    updated = current.model_copy(
        update={
            "schema_version": "0.2.0",
            "version": current.version + 1,
            "parent_sha256": parent,
            "created_at": datetime.now(UTC).replace(microsecond=0),
            "change_reason": reason,
            "commercial": commercial,
        }
    )
    return store.commit(updated)


def price(problem, schedule, commercial: CommercialInputs):
    return summarise(
        problem,
        schedule,
        cost_rates={r.role: Decimal(r.cost) for r in commercial.rates},
        bill_rates={r.role: Decimal(r.bill) for r in commercial.rates},
        contingency_rate=Decimal(commercial.contingency_rate),
        target_margin=Decimal(commercial.target_gross_margin),
        minimum_margin=Decimal(commercial.minimum_gross_margin),
    )


def checked_solve(problem, settings: SolverSettings) -> tuple[Schedule, list[str]]:
    schedule = solve(problem, settings)
    if not schedule.solved:
        return schedule, []
    violations, unknowns = validate_schedule(problem, schedule)
    if violations:
        raise PipelineError(f"independent validation failed: {violations[:5]}")
    return schedule, unknowns


def scenario_row(name: str, schedule: Schedule, summary=None, note: str = "") -> dict:
    row = {
        "scenario": name,
        "status": schedule.status,
        "note": note or "; ".join(schedule.blockers[:3]),
        "run": schedule.report,  # solver settings and stage results of this run, so they need not be inferred
        "method": (
            "same plan repriced"
            if name == "rate-increase"
            else "capacity pre-check, no solver run"
            if schedule.report.get("proof") == "capacity pre-check"
            else "reoptimized"
        ),
    }
    if summary is None:
        return row
    row["gap"] = schedule.report["stages"][0].get("gap")
    return {
        **row,
        "positions": summary.unique_positions,
        "peak": summary.peak_headcount,
        "committed_days": summary.committed_days,
        "unused_hours": summary.unused_hours,
        "last_week": summary.last_week + 1,
        "total_cost": summary.total_cost,
        "target_price": summary.target_price,
        "tm_margin": summary.tm_margin,
    }


def run_scenarios(assumptions, spec, commercial, baseline_problem, baseline, summary, settings) -> list[dict]:
    rates = {r.role: Decimal(r.cost) for r in commercial.rates}
    rows = [scenario_row("baseline", baseline, summary, "reference")]

    raised = commercial.model_copy(
        update={
            "rates": tuple(
                r.model_copy(update={"cost": str((Decimal(r.cost) * Decimal("1.05")).quantize(Decimal("0.01")))})
                for r in commercial.rates
            )
        }
    )
    rows.append(
        scenario_row(
            "rate-increase",
            baseline,
            price(baseline_problem, baseline, raised),
            "cost rates +5%; baseline schedule repriced, price is recalculated at target margin",
        )
    )

    work = build_work_breakdown(spec, assumptions)
    landing_zone = next(t.spec.id for t in work.tasks if t.spec.phase == "landing-zone")
    ready = max(w for p in baseline.positions for (task, w) in p.work if task == landing_zone)
    waiting = {t.spec.id: ready + 1 + 4 for t in work.tasks if landing_zone in t.spec.depends_on}
    variants = [
        ("productivity-reduction", work, {"productivity": Decimal("0.70")}, "productivity factor 0.70"),
        ("delay", work, {"earliest_weeks": waiting}, "landing zone ready four weeks late"),
        ("scope-increase", build_work_breakdown(spec, assumptions, Decimal("1.10")), {}, "quantities +10%"),
    ]
    for name, variant, options, note in variants:
        problem = build_problem(variant, assumptions, rates, **options)
        schedule, _ = checked_solve(problem, settings)
        if schedule.solved:
            priced = price(problem, schedule, commercial)
            # Only adds restrictions to the baseline, so a cheaper plan proves the baseline was not the cheapest.
            if name == "delay" and priced.total_cost < summary.total_cost:
                note += (
                    f". WARNING: {summary.total_cost - priced.total_cost} cheaper than the baseline, which is "
                    "therefore not the cheapest plan; scenario differences are unreliable"
                )
            rows.append(scenario_row(name, schedule, priced, note))
        else:
            rows.append(scenario_row(name, schedule, note=f"{note}. " + "; ".join(schedule.blockers[:3])))
    return rows


def estimate(repo: Path, store: EngagementStore, settings: SolverSettings, scenarios: bool = True) -> dict:
    assumptions, spec, inputs_hash = load_inputs(repo, store.engagement_id)
    snapshot = store.load_current()
    if snapshot.commercial is None:
        raise PipelineError("no commercial inputs; run `prepare` first")
    version = snapshot.version
    stem = estimate_stem(version, inputs_hash)
    record_path = store.resolve(f"{OUTPUT}/{stem}.json")
    book_path = store.resolve(f"{OUTPUT}/{stem}.xlsx")
    if record_path.exists() or book_path.exists():
        raise PipelineError(f"an estimate for version {version} with these inputs already exists; not overwritten")

    work = build_work_breakdown(spec, assumptions)
    rates = {r.role: Decimal(r.cost) for r in snapshot.commercial.rates}
    problem = build_problem(work, assumptions, rates)
    schedule, unknowns = checked_solve(problem, settings)
    if not schedule.solved:
        raise PipelineError(f"no schedule ({schedule.status}): " + "; ".join(schedule.blockers))
    summary = price(problem, schedule, snapshot.commercial)
    rows = (
        run_scenarios(assumptions, spec, snapshot.commercial, problem, schedule, summary, settings)
        if scenarios
        else [scenario_row("baseline", schedule, summary, "reference")]
    )
    # Plain numbers, so a workbook rebuilt from the stored record is identical. Display values only.
    rows = [{k: float(v) if isinstance(v, Decimal) else v for k, v in row.items()} for row in rows]

    content_hash = store.manifest().current.sha256
    data = WorkbookData(
        store.engagement_id,
        version,
        content_hash,
        inputs_hash,
        snapshot.commercial,
        work,
        problem,
        schedule,
        summary,
        tuple(rows),
    )
    book_path.parent.mkdir(parents=True, exist_ok=True)
    build_workbook(data, book_path)
    record = {
        "engagement_id": store.engagement_id,
        "version": version,
        "content_sha256": content_hash,
        "inputs_sha256": inputs_hash,
        "schedule": {
            "status": schedule.status,
            "report": schedule.report,
            "positions": [
                {
                    "position_id": p.position_id,
                    "weeks": list(p.weeks),
                    "work": [[t, w, u] for (t, w), u in sorted(p.work.items())],
                }
                for p in schedule.positions
            ],
        },
        "scenarios": rows,
        "summary": json.loads(json.dumps(asdict(summary), default=str)),
        "unverified": unknowns,
    }
    write_atomic(record_path, canonical_bytes(record), overwrite=False)
    artifact_number = len(list(book_path.parent.glob("*.artifact.json"))) + 1
    artifact = Artifact(
        id=f"ART-{artifact_number:03d}",
        engagement_id=store.engagement_id,
        path=f"{OUTPUT}/{book_path.name}",
        audience="internal",
        canonical_version=version,
        content_sha256=content_hash,
        artifact_sha256=sha256_bytes(book_path.read_bytes()),
        tool_version=f"engines 0.2.0; {schedule.report['solver']}",
        classification=Classification.INTERNAL,
        created_at=datetime.now(UTC),
    )
    # Kept beside the workbook: generated files travel, and are ignored by Git, together.
    manifest_path = store.resolve(f"{OUTPUT}/{stem}.artifact.json")
    write_atomic(manifest_path, canonical_bytes(artifact.model_dump(mode="json")), overwrite=False)
    return {"data": data, "workbook": book_path, "unverified": unknowns}


def load_estimate(repo: Path, store: EngagementStore) -> WorkbookData:
    """Rebuild the current estimate from its record. Fails if anything it depends on changed."""
    assumptions, spec, inputs_hash = load_inputs(repo, store.engagement_id)
    snapshot = store.load_current()
    path = store.resolve(f"{OUTPUT}/{estimate_stem(snapshot.version, inputs_hash)}.json")
    if not path.exists():
        if any(path.parent.glob(f"estimate-v{snapshot.version:04d}-*.json")):
            raise PipelineError("the estimate is stale: input files changed; run `estimate`")
        raise PipelineError(f"no estimate for current version {snapshot.version}; run `estimate`")
    record = parse_strict(path.read_bytes())
    current = store.manifest().current.sha256
    if record["content_sha256"] != current or record["inputs_sha256"] != inputs_hash:
        raise PipelineError("the estimate is stale: canonical content or input files changed")
    work = build_work_breakdown(spec, assumptions)
    rates = {r.role: Decimal(r.cost) for r in snapshot.commercial.rates}
    problem = build_problem(work, assumptions, rates)
    schedule = Schedule(
        record["schedule"]["status"],
        tuple(
            ScheduledPosition(p["position_id"], tuple(p["weeks"]), {(t, w): u for t, w, u in p["work"]})
            for p in record["schedule"]["positions"]
        ),
        record["schedule"]["report"],
    )
    violations, _ = validate_schedule(problem, schedule)
    if violations:
        raise PipelineError(f"stored schedule fails validation: {violations[:5]}")
    summary = price(problem, schedule, snapshot.commercial)
    return WorkbookData(
        store.engagement_id,
        snapshot.version,
        current,
        inputs_hash,
        snapshot.commercial,
        work,
        problem,
        schedule,
        summary,
        tuple(record["scenarios"]),
    )


def resource_loading(repo: Path, store: EngagementStore) -> dict:
    """Write the resource loading workbook for the current estimate. Never overwrites."""
    data = load_estimate(repo, store)
    assumptions, _, inputs_hash = load_inputs(repo, store.engagement_id)
    profile_bytes = (repo / RL_PROFILE).read_bytes().replace(bytes((13, 10)), bytes((10,)))
    profile = RlProfile.model_validate(load_yaml(repo / RL_PROFILE))
    profile_hash = hashlib.sha256(profile_bytes).hexdigest()
    stem = f"rl-v{data.version:04d}-{inputs_hash[:8]}-{profile_hash[:8]}"
    path = store.resolve(f"{OUTPUT}/{stem}.xlsx")
    if path.exists():
        raise PipelineError(f"{path.name} already exists; it is not overwritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    layout = build_rl(RlInputs(data, assumptions, profile, profile_hash), path)
    artifact_path = store.resolve(f"{OUTPUT}/{stem}.artifact.json")
    number = len(list(path.parent.glob("*.artifact.json"))) + 1
    artifact = Artifact(
        id=f"ART-{number:03d}",
        engagement_id=store.engagement_id,
        path=f"{OUTPUT}/{path.name}",
        audience="internal",
        canonical_version=data.version,
        content_sha256=data.content_sha256,
        artifact_sha256=sha256_bytes(path.read_bytes()),
        tool_version=f"engines 0.2.0; resource loading; profile {profile.status}",
        classification=Classification.INTERNAL,
        created_at=datetime.now(UTC),
    )
    write_atomic(artifact_path, canonical_bytes(artifact.model_dump(mode="json")), overwrite=False)
    return {"workbook": path, "layout": layout, "data": data}


def solution_deck(repo: Path, store: EngagementStore) -> dict:
    """Write the solution deck for the current estimate. Never overwrites."""
    data = load_estimate(repo, store)
    assumptions, _, inputs_hash = load_inputs(repo, store.engagement_id)
    profile_bytes = (repo / RL_PROFILE).read_bytes().replace(bytes((13, 10)), bytes((10,)))
    profile = RlProfile.model_validate(load_yaml(repo / RL_PROFILE))
    profile_hash = hashlib.sha256(profile_bytes).hexdigest()
    stem = estimate_stem(data.version, inputs_hash)
    path = store.resolve(f"{OUTPUT}/deck-v{data.version:04d}-{inputs_hash[:8]}-{profile_hash[:8]}.pptx")
    if path.exists():
        raise PipelineError(f"{path.name} already exists; it is not overwritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    result = build_deck(DeckInputs(data, assumptions, profile, stem), path)
    number = len(list(path.parent.glob("*.artifact.json"))) + 1
    artifact = Artifact(
        id=f"ART-{number:03d}",
        engagement_id=store.engagement_id,
        path=f"{OUTPUT}/{path.name}",
        audience="internal",
        canonical_version=data.version,
        content_sha256=data.content_sha256,
        artifact_sha256=sha256_bytes(path.read_bytes()),
        tool_version="engines 0.2.0; solution deck; python-pptx 1.0.2",
        classification=Classification.INTERNAL,
        created_at=datetime.now(UTC),
    )
    write_atomic(path.with_suffix(".artifact.json"), canonical_bytes(artifact.model_dump(mode="json")), overwrite=False)
    return {"deck": path, **result}


def import_workbook(repo: Path, store: EngagementStore, path: Path) -> int | None:
    """Create a new version from edited inputs. Returns None when nothing changed."""
    base = load_estimate(repo, store)
    commercial = read_inputs(path, base)

    def numbers(value: CommercialInputs):
        settings = (value.contingency_rate, value.target_gross_margin, value.minimum_gross_margin)
        return [Decimal(v) for v in settings] + [(r.role, Decimal(r.cost), Decimal(r.bill)) for r in value.rates]

    if numbers(commercial) == numbers(base.commercial):
        return None
    digest = sha256_bytes(path.read_bytes())
    reason = f"Import commercial inputs from workbook {path.name} (sha256 {digest})"
    return next_version(store, store.load_current(), commercial, reason).version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prepare", "estimate", "import", "verify", "rl", "verify-rl", "deck"))
    parser.add_argument("engagement")
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--time-limit", type=float, default=300.0, help="solver limit per stage")
    parser.add_argument("--no-scenarios", action="store_true")
    args = parser.parse_args(argv)
    try:
        store = EngagementStore(REPO_ROOT / "engagements", args.engagement)
        if args.command == "prepare":
            assumptions, _, _ = load_inputs(REPO_ROOT, args.engagement)
            print(f"created canonical version {prepare(store, assumptions)}")
        elif args.command == "estimate":
            settings = SolverSettings(
                deterministic_time_per_stage=args.time_limit, wall_time_per_stage=args.time_limit * 1.5
            )
            result = estimate(REPO_ROOT, store, settings, scenarios=not args.no_scenarios)
            data = result["data"]
            stage = data.schedule.report["stages"][0]
            print(f"schedule: {data.schedule.status}, cost gap {stage['gap']:.1%}")
            for row in data.scenarios:
                print(f"  {row['scenario']:24} {row['status']:28} total cost {row.get('total_cost', '-')}")
                if "WARNING" in row["note"]:
                    print("    " + row["note"][row["note"].index("WARNING") :])
            print(f"not verified: {len(result['unverified'])} availability checks (no named people)")
            print(f"workbook: {result['workbook']}")
        elif args.command == "rl":
            result = resource_loading(REPO_ROOT, store)
            print(f"resource loading workbook: {result['workbook']}")
            print("recalculate it with scripts/recalculate.ps1, then run verify-rl on the calculated copy")
        elif args.command == "deck":
            result = solution_deck(REPO_ROOT, store)
            print(f"solution deck: {result['deck']} ({result['slides']} slides)")
        else:
            if args.file is None:
                parser.error(f"{args.command} needs a workbook path")
            if args.command == "import":
                version = import_workbook(REPO_ROOT, store, args.file)
                stale = "earlier approvals and estimates are stale. Run `estimate`."
                print(
                    "no input changes; nothing imported"
                    if version is None
                    else f"created canonical version {version}; {stale}"
                )
            else:
                check = reconcile_rl if args.command == "verify-rl" else reconcile
                problems = check(args.file, load_estimate(REPO_ROOT, store))
                for problem in problems:
                    print(f"FAIL  {problem}")
                print("PASS  workbook reconciles with the engine" if not problems else f"{len(problems)} problem(s)")
                return 1 if problems else 0
    except (PipelineError, ImportRejected, StorageError, ValueError) as error:
        print(f"BLOCKED  {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
