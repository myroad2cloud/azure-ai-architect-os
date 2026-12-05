"""Public data for the Pre-Sales Tools Hub, built from one saved snapshot.

    python -m engines.workbench.hubdata build --engagement hub-case --snapshot SNAP-002 [--out site/tools/data]
    python -m engines.workbench.hubdata check [--dir site/tools/data]

Synthetic data only. The fixture is an explicit allowlist: a field is public only if it is named here. Day rates,
margins, idle cost, per-position cost, delivery cost components, review notes and the engagement folder never are.
Authoritative figures stay in the saved snapshot (Python); the browser only reads this file.

The links from a requirement to a decision, a gate and work packages are NOT recorded in the engagement data. They
come from `fixtures/hub/trace-map.yaml`, are labelled as curated demo links, and are checked against the snapshot.
"""

import argparse
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import yaml

from engines.staffing import Position, Row, validate_plan
from engines.workbench.bidpack_data import restricted
from engines.workbench.workspace import REPO_ROOT

FIXTURE_VERSION = 1
TRACE_MAP = REPO_ROOT / "fixtures" / "hub" / "trace-map.yaml"
OUT_DIR = REPO_ROOT / "site" / "tools" / "data"
RL_PROFILE = REPO_ROOT / "config" / "registry" / "synthetic-rl-profile.yaml"
STAFFING_CASES = REPO_ROOT / "fixtures" / "hub" / "staffing-cases.json"
STAFFING_CASES_FILE = "staffing-cases.json"
PRACTICE_CSV, PUBLISHED_CSV = "practice-example.csv", "published-staffing.csv"

CASE_FILE, CLAIMS_FILE = "case.json", "claims.json"
SOURCE_NOTE = "Synthetic engagement. Every name, figure and date is made up."
TRACE_NOTE = (
    "Curated demo links proposed by Claude Code. "
    "They are not recorded in the source data and have not been reviewed by a person."
)
CLAIM_NOTE = "AI-assisted draft. No person has reviewed these verdicts."
OPEN_QUESTION = (
    "No fetched Microsoft Learn source supports or contradicts this statement yet. "
    "Confirm it with the customer or find a source."
)
LEARN = re.compile(r"^https://learn\.microsoft\.com/")
EVIDENCE_EXTRACT_LIMIT = 500

CASE_KEYS = {
    "fixture_version", "kind", "source", "notes", "engagement", "headline", "calendar", "metrics", "weekly_headcount",
    "weeks", "week_info", "requirements", "decisions", "open_decisions", "gates", "work_packages", "positions", "roles",
    "scenarios", "scope_exclusions", "artifact_kinds",
}  # fmt: skip
CLAIMS_KEYS = {"fixture_version", "kind", "source", "notes", "claims"}
CLAIM_KEYS = {
    "id", "original", "locator", "verdict", "stated_as", "conditions", "proposed_wording", "open_question",
    "applicability", "evidence", "affects", "review",
}  # fmt: skip


# ----- reading the saved snapshot -----
def load_snapshot(engagement: str, snapshot_id: str, root: Path = REPO_ROOT) -> tuple[dict, dict]:
    base = root / "engagements" / engagement / "workspace"
    snap = json.loads((base / "exports" / f"{snapshot_id}.json").read_text(encoding="utf-8"))
    pack = yaml.safe_load((base / "snapshot" / "pack.yaml").read_text(encoding="utf-8"))
    return snap, pack


def load_week_info(engagement: str, root: Path = REPO_ROOT) -> list[dict]:
    """Calendar capacity per plan week, from the engine's own calendar code (holidays reduce capacity, not staffing)."""
    from engines.scheduling.problem import build_weeks, calendar_from
    from engines.validation.registry import Assumptions

    path = root / "engagements" / engagement / "workspace" / "snapshot" / "assumptions.yaml"
    assumptions = Assumptions.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    working = len(assumptions.calendar.working_weekdays)
    out = []
    for w in build_weeks(assumptions, calendar_from(assumptions)):
        out.append(
            {
                "week": w.index + 1,
                "monday": w.monday.isoformat(),
                "working_days": working,
                "committed_days": w.committed_days,
                "reduced": w.committed_days < working,
                "change_freeze": not w.cutover_allowed,
            }
        )
    return out


def load_trace(path: Path = TRACE_MAP) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def role_labels(path: Path = RL_PROFILE) -> dict[str, str]:
    roles = yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]
    return {role: entry["label"] for role, entry in roles.items()}


