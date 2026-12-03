"""Run the workbench acceptance evaluations E01 to E13 and write the report.

    python scripts/run_workbench_evals.py            deterministic evals (recorded Learn responses)
    python scripts/run_workbench_evals.py --live     also runs the live Microsoft Learn check (outbound, public query)

The report lists each evaluation with its actual result. A live check that was not run is reported as NOT RUN.
"""

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "validation" / "release-0.3-workbench-evals.md"
TITLES = {
    "E01": "Chat to bid pack",
    "E02": "File to requirements",
    "E03": "Mixed-input conflict",
    "E04": "Extraction quality",
    "E05": "Microsoft claim audit",
    "E06": "Query privacy and prompt injection",
    "E07": "Staffing validation",
    "E08": "Commercial reconciliation",
    "E09": "Export reconciliation",
    "E10": "Audience isolation",
    "E11": "Change and auditability",
    "E12": "Recovery",
    "E13": "Human review and approval binding",
}


def run(args: list[str], env: dict) -> int:
    return subprocess.run([sys.executable, "-m", "pytest", *args], cwd=ROOT, env=env, check=False).returncode  # noqa: S603


def results(path: Path) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314
        match = re.search(r"test_(E\d\d)", case.get("name", ""))
        if not match:
            continue
        state = "FAIL" if case.find("failure") is not None or case.find("error") is not None else "PASS"
        if case.find("skipped") is not None:
            state = "NOT RUN"
        out.setdefault(match.group(1), []).append((case.get("name", ""), state))
    return out


def main() -> int:
    live = "--live" in sys.argv
    env = {**os.environ, "WORKBENCH_LIVE": "1" if live else "0"}
    junit = ROOT / "tests" / "evals" / ".junit.xml"
    code = run(["tests/evals", "-q", f"--junitxml={junit}"], env)
    found = results(junit)
    junit.unlink(missing_ok=True)
    lines = [
        "# Release 0.3 workbench evaluations (E01 to E13)",
        "",
        f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Synthetic data only. Deterministic checks use recorded "
        "Microsoft "
        "Learn responses; the live check is listed separately.",
        "",
        "| Eval | Title | Result | Checks |",
        "|---|---|---|---|",
    ]
    for key, title in TITLES.items():
        cases = [c for c in found.get(key, []) if not c[0].startswith("test_E05_live")] or []
        state = "NOT RUN" if not cases else ("FAIL" if any(s == "FAIL" for _, s in cases) else "PASS")
        lines.append(f"| {key} | {title} | {state} | {len(cases)} |")
    live_cases = [c for c in found.get("E05", []) if c[0].startswith("test_E05_live")]
    live_state = live_cases[0][1] if live_cases else "NOT RUN"
    lines += ["", f"Live Microsoft Learn check (E05 live): **{live_state}**.", ""]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
