"""Repository guards for the workbench. The same checks run in the tests (so validate.ps1 sees them), in the
application where it exports, and in the Claude Code hook scripts/hooks/workbench_guard.py. No single entry point is the
only enforcement.

schema_drift: the canonical JSON schemas are current, and every solution pack still validates against the engine models.
public_leaks: the public website and wiki hold no internal-only content, and point at no engagement
except the synthetic demo.
"""

import re
from pathlib import Path

from engines.validation.__main__ import check_schemas
from engines.workbench import pack as packs
from engines.workbench.workspace import REPO_ROOT

PUBLIC_DIRS = ("site", "docs/wiki")
PUBLIC_FILES = ("README.md",)
TEXT_SUFFIXES = {".html", ".css", ".svg", ".md", ".js", ".json", ".txt", ".yaml"}
# Markers planted in the internal-only fixtures (hidden sheet, slide notes) and common internal labels.
INTERNAL_MARKERS = (
    "Supplier margin target",
    "our margin on this deal",
    "internal-only",
    "INTERNAL ONLY",
    "working notes",
)
ENGAGEMENT_REF = re.compile(r"engagements[/\\]([a-z0-9][a-z0-9-]+)")
ALLOWED_ENGAGEMENTS = {"synthetic-demo"}


def schema_drift(repo_root: Path = REPO_ROOT) -> list[str]:
    findings = []
    try:
        check_schemas(repo_root)
    except ValueError as error:
        findings.append(str(error))
    packs_root = repo_root / "config" / "packs"
    for pack_json in sorted(packs_root.glob("*/*/pack.yaml")) if packs_root.is_dir() else []:
        pack_id, version = pack_json.parent.parent.name, pack_json.parent.name
        try:
            packs.load_pack(pack_id, version)
        except Exception as error:  # a pack that no longer matches the engine models is drift
            findings.append(f"pack {pack_id} {version} is invalid: {type(error).__name__}: {str(error)[:120]}")
    return findings


def public_files(repo_root: Path = REPO_ROOT) -> list[Path]:
    found = [repo_root / name for name in PUBLIC_FILES if (repo_root / name).is_file()]
    for folder in PUBLIC_DIRS:
        base = repo_root / folder
        if base.is_dir():
            found.extend(p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES)
    return found


def public_leaks(repo_root: Path = REPO_ROOT, files: list[Path] | None = None) -> list[str]:
    findings = []
    for path in files if files is not None else public_files(repo_root):
        text = path.read_text(encoding="utf-8", errors="replace")
        name = path.relative_to(repo_root).as_posix() if path.is_relative_to(repo_root) else path.name
        for marker in INTERNAL_MARKERS:
            if marker.lower() in text.lower():
                findings.append(f"{name}: internal marker '{marker}'")
        for match in ENGAGEMENT_REF.finditer(text):
            if match.group(1) not in ALLOWED_ENGAGEMENTS:
                findings.append(f"{name}: refers to engagement '{match.group(1)}', not the public synthetic demo")
    return findings


def check_all(repo_root: Path = REPO_ROOT) -> list[str]:
    return schema_drift(repo_root) + public_leaks(repo_root)