def peak_weeks(weekly: list[int]) -> list[int]:
    top = max(weekly, default=0)
    return [i + 1 for i, n in enumerate(weekly) if n == top and top > 0]


# ----- building -----
def build_case(snap: dict, pack: dict, trace: dict, labels: dict[str, str], week_info: list[dict]) -> dict:
    metrics = snap["estimate"]["metrics"]
    weeks = len(snap["estimate"]["weekly_headcount"])
    follows = {g["id"]: list(g.get("follows", [])) for g in pack["gates"]}
    accepted = {d["id"]: d for d in snap["decisions"] if d.get("state") == "accepted"}
    wp_positions: dict[str, list[str]] = {}
    for p in snap["positions"]:
        for wp in p["work_packages"]:
            wp_positions.setdefault(wp, []).append(p["position_id"])

    requirements = []
    for r in snap["requirements"]:
        link = trace["requirements"].get(r["id"], {})
        decision = link.get("decision")
        gate = link.get("gate")
        wps = list(link.get("work_packages", []))
        claims = list(link.get("claims", []))
        missing = []
        if not decision:
            missing.append("decision")
        if not gate:
            missing.append("gate")
        if not wps:
            missing.append("work package")
        if len(missing) == 3 and not link.get("via") and not claims:
            status = "missing"
        elif not missing and decision in accepted:
            status = "traced"
        else:
            status = "partial"
        requirements.append(
            {
                "id": r["id"],
                "text": r["text"],
                "source": r["location"],
                "mandatory": r["mandatory"],
                "review_status": r["status"],
                "trace_status": status,
                "decision": decision,
                "gate": gate,
                "work_packages": wps,
                "claims": claims,
                "missing": missing,
                "via": link.get("via", ""),
                "open_decision": link.get("open_decision", ""),
                "note": link.get("note", ""),
            }
        )

    hours_total = float(metrics["assigned_hours"])
    work_packages = []
    for w in snap["work_packages"]:
        work_packages.append(
            {
                "id": w["id"],
                "description": w["description"],
                "phase": w["phase"],
                "deliverable": w["deliverable"],
                "acceptance": w["acceptance"],
                "role": labels.get(w["role"], w["role"]),
                "role_id": w["role"],
                "quantity": w["quantity"],
                "hours": w["hours"],
                "share_of_effort": round(w["hours"] / hours_total, 4),
                "first_week": w["first_week"],
                "last_week": w["last_week"],
                "start": w["start"],
                "end": w["end"],
                "positions": sorted(wp_positions.get(w["id"], [])),
                "gates": sorted(g for g, wps in follows.items() if w["id"] in wps),
            }
        )

    positions = []
    for p in sorted(snap["positions"], key=lambda x: x["position_id"]):
        row = [1 if p["first_week"] <= i + 1 <= p["last_week"] else 0 for i in range(weeks)]
        positions.append(
            {
                "id": p["position_id"],
                "role": labels.get(p["role"], p["role"]),
                "role_id": p["role"],
                "weeks": row,
                "work_packages": list(p["work_packages"]),
            }
        )

    scenarios = []
    for s in snap["estimate"]["scenarios"]:
        run = s.get("run") or {}
        proven = s["status"] == "infeasible" and bool(run.get("proof"))
        scenarios.append(
            {
                "id": s["scenario"],
                "changed_input": s["changed_input"],
                "method": s["method"],
                "status": s["status"],
                "status_label": "Proven infeasible under the weekly migration limits" if proven else s["status"],
                "gap": s.get("gap"),
                "total_cost": s.get("total_cost"),
                "currency": snap["labour"]["currency"],
                "run": {
                    "solver": run.get("solver"),
                    "seed": run.get("seed"),
                    "deterministic_time_per_stage": run.get("deterministic_time_per_stage"),
                    "wall_time_per_stage_seconds": run.get("wall_time_per_stage_seconds"),
                    "workers": run.get("workers"),
                    "proof": run.get("proof"),
                    "stages": len(run.get("stages") or []),
                },
            }
        )

    weekly = list(snap["estimate"]["weekly_headcount"])
    return {
        "fixture_version": FIXTURE_VERSION,
        "kind": "case-data",
        "source": {
            "snapshot_id": snap["id"],
            "snapshot_sha256": snap["sha256"],
            "canonical_version": snap["canonical"]["version"],
            "created_at": snap["created_at"],
            "pack": snap["pack"],
            "status": "DRAFT: not approved for issue",
        },
        "notes": {
            "synthetic": SOURCE_NOTE,
            "trace": TRACE_NOTE,
            "money": "Money per work package and per position is not published.",
        },
        "engagement": {"title": snap["engagement"]["title"], "customer_label": snap["engagement"]["customer_label"]},
        "headline": {
            "weeks": metrics["last_week"],
            "peak_team": metrics["peak_concurrent_staffing"],
            "positions": metrics["total_positions"],
            "assigned_hours": hours_total,
            "price": snap["labour"]["target_price"],
            "currency": snap["labour"]["currency"],
        },
        "calendar": snap["calendar"],
        "metrics": {
            "peak_weeks": peak_weeks(weekly),
            "total_positions": metrics["total_positions"],
            "last_week": metrics["last_week"],
        },
        "weekly_headcount": weekly,
        "weeks": weeks,
        "week_info": week_info,
        "requirements": requirements,
        "decisions": [
            {k: d[k] for k in ("id", "point", "option", "summary", "state")} | {"controls": list(d["controls"])}
            for d in snap["decisions"]
        ],
        "open_decisions": [g["text"] for g in snap["open_gaps"] if g["kind"] == "decision"],
        "gates": [
            {
                "id": g["id"],
                "name": g["name"],
                "owner": g["approver"],
                "exit": list(g["exit"]),
                "follows": follows.get(g["id"], []),
            }
            for g in snap["gates"]
        ],
        "work_packages": work_packages,
        "positions": positions,
        "roles": sorted({p["role"] for p in positions}),
        "scenarios": scenarios,
        "scope_exclusions": list(snap["excluded"]),
        "artifact_kinds": list(trace.get("artifacts", [])),
    }


