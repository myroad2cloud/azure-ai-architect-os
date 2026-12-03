"""Fail when detect-secrets reports a finding that is not in the reviewed baseline."""

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE = REPO_ROOT / ".secrets.baseline"
EXCLUDE = (
    r"(^|[\\/])(\.venv|\.git|__pycache__|\.pytest_cache|\.ruff_cache)([\\/]|$)"
    r"|\.secrets\.baseline$|requirements\.lock$"
    r"|(^|[\\/])engagements[\\/][^\\/]+[\\/]outputs[\\/]"  # generated, ignored by Git
    # Local workbench engagements are ignored by Git and never committed; only the tracked synthetic demo is scanned.
    r"|(^|[\\/])engagements[\\/](?!synthetic-demo[\\/])"
)


def findings(report: dict) -> set[tuple[str, str, str]]:
    return {
        (path.replace("\\", "/"), item["type"], item["hashed_secret"])
        for path, items in report["results"].items()
        for item in items
    }


def scan() -> dict:
    command = [sys.executable, "-m", "detect_secrets", "scan", "--all-files", "--exclude-files", EXCLUDE]
    done = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=True)  # noqa: S603
    return json.loads(done.stdout)


def main() -> int:
    reviewed = findings(json.loads(BASELINE.read_text(encoding="utf-8"))) if BASELINE.exists() else set()
    new = sorted(findings(scan()) - reviewed)
    for path, kind, _ in new:
        print(f"new finding: {path}: {kind}")
    print(f"{len(new)} unreviewed finding(s); {len(reviewed)} reviewed")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
