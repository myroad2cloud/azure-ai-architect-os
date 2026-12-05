"""Command-line verbs behind the slash commands in .claude/commands.

    python -m engines.workbench status   [--id my-bid]
    python -m engines.workbench setup    [--id my-bid] [--title "..."]
    python -m engines.workbench intake   [--id my-bid] [--accept IDS] [--reject IDS] [--commit]
    python -m engines.workbench estimate [--id my-bid] [--time-limit 60] [--no-scenarios]
    python -m engines.workbench review   [--id my-bid] [--snapshot SNAP-001] [--audience ...] [--checklist]
    python -m engines.workbench export   [--id my-bid] [--audience internal|customer]
    python -m engines.workbench outcome  [--id my-bid] --snapshot SNAP-001 --result won|lost|no-decision|withdrawn
                                         [--note "..."] [--list]
    python -m engines.workbench reset    [--id my-bid] --what engagement|inputs [--confirm "<phrase>"]
    python -m engines.workbench start    [--id first-run] [--time-limit 15]

Each verb calls the existing workbench engine and prints what happened. A verb never calculates, approves, pushes or
publishes anything. A person accepts suggestions, reviews results and signs any approval by hand. Synthetic data only.
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from engines.storage.store import ENGAGEMENT_ID, RESERVED
from engines.workbench import review as review_files
from engines.workbench.export import OUTPUTS
from engines.workbench.extract import ALLOWED_TYPES
from engines.workbench.service import Workbench, create_engagement
from engines.workbench.workspace import REPO_ROOT, now

VERBS = ("status", "setup", "intake", "estimate", "review", "export", "outcome", "reset", "start")
INPUT_FOLDERS = ("rfp", "supporting", "templates")
KEEP = {".gitkeep", "README.md"}
RESULTS = ("won", "lost", "no-decision", "withdrawn")
OUTCOME_VERSION = 1
MAX_NOTE = 500
NOTICE = "Synthetic data only. Nothing here is approved or reviewed by a person."


# ----- helpers -----
def _engagement_dir(root: Path, engagement_id: str) -> Path:
    return root / "engagements" / engagement_id


def _exists(root: Path, engagement_id: str) -> bool:
    return (_engagement_dir(root, engagement_id) / "manifest.json").is_file()


def _bench(root: Path, engagement_id: str) -> Workbench | None:
    if not _exists(root, engagement_id):
        print(
            f"No engagement '{engagement_id}'. Run setup first: python -m engines.workbench setup --id {engagement_id}"
        )
        return None
    return Workbench(engagement_id, root)


def _input_files(root: Path, folder: str) -> list[Path]:
    base = root / "inputs" / folder
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_file() and p.name not in KEEP)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _split_ids(value: str) -> list[str]:
    return [part.strip() for part in value.replace(" ", ",").split(",") if part.strip()]


def _short(text: str, limit: int = 110) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


# ----- verbs -----
def status(root: Path, args: argparse.Namespace) -> int:
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    home = bench.home()
    print(f"Engagement {args.id}. {NOTICE}")
    print(f"Next step: {home['next_action']}")
    return 0


def setup(root: Path, args: argparse.Namespace) -> int:
    print(NOTICE)
    for folder in INPUT_FOLDERS:
        (root / "inputs" / folder).mkdir(parents=True, exist_ok=True)
    total = 0
    for folder in INPUT_FOLDERS:
        files = _input_files(root, folder)
        total += len(files)
        print(f"inputs/{folder}: {len(files)} file(s)")
        for path in files:
            ext = path.suffix.lstrip(".").lower()
            note = "" if ext in ALLOWED_TYPES else f"  (type .{ext} is not supported; it will be refused)"
            print(f"  {path.name}  {path.stat().st_size} bytes{note}")
    if _exists(root, args.id):
        print(f"Engagement '{args.id}' already exists. Nothing was changed.")
        bench = Workbench(args.id, root)
    else:
        bench = create_engagement(args.id, args.title, repo_root=root)
        print(f"Created engagement '{args.id}' ({args.title}).")
    print(f"Files found: {total}. Next step: {bench.home()['next_action']}")
    return 0


def _review(bench: Workbench, ids: list[str], action: str) -> int:
    failed = 0
    for candidate_id in ids:
        try:
            item = bench.intake.review(candidate_id, action)
            print(f"{candidate_id}: {item['status']}")
        except (KeyError, ValueError) as error:
            failed += 1
            print(f"{candidate_id}: not changed ({error})")
    return failed


def intake(root: Path, args: argparse.Namespace) -> int:
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    print(NOTICE)
    failed = 0
    if args.accept or args.reject or args.commit:
        failed += _review(bench, _split_ids(args.accept or ""), "accept")
        failed += _review(bench, _split_ids(args.reject or ""), "reject")
        if args.commit:
            result = bench.intake.commit_accepted()
            print(f"Commit: {result.get('message') or 'canonical version ' + str(result.get('version'))}")
        return 1 if failed else 0
    known = {s.get("sha256") for s in bench.intake.sources()}
    added = 0
    for folder in ("rfp", "supporting"):
        for path in _input_files(root, folder):
            data = path.read_bytes()
            if _sha256(data) in known:
                print(f"skipped (already read): inputs/{folder}/{path.name}")
                continue
            result = bench.intake.add_upload(path.name, data, args.origin)
            added += 1
            if not result.get("accepted", True) and "source" not in result:
                failed += 1
                print(f"REFUSED inputs/{folder}/{path.name}: {result.get('reason')}")
                continue
            source = result.get("source", {})
            print(
                f"read inputs/{folder}/{path.name}: {source.get('status')}, "
                f"{source.get('unit_count', 0)} text units, {source.get('capability', '')}"
            )
            for note in source.get("notes", [])[:3]:
                print(f"  note: {_short(note)}")
    view = bench.intake.view()
    candidates = [c for c in view["candidates"] if c["type"] != "claim"]
    open_questions = [q for q in view["questions"] if q["state"] != "answered"]
    print(
        f"Sources: {len(view['sources'])}. Suggestions: {len(candidates)}. "
        f"Conflicts: {len(view['conflicts'])}. Open questions: {len(open_questions)}."
    )
    for c in candidates[: args.show]:
        print(
            f"  {c['id']} [{c['type']}, {c['status']}] {_short(c.get('corrected_text') or c['text'])}  ({c['locator']})"
        )
    if len(candidates) > args.show:
        print(f"  ... and {len(candidates) - args.show} more (use --show N)")
    for conflict in view["conflicts"][:5]:
        print(f"  conflict: {_short(conflict.get('subject', ''))}")
    for question in open_questions[:5]:
        print(f"  open question: {_short(question.get('question', question.get('prompt_id', '')))}")
    print("Nothing is accepted yet. A person accepts or rejects each suggestion: intake --accept IDS or --reject IDS.")
    return 1 if failed else 0


def estimate(root: Path, args: argparse.Namespace) -> int:
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    print(f"Running the estimate with a time limit of {args.time_limit:g} s per stage. {NOTICE}")
    job = bench.estimate.run(time_limit=args.time_limit, scenarios=not args.no_scenarios)
    if job["state"] != "done":
        print(f"The estimate did not finish: {job.get('error', job['state'])}")
        print("Earlier results, if any, were kept.")
        return 1
    latest = bench.estimate.latest() or {}
    metrics = latest.get("metrics", {})
    print(f"Done ({job['id']}). Solver status: {latest.get('solver_status')}.")
    print(
        f"Peak team {metrics.get('peak_concurrent_staffing')}, {metrics.get('total_positions')} positions, "
        f"{metrics.get('last_week')} weeks."
    )
    for scenario in latest.get("scenarios", []):
        print(f"  scenario {scenario['scenario']}: {scenario['status']} ({scenario['method']})")
    print("A solver status of feasible-not-proven-optimal means a plan was found, not that it is the best one.")
    return 0


def review(root: Path, args: argparse.Namespace) -> int:
    """The facts a reviewer needs: readiness, blockers, claim verdicts and open gaps. It approves nothing."""
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    snapshots = bench.export.snapshots()
    if not snapshots:
        print("No snapshot yet. Run export first: python -m engines.workbench export --id " + args.id)
        return 2
    snapshot_id = args.snapshot or snapshots[-1]["id"]
    try:
        snap = bench.export.snapshot(snapshot_id)
    except ValueError:
        print(f"No snapshot '{snapshot_id}'.")
        return 2
    ready = bench.export.readiness(snapshot_id, args.audience)
    print(f"Snapshot {snapshot_id}, {args.audience} audience. Status: {ready['status']}. {NOTICE}")
    print(f"Blockers to issue ({len(ready['issue_blockers'])}):")
    for blocker in ready["issue_blockers"]:
        print(f"  - {blocker}")
    print(f"Claims ({len(snap['claims'])}):")
    for c in snap["claims"]:
        print(f"  {c['id']} {c['verdict']} (reviewed by: {c['reviewer_kind']}) {_short(c.get('original', ''), 80)}")
    print(f"Open gaps ({len(snap['open_gaps'])}):")
    for g in snap["open_gaps"][:15]:
        print(f"  {g['kind']}: {_short(g['text'])}")
    if args.checklist:
        made = review_files.make_checklist(bench.export, snapshot_id, args.audience)
        print(f"Wrote the reviewer checklist {made['name']}. It is not an approval.")
    print("A reviewer's findings are advice. A person records any approval by hand.")
    return 0


def export(root: Path, args: argparse.Namespace) -> int:
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    snap = bench.export.create_snapshot()
    ready = bench.export.readiness(snap["id"], args.audience)
    outputs = list(OUTPUTS)
    entry = bench.export.export(snap["id"], args.audience, outputs)
    print(f"Snapshot {snap['id']}. Export {entry['id']} for the {args.audience} audience. Status: {ready['status']}.")
    for f in entry["files"]:
        print(f"  {'ok     ' if f['ok'] else 'WITHHELD'} {f['name']} {f.get('error', '')}")
    print(f"Folder: engagements/{args.id}/outputs/{entry['folder']}")
    print(f"Why it is not ready to issue ({len(ready['issue_blockers'])}):")
    for blocker in ready["issue_blockers"][:12]:
        print(f"  - {blocker}")
    print("These are drafts. Issue needs an approval a person writes by hand and binds to the snapshot.")
    return 1 if entry["partial"] else 0


def _outcomes(bench: Workbench) -> dict:
    return bench.ws.read("outcomes.json", {"outcome_version": OUTCOME_VERSION, "outcomes": []})


def outcome(root: Path, args: argparse.Namespace) -> int:
    bench = _bench(root, args.id)
    if bench is None:
        return 2
    record = _outcomes(bench)
    if args.list or not args.result:
        for o in record["outcomes"]:
            print(f"{o['id']}  {o['snapshot']}  {o['result']}  {o['recorded_at']}  {_short(o['note'], 60)}")
        print(f"{len(record['outcomes'])} outcome(s) recorded.")
        return 0
    if args.result not in RESULTS:
        print(f"The result must be one of: {', '.join(RESULTS)}.")
        return 2
    if not args.snapshot:
        print("Name the snapshot the result belongs to: --snapshot SNAP-001")
        return 2
    note = " ".join((args.note or "").split())
    if len(note) > MAX_NOTE:
        print(f"The note is {len(note)} characters; the limit is {MAX_NOTE}.")
        return 2
    try:
        snap = bench.export.snapshot(args.snapshot)
    except Exception as error:  # a missing or unreadable snapshot is reported, never guessed
        print(f"No usable snapshot '{args.snapshot}': {type(error).__name__}")
        return 2
    files = sorted(
        f["name"] for e in bench.export.exports() if e["snapshot"] == snap["id"] for f in e["files"] if f["ok"]
    )
    item = {
        "id": bench.ws.next_id("OUT", [o["id"] for o in record["outcomes"]]),
        "snapshot": snap["id"],
        "snapshot_sha256": snap["sha256"],
        "result": args.result,
        "note": note,
        "files": files,
        "recorded_at": now(),
    }
    record["outcomes"].append(item)
    bench.ws.write("outcomes.json", record)
    bench.ws.audit("outcome_recorded", outcome=item["id"], snapshot=snap["id"], result=args.result)
    print(f"Recorded {item['id']}: {snap['id']} {args.result}. It changes no estimate, rate or rule.")
    return 0


def _has_link(path: Path) -> bool:
    for p in [path, *path.rglob("*")]:
        if p.is_symlink() or p.is_junction():
            return True
    return False


def _tracked(root: Path, path: Path) -> bool:
    try:
        done = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "ls-files", "--", str(path)],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return True  # cannot tell, so refuse
    return bool(done.stdout.strip())


def reset(root: Path, args: argparse.Namespace) -> int:
    root = root.resolve()
    if args.what == "engagement":
        target = (root / "engagements" / args.id).resolve()
        phrase = f"reset engagement {args.id}"
        allowed = (root / "engagements").resolve()
        victims = [target] if target.exists() else []
    else:
        target = (root / "inputs").resolve()
        phrase = "reset inputs"
        allowed = target
        victims = [p for f in INPUT_FOLDERS for p in _input_files(root, f)]
        for folder in INPUT_FOLDERS:
            base = root / "inputs" / folder
            for entry in sorted(base.iterdir()) if base.is_dir() else []:
                if entry.name not in KEEP and (entry.is_symlink() or entry.is_junction() or entry.is_dir()):
                    print(f"Refused: inputs/{folder}/{entry.name} is a folder or a link. Nothing was deleted.")
                    return 2
    if not target.is_relative_to(allowed) or (target == allowed and args.what == "engagement"):
        print("Refused: that path is outside the folders this command may clear.")
        return 2
    if args.what == "engagement" and args.id == "synthetic-demo":
        print("Refused: synthetic-demo is the tracked demo engagement and is never cleared here.")
        return 2
    if not victims:
        print("Nothing to clear.")
        return 0
    for victim in victims:
        if _has_link(victim) or _tracked(root, victim):
            print(f"Refused: {victim.name} is tracked by Git or holds a link. Nothing was deleted.")
            return 2
    size = sum(p.stat().st_size for v in victims for p in ([v] if v.is_file() else v.rglob("*")) if p.is_file())
    print(f"This would delete {len(victims)} item(s), {size} bytes, under {target.relative_to(root)}:")
    for victim in victims[:20]:
        print(f"  {victim.relative_to(root)}")
    if args.confirm != phrase:
        print(f'Nothing was deleted. To go ahead, a person types the exact phrase and passes it: --confirm "{phrase}"')
        return 2
    for victim in victims:
        if victim.is_dir():
            shutil.rmtree(victim)
        else:
            victim.unlink()
    print("Deleted. Tracked files were not touched.")
    return 0


def _check_line(passed: bool, text: str) -> bool:
    print(f"  {'ok  ' if passed else 'FAIL'} {text}")
    return passed


def _start_checks(root: Path) -> bool:
    """The setup checks for a first run. True when the run can go ahead."""
    try:
        import ortools  # noqa: F401  (only checking that the scheduler library is installed)

        solver_ok = True
    except ImportError:
        solver_ok = False
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    results = [
        _check_line(sys.version_info >= (3, 13), f"Python {version} (3.13 or newer is expected)"),
        _check_line(solver_ok, "scheduler library (OR-Tools); if missing, install from requirements.lock"),
        _check_line((root / "config" / "packs" / "azure-landing-zone-migration").is_dir(), "solution pack present"),
    ]
    return all(results)


def start(root: Path, args: argparse.Namespace) -> int:
    """A guided first run: the made-up bundle goes through intake, estimate and export in a throwaway engagement."""
    from engines.workbench import fixtures

    print(f"Guided first run on a made-up bundle. {NOTICE}")
    if args.id == "synthetic-demo":
        print("Refused: synthetic-demo is the tracked demo engagement. Pick another id, or leave --id out.")
        return 2
    print("Checking the setup:")
    if not _start_checks(root):
        print("Fix the failed checks first. Nothing was created.")
        return 2
    if _exists(root, args.id) or _engagement_dir(root, args.id).exists():
        print(f"Engagement '{args.id}' already exists, so nothing was changed.")
        print(f"To run again, clear it first (a person types the phrase): reset --what engagement --id {args.id}")
        return 2
    for folder in INPUT_FOLDERS:
        (root / "inputs" / folder).mkdir(parents=True, exist_ok=True)
    bench = create_engagement(args.id, "First run on made-up files (synthetic)", repo_root=root)
    print(f"Created the throwaway engagement '{args.id}'. Your own files in inputs/ were not read or changed.")
    with tempfile.TemporaryDirectory() as temp:
        bundle = fixtures.build(Path(temp))
        for path in sorted(bundle.values()):
            result = bench.intake.add_upload(path.name, path.read_bytes(), "customer")
            source = result.get("source", {})
            print(f"  read {path.name}: {source.get('status', result.get('reason'))}")
    view = bench.intake.view()
    open_items = [c for c in view["candidates"] if c["type"] != "claim" and c["status"] not in ("accepted", "rejected")]
    for candidate in open_items:
        bench.intake.review(candidate["id"], "accept")
    print(
        f"Suggestions: {len(open_items)}. For this demo only, all were marked accepted by the script. "
        "On a real bid a person accepts or rejects each one."
    )
    commit = bench.intake.commit_accepted()
    print(f"Commit: {commit.get('message') or 'canonical version ' + str(commit.get('version'))}")
    print(f"Running the estimate, {args.time_limit:g} s per stage, scenarios off.")
    code = estimate(root, argparse.Namespace(id=args.id, time_limit=args.time_limit, no_scenarios=True))
    if code != 0:
        return code
    code = export(root, argparse.Namespace(id=args.id, audience="internal"))
    print(f"Everything is under engagements/{args.id}/ (git ignores it).")
    print("What next: read the blockers above, open the web app (python -m engines.workbench serve) or run /review.")
    print(f"When you are done, clear it with reset --what engagement --id {args.id}; that asks you to type a phrase.")
    return code


# ----- entry point -----
def main(argv: list[str] | None = None, repo_root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(prog="python -m engines.workbench", description=__doc__)
    parser.add_argument("verb", choices=VERBS)
    parser.add_argument("--id", default=None, help="engagement id (letters, digits and hyphens)")
    parser.add_argument("--title", default="My bid (synthetic)")
    parser.add_argument("--origin", choices=("customer", "architect"), default="customer")
    parser.add_argument("--accept")
    parser.add_argument("--reject")
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--show", type=int, default=15)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--no-scenarios", action="store_true")
    parser.add_argument("--audience", choices=("internal", "customer"), default="internal")
    parser.add_argument("--snapshot")
    parser.add_argument("--result")
    parser.add_argument("--note")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--checklist", action="store_true")
    parser.add_argument("--what", choices=("engagement", "inputs"), default="inputs")
    parser.add_argument("--confirm")
    args = parser.parse_args(argv)
    args.id = args.id or ("first-run" if args.verb == "start" else "my-bid")
    if args.time_limit is None:
        args.time_limit = 15.0 if args.verb == "start" else 60.0
    if not ENGAGEMENT_ID.fullmatch(args.id) or RESERVED.fullmatch(args.id):
        print(f"'{args.id}' is not a valid engagement id. Use 3 to 64 lowercase letters, digits and hyphens.")
        return 2
    verbs = {
        "status": status,
        "setup": setup,
        "intake": intake,
        "estimate": estimate,
        "review": review,
        "export": export,
        "outcome": outcome,
        "reset": reset,
        "start": start,
    }
    return verbs[args.verb](Path(repo_root), args)


if __name__ == "__main__":
    sys.exit(main())