def _short(text: str, limit: int = EVIDENCE_EXTRACT_LIMIT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def build_claims(snap: dict) -> dict:
    claims = []
    for c in snap["claims"]:
        verdict = c["verdict"]
        unverified = verdict not in ("Verified", "Verified with conditions", "Contradicted")
        claims.append(
            {
                "id": c["id"],
                "original": c["original"],
                "locator": c["locator"],
                "verdict": verdict,
                "stated_as": "corrected" if verdict == "Contradicted" else ("confirmed" if not unverified else "open"),
                "conditions": c["conditions"],
                "proposed_wording": "" if unverified else c["correction"],
                "open_question": OPEN_QUESTION if unverified else "",
                "applicability": dict(c["applicability"]),
                "evidence": [
                    {
                        "title": e["title"],
                        "url": e["url"],
                        "section": e["section"],
                        "extract": _short(e["extract"]),
                        "fetched": bool(e["fetched"]),
                        "retrieved_at": e["retrieved_at"],
                    }
                    for e in c["evidence"]
                ],
                "affects": dict(c["affects"]),
                "review": "AI-assisted draft, not a person's review"
                if c["reviewer_kind"] == "ai-assistant"
                else "Not reviewed",
            }
        )
    return {
        "fixture_version": FIXTURE_VERSION,
        "kind": "claims-data",
        "source": {"snapshot_id": snap["id"], "snapshot_sha256": snap["sha256"]},
        "notes": {"synthetic": SOURCE_NOTE, "review": CLAIM_NOTE},
        "claims": claims,
    }


# ----- validating -----
def validate(case: dict, claims: dict, snap: dict | None = None) -> list[str]:
    """Problems that would make the fixture unsafe or misleading. Each names the record. Empty means it passed."""
    out: list[str] = []
    if set(case) != CASE_KEYS:
        out.append(f"case.json fields differ from the allowlist: {sorted(set(case) ^ CASE_KEYS)}")
    if set(claims) != CLAIMS_KEYS:
        out.append(f"claims.json fields differ from the allowlist: {sorted(set(claims) ^ CLAIMS_KEYS)}")
    for doc, name in ((case, CASE_FILE), (claims, CLAIMS_FILE)):
        if doc.get("fixture_version") != FIXTURE_VERSION:
            out.append(f"{name}: unsupported fixture_version {doc.get('fixture_version')!r}")
    if out:
        return out

    ids: dict[str, set[str]] = {}
    for key in ("requirements", "decisions", "gates", "work_packages", "positions", "scenarios"):
        values = [x["id"] for x in case[key]]
        if len(values) != len(set(values)):
            out.append(f"{key}: duplicate ID")
        ids[key] = set(values)
    claim_ids = [c["id"] for c in claims["claims"]]
    if len(claim_ids) != len(set(claim_ids)):
        out.append("claims: duplicate ID")
    if case["source"]["snapshot_sha256"] != claims["source"]["snapshot_sha256"]:
        out.append("case.json and claims.json come from different snapshots")

    # every link resolves
    accepted = {d["id"] for d in case["decisions"] if d["state"] == "accepted"}
    gate_follows = {g["id"]: set(g["follows"]) for g in case["gates"]}
    for r in case["requirements"]:
        rid = r["id"]
        if r["decision"] and r["decision"] not in ids["decisions"]:
            out.append(f"{rid}: decision {r['decision']} does not exist")
        if r["gate"] and r["gate"] not in ids["gates"]:
            out.append(f"{rid}: gate {r['gate']} does not exist")
        for wp in r["work_packages"]:
            if wp not in ids["work_packages"]:
                out.append(f"{rid}: work package {wp} does not exist")
        for cl in r["claims"]:
            if cl not in claim_ids:
                out.append(f"{rid}: claim {cl} does not exist")
        if r["trace_status"] == "traced":
            if r["decision"] not in accepted:
                out.append(f"{rid}: traced, but its decision is not accepted")
            if not gate_follows.get(r["gate"], set()) & set(r["work_packages"]):
                out.append(f"{rid}: gate {r['gate']} follows none of {r['work_packages']}")
        if r["trace_status"] == "missing" and (r["decision"] or r["gate"] or r["work_packages"]):
            out.append(f"{rid}: marked missing but has a link")
    for wp in case["work_packages"]:
        for pid in wp["positions"]:
            if pid not in ids["positions"]:
                out.append(f"{wp['id']}: position {pid} does not exist")
    for g in case["gates"]:
        for wp in g["follows"]:
            if wp not in ids["work_packages"]:
                out.append(f"{g['id']}: work package {wp} does not exist")

    # staffing: the same independent validator the engine uses, then reconcile the headcount
    weeks = case["weeks"]
    rows = [
        Row(Position(p["id"], p["role_id"], p["role_id"], frozenset({p["role_id"]})), tuple(p["weeks"]))
        for p in case["positions"]
    ]
    for v in validate_plan(rows, weeks):
        out.append(f"{', '.join(v.position_ids)}: {v.code} {v.detail}")
    info = case["week_info"]
    if len(info) != weeks or [w["week"] for w in info] != list(range(1, weeks + 1)):
        out.append("week_info does not cover every plan week once, in order")
    for w in info:
        if not 0 <= w["committed_days"] <= w["working_days"] or w["reduced"] != (
            w["committed_days"] < w["working_days"]
        ):
            out.append(f"week_info: week {w['week']} has inconsistent capacity")
    counted = [sum(p["weeks"][i] for p in case["positions"]) for i in range(weeks)]
    if counted != case["weekly_headcount"]:
        out.append("weekly headcount does not match the positions")
    if max(counted, default=0) != case["headline"]["peak_team"]:
        out.append("peak headcount does not match the positions")
    if len(case["positions"]) != case["headline"]["positions"]:
        out.append("position count does not match the headline")
    hours = sum(w["hours"] for w in case["work_packages"])
    if abs(hours - case["headline"]["assigned_hours"]) > 0.5:
        out.append(f"work package hours {hours} do not match assigned hours {case['headline']['assigned_hours']}")

    # scenarios: "proven infeasible" only with a recorded proof
    for s in case["scenarios"]:
        if s["status_label"].startswith("Proven infeasible") and not (
            s["status"] == "infeasible" and s["run"].get("proof")
        ):
            out.append(f"scenario {s['id']}: proven infeasible without a recorded proof")
        if s["method"].startswith("reoptimized") and not s["run"].get("solver"):
            out.append(f"scenario {s['id']}: no recorded run settings")

    # claims: no false verification, qualifications stay, evidence is official
    for c in claims["claims"]:
        cid, v = c["id"], c["verdict"]
        if set(c) != CLAIM_KEYS:
            out.append(f"{cid}: fields differ from the allowlist")
            continue
        if v in ("Verified", "Verified with conditions"):
            if not any(e["fetched"] and LEARN.match(e["url"]) for e in c["evidence"]):
                out.append(f"{cid}: {v} without fetched official evidence")
        if v == "Verified with conditions" and not c["conditions"].strip():
            out.append(f"{cid}: conditional verdict lost its conditions")
        if v == "Contradicted" and not c["proposed_wording"].strip():
            out.append(f"{cid}: contradicted claim has no proposed wording")
        if v not in ("Verified", "Verified with conditions", "Contradicted") and (
            c["proposed_wording"] or not c["open_question"]
        ):
            out.append(f"{cid}: an unverified claim must show an open question and no proposed wording")
        for e in c["evidence"]:
            if not LEARN.match(e["url"]):
                out.append(f"{cid}: evidence is not from learn.microsoft.com")
        if "person" in c["review"].lower() and "not a person" not in c["review"].lower():
            out.append(f"{cid}: review wording implies a person reviewed it")

    # data boundary: restricted values from the snapshot must not appear
    if snap is not None:
        out += leaks(json.dumps(case, ensure_ascii=False) + json.dumps(claims, ensure_ascii=False), snap, case)
    return out


def leaks(text: str, snap: dict, case: dict) -> list[str]:
    found = []
    restr = restricted(snap)
    allowed = {f"{c:,.2f}" for c in [s["total_cost"] for s in case["scenarios"] if s["total_cost"]]}
    allowed.add(f"{float(snap['labour']['target_price']):,.2f}")
    flat = re.sub(r"[\s,]", "", text)
    # Compare by value as well as by text: 1670042.0 in JSON is the same figure as 1,670,042.00.
    present = {
        Decimal(n) for n in re.findall(r"(?<![\d.])\d{4,}(?:\.\d+)?(?![\d.])", re.sub(r"(?<=\d),(?=\d{3})", "", text))
    }
    for amount in restr["amounts"] - allowed:
        value = Decimal(amount.replace(",", ""))
        if (len(amount) > 5 and amount.replace(",", "") in flat) or (value >= 1000 and value in present):
            found.append(f"an internal figure appears ({amount[:3]}...)")
    for rate in restr["rates"]:
        if re.search(rf"(?:USD|\$)\s*{rate}(?:\.00)?\b", text):
            found.append("a day rate appears")
    # A scenario label such as "cost rates +5%" names the change, not a rate, so only those labels are exempt.
    scan = text
    for s in case["scenarios"]:
        scan = scan.replace(json.dumps(s["changed_input"], ensure_ascii=False)[1:-1], "")
    low = scan.lower()
    for word in restr["words"]:
        if word in low:
            found.append(f"internal wording '{word}' appears")
    for key in ("rates", "cost", "paid_hours", "idle_cost", "target_margin", "delivery_cost"):
        if f'"{key}"' in text:
            found.append(f"restricted field '{key}' appears")
    return found


# ----- writing -----
def render(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def staffing_csv(rows: list[tuple[str, str, list[int]]]) -> str:
    """One line per position: ID,Role,0,1,1,... (the form the Checker reads back). No header line."""
    return "".join(f"{pid},{role}," + ",".join(str(v) for v in weeks) + "\n" for pid, role, weeks in rows)


def write(out: Path, case: dict, claims: dict) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, doc in ((CASE_FILE, case), (CLAIMS_FILE, claims)):
        path = out / name
        path.write_text(render(doc), encoding="utf-8", newline="\n")
        written.append(path)
    cases = json.loads(STAFFING_CASES.read_text(encoding="utf-8"))
    practice = next(c for c in cases["cases"] if c["id"] == "valid-practice")
    files = {
        STAFFING_CASES_FILE: STAFFING_CASES.read_text(encoding="utf-8"),
        PRACTICE_CSV: staffing_csv([(p["id"], p["role"], p["allocation"]) for p in practice["positions"]]),
        PUBLISHED_CSV: staffing_csv([(p["id"], p["role_id"], p["weeks"]) for p in case["positions"]]),
    }
    for name, text in files.items():
        path = out / name
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--engagement", required=True)
    b.add_argument("--snapshot", required=True)
    b.add_argument("--out", type=Path, default=OUT_DIR)
    c = sub.add_parser("check")
    c.add_argument("--dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if args.command == "build":
        snap, pack = load_snapshot(args.engagement, args.snapshot)
        trace = load_trace()
        if trace["snapshot"]["sha256"] != snap["sha256"] or trace["snapshot"]["id"] != snap["id"]:
            print("FAIL  the trace map is pinned to a different snapshot")
            return 1
        case = build_case(snap, pack, trace, role_labels(), load_week_info(args.engagement))
        claims = build_claims(snap)
        problems = validate(case, claims, snap)
        if problems:
            print("FAIL  the fixture was not written:")
            for p in problems:
                print("  -", p)
            return 1
        for path in write(args.out, case, claims):
            print(f"wrote {path}  sha256 {sha256(path)[:12]}")
        return 0
    case = json.loads((args.dir / CASE_FILE).read_text(encoding="utf-8"))
    claims = json.loads((args.dir / CLAIMS_FILE).read_text(encoding="utf-8"))
    problems = validate(case, claims)
    for p in problems:
        print("FAIL ", p)
    print("PASS  hub fixture is valid" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
