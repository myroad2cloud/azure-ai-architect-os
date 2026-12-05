"""Guard: the personal-data and engagement rules in .gitignore must stay, and nothing may re-include them.

    python scripts/guard_gitignore.py

A weakened .gitignore is how a person silently commits their own files. The rules below must all be present, and the
only negations ("!pattern") allowed are the ones listed. A change that really is needed must update this file in the
same diff.

Stdlib only. Exit 0 on success, 1 with a list of problems otherwise.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GITIGNORE = ROOT / ".gitignore"

REQUIRED_RULES = (
    ".env",
    ".env.*",
    "*.pem",
    "*.pfx",
    "*.key",
    ".claude/settings.local.json",
    "MASTER_BUILD_PROMPT*.md",
    "engagements/*",
    "engagements/*/outputs/",
    "Reference examples/",
    "inputs/*",
    "inputs/rfp/*",
    "inputs/supporting/*",
    "inputs/templates/*",
)
ALLOWED_NEGATIONS = (
    "!engagements/synthetic-demo/",
    "!inputs/README.md",
    "!inputs/rfp/",
    "!inputs/supporting/",
    "!inputs/templates/",
    "!inputs/rfp/.gitkeep",
    "!inputs/supporting/.gitkeep",
    "!inputs/templates/.gitkeep",
)


def check(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    problems = [f".gitignore lost a rule: {rule}" for rule in REQUIRED_RULES if rule not in lines]
    for line in lines:
        if line.startswith("!") and line not in ALLOWED_NEGATIONS:
            problems.append(f".gitignore has a negation that is not in the allowlist: {line}")
    return problems


def main() -> int:
    problems = check(GITIGNORE.read_text(encoding="utf-8"))
    for problem in problems:
        print(f"guard_gitignore: FAIL. {problem}")
    if problems:
        return 1
    print("guard_gitignore: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
