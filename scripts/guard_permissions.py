"""Guard: .claude/settings.json may not widen what Claude Code is allowed to do without asking.

    python scripts/guard_permissions.py

The settings file is read by every person who opens the repository in Claude Code, and it can approve commands
automatically. This guard makes any change to it loud: the deny, ask and allow lists and the hook commands must equal
the lists below. A change that really is needed must update this file in the same diff, so a reviewer sees both.

Stdlib only. Exit 0 on success, 1 with a list of problems otherwise.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / ".claude" / "settings.json"

ALLOWED_ALLOW: tuple[str, ...] = ()  # nothing is approved in advance
ALLOWED_DENY = (
    "Read(./.env)",
    "Read(./.env.*)",
    "Read(./**/*.pem)",
    "Read(./**/*.pfx)",
    "Read(./**/*.key)",
    "Bash(git push --force *)",
    "PowerShell(git push --force *)",
    "Bash(git push -f *)",
    "PowerShell(git push -f *)",
    "Bash(gh repo create *)",
    "PowerShell(gh repo create *)",
    "Bash(gh repo delete *)",
    "PowerShell(gh repo delete *)",
    "Bash(terraform apply *)",
    "PowerShell(terraform apply *)",
    "Bash(terraform destroy *)",
    "PowerShell(terraform destroy *)",
    "Bash(az deployment *)",
    "PowerShell(az deployment *)",
    "Bash(azd up *)",
    "PowerShell(azd up *)",
    "Bash(azd deploy *)",
    "PowerShell(azd deploy *)",
)
ALLOWED_ASK = (
    "Bash(git push *)",
    "PowerShell(git push *)",
    "Bash(git commit *)",
    "PowerShell(git commit *)",
    "Bash(pip install *)",
    "PowerShell(pip install *)",
    "Bash(uv pip *)",
    "PowerShell(uv pip *)",
    "Bash(npm install *)",
    "PowerShell(npm install *)",
    "Bash(npx *)",
    "PowerShell(npx *)",
    "Bash(uvx *)",
    "PowerShell(uvx *)",
    "Bash(claude plugin *)",
    "PowerShell(claude plugin *)",
    "Bash(claude mcp *)",
    "PowerShell(claude mcp *)",
)
ALLOWED_HOOK_COMMANDS = (
    ".venv\\Scripts\\python.exe scripts/hooks/deck_guard.py post",
    ".venv\\Scripts\\python.exe scripts/hooks/workbench_guard.py",
    ".venv\\Scripts\\python.exe scripts/hooks/deck_guard.py stop",
)

# These must always stay denied, whatever else changes.
MUST_DENY = (
    "Bash(git push --force *)",
    "Bash(git push -f *)",
    "Bash(gh repo create *)",
    "Bash(gh repo delete *)",
    "Bash(terraform apply *)",
    "Bash(az deployment *)",
    "Bash(azd deploy *)",
)


def hook_commands(settings: dict) -> list[str]:
    found = []
    for groups in settings.get("hooks", {}).values():
        for group in groups:
            found += [h.get("command", "") for h in group.get("hooks", [])]
    return found


def check(settings: dict) -> list[str]:
    problems = []
    perms = settings.get("permissions", {})
    for key, allowed in (("allow", ALLOWED_ALLOW), ("deny", ALLOWED_DENY), ("ask", ALLOWED_ASK)):
        have = list(perms.get(key, []))
        for extra in sorted(set(have) - set(allowed)):
            problems.append(f"permissions.{key} has an entry that is not in the allowlist: {extra}")
        for missing in sorted(set(allowed) - set(have)):
            problems.append(f"permissions.{key} lost an entry: {missing}")
    for entry in MUST_DENY:
        if entry not in perms.get("deny", []):
            problems.append(f"permissions.deny must keep: {entry}")
    if perms.get("disableBypassPermissionsMode") != "disable":
        problems.append("permissions.disableBypassPermissionsMode must stay 'disable'")
    for command in hook_commands(settings):
        if command not in ALLOWED_HOOK_COMMANDS:
            problems.append(f"a hook command is not in the allowlist: {command}")
    for command in set(ALLOWED_HOOK_COMMANDS) - set(hook_commands(settings)):
        problems.append(f"a hook was removed: {command}")
    return problems


def main() -> int:
    problems = check(json.loads(SETTINGS.read_text(encoding="utf-8")))
    for problem in problems:
        print(f"guard_permissions: FAIL. {problem}")
    if problems:
        return 1
    print("guard_permissions: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
