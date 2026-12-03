"""Claude Code hook: schema drift and internal content in the public demo.

Reads the hook JSON on stdin; exit 2 blocks and sends stderr back to Claude. The same checks run in the tests and in
scripts/validate.ps1, so this hook is a convenience that catches the problem sooner, never the only enforcement.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from engines.workbench.guards import check_all

    findings = check_all(ROOT)
    if findings:
        print("Workbench guard FAILED:\n" + "\n".join(findings[:20]), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdin.read()
    sys.exit(main())
