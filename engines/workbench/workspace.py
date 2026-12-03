"""Engagement workspace: working state that sits beside the immutable canonical versions.

Canonical records (accepted requirements, assumptions, clarifications) go through EngagementStore. Everything that is
still a suggestion lives here: sources, extracted text, candidates, decisions, drivers, flags and the audit log. Paths
are resolved by the store, so a path outside the engagement is refused. The audit log holds metadata only.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from engines.storage import EngagementStore
from engines.storage.jsonio import canonical_bytes, parse_strict, write_atomic

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_AREAS = ("workspace", "workspace/sources", "workspace/snapshot", "workspace/jobs", "inputs")


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Workspace:
    def __init__(self, engagement_id: str, repo_root: Path = REPO_ROOT) -> None:
        self.repo_root = Path(repo_root)
        self.store = EngagementStore(self.repo_root / "engagements", engagement_id)
        self.engagement_id = engagement_id

    def path(self, relative: str) -> Path:
        return self.store.resolve(f"workspace/{relative}")

    def ensure_areas(self) -> None:
        for area in WORKSPACE_AREAS:
            self.store.resolve(area).mkdir(parents=True, exist_ok=True)

    def read(self, name: str, default):
        path = self.path(name)
        return parse_strict(path.read_bytes()) if path.exists() else default

    def write(self, name: str, value) -> None:
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, canonical_bytes(value), overwrite=True)

    def next_id(self, prefix: str, existing: list[str]) -> str:
        numbers = [int(m.group(1)) for i in existing if (m := re.fullmatch(rf"{prefix}-([0-9]+)", i))]
        return f"{prefix}-{(max(numbers, default=0) + 1):03d}"

    def audit(self, event: str, **metadata) -> None:
        """Append one metadata line. Never put document text, queries or credentials here."""
        line = json.dumps({"at": now(), "event": event, **metadata}, sort_keys=True)
        path = self.path("audit.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")

    def flag(self, kind: str, ref: str, reason: str) -> None:
        """Record that something downstream needs another look after a material edit."""
        flags = self.read("flags.json", [])
        if not any(f["kind"] == kind and f["ref"] == ref and f["open"] for f in flags):
            flags.append({"kind": kind, "ref": ref, "reason": reason, "at": now(), "open": True})
            self.write("flags.json", flags)

    def clear_flags(self, kind: str) -> None:
        flags = self.read("flags.json", [])
        for f in flags:
            if f["kind"] == kind:
                f["open"] = False
        self.write("flags.json", flags)
