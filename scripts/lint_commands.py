"""Lint the slash commands in .claude/commands.

    python scripts/lint_commands.py

Every command file is a short, fixed template. The lint checks the shape, and it refuses a command that tells the
assistant to push, merge, deploy or approve, that pre-approves tools, or that holds anything that looks like a secret.
A command may run only the project's own entry points. The person decides; a command never does.

Stdlib only. Exit 0 on success, 1 with a list of problems otherwise.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = ROOT / ".claude" / "commands"
REQUIRED_SECTIONS = ("Who it is for", "Reads", "Writes", "Steps", "Calls", "Stop", "A person decides")
FORBIDDEN_FRONTMATTER = ("allowed-tools", "model", "hooks", "disable-model-invocation: false")
ENTRY_POINTS = (r".venv\Scripts\python.exe -m engines.workbench ", "python -m engines.workbench ")
FORBIDDEN = re.compile(
    r"git\s+(push|commit|merge|rebase|reset)|gh\s+(pr|repo|release)|deploy|terraform\s+apply|--admin|--force|--no-verify"
    r"|approval\s+record|write\s+an\s+approval|mark\s+(it\s+)?approved|\bapprove\b",
    re.I,
)
NEGATION = re.compile(r"\b(never|not|no|without|cannot|must\s+not|do\s+not|does\s+not|by\s+hand)\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
SECRET = re.compile(r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|sk-[A-Za-z0-9]{20,}|password\s*[:=]\s*\S+", re.I)


def split(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text
    meta = {}
    for line in text[4:end].splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, text[end + 5 :]


def check(name: str, text: str) -> list[str]:
    problems = []
    meta, body = split(text.replace("\r\n", "\n"))
    for key in ("description", "argument-hint"):
        if not meta.get(key):
            problems.append(f"{name}: the front matter needs '{key}'")
    for key in meta:
        if key in FORBIDDEN_FRONTMATTER:
            problems.append(f"{name}: the front matter must not set '{key}'")
    if not re.search(rf"^# /{re.escape(name)}\b", body, re.M):
        problems.append(f"{name}: the first heading must be '# /{name}'")
    for section in REQUIRED_SECTIONS:
        if not re.search(rf"^## {re.escape(section)}\s*$", body, re.M):
            problems.append(f"{name}: missing section '## {section}'")
    steps = re.search(r"^## Steps\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    if steps and len(re.findall(r"^\d+\. ", steps.group(1), re.M)) < 2:
        problems.append(f"{name}: the Steps section needs at least two numbered steps")
    for block in re.findall(r"```[a-z]*\n(.*?)```", body, re.S):
        for line in block.splitlines():
            if line.strip() and not line.strip().startswith(ENTRY_POINTS):
                problems.append(f"{name}: a code line is not a project entry point: {line.strip()[:60]}")
    for line in body.splitlines():
        for sentence in SENTENCE_END.split(line):
            for match in FORBIDDEN.finditer(sentence):
                # a negation protects a forbidden word only when it comes first in the same sentence
                if not NEGATION.search(sentence[: match.start()]):
                    problems.append(
                        f"{name}: tells the assistant to do something a person must decide: {sentence.strip()[:70]}"
                    )
                    break
        if SECRET.search(line):
            problems.append(f"{name}: looks like it holds a secret")
    return problems


def main() -> int:
    files = sorted(COMMANDS.glob("*.md")) if COMMANDS.is_dir() else []
    problems = []
    if not files:
        problems.append(".claude/commands has no command files")
    for path in files:
        problems += check(path.stem, path.read_text(encoding="utf-8"))
    for problem in problems:
        print(f"lint_commands: FAIL. {problem}")
    if problems:
        return 1
    print(f"lint_commands: PASS ({len(files)} commands)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
