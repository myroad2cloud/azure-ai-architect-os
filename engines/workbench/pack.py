"""Solution packs: versioned templates, copied into each engagement as an editable snapshot.

The pack's wbs.yaml and assumptions.yaml use the estimation engine's own formats. An engagement owns its copy: editing
the copy, or publishing a newer pack version, never changes another engagement or an existing estimate. Editing a
commercial assumption drops its confirmation, so an estimate cannot run on values nobody has confirmed.
"""

import hashlib
from pathlib import Path

import yaml

from engines.estimation import WorkBreakdownSpec
from engines.storage.jsonio import sha256_bytes
from engines.validation.registry import Assumptions, load_yaml
from engines.workbench.workspace import REPO_ROOT, Workspace, now

PACKS_ROOT = REPO_ROOT / "config" / "packs"
SNAPSHOT_FILES = ("pack.yaml", "wbs.yaml", "assumptions.yaml")
EDITABLE_CALENDAR = {"mobilisation_date", "target_end_date"}
EDITABLE_POLICY = {"contingency_rate", "target_gross_margin", "minimum_gross_margin"}


def pack_dir(pack_id: str, version: str) -> Path:
    if not pack_id.replace("-", "").isalnum() or not version.replace(".", "").isdigit():
        raise ValueError("unsafe pack id or version")
    path = PACKS_ROOT / pack_id / version
    if not path.is_dir():
        raise FileNotFoundError(f"no pack {pack_id} {version}")
    return path


def _digest(folder: Path) -> str:
    h = hashlib.sha256()
    for name in SNAPSHOT_FILES:
        h.update((folder / name).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def load_pack(pack_id: str, version: str) -> dict:
    folder = pack_dir(pack_id, version)
    pack = load_yaml(folder / "pack.yaml")
    if pack["id"] != pack_id or pack["version"] != version:
        raise ValueError("pack.yaml does not match its folder")
    WorkBreakdownSpec.model_validate(load_yaml(folder / "wbs.yaml"))
    Assumptions.model_validate(load_yaml(folder / "assumptions.yaml"))
    return pack


def create_snapshot(ws: Workspace, pack_id: str, version: str) -> dict:
    """Copy the pack into the engagement. Refuses to replace an existing snapshot."""
    folder = pack_dir(pack_id, version)
    load_pack(pack_id, version)
    meta_path = ws.path("snapshot/snapshot.json")
    if meta_path.exists():
        raise ValueError(
            "this engagement already has a pack snapshot; a new pack version needs a new engagement or a decision"
        )
    ws.ensure_areas()
    wbs = yaml.safe_load((folder / "wbs.yaml").read_text(encoding="utf-8"))
    wbs["engagement_id"] = ws.engagement_id
    base = ws.path("snapshot/wbs.base.yaml")
    base.write_text(yaml.safe_dump(wbs, sort_keys=False, width=140), encoding="utf-8")
    for name in ("pack.yaml", "assumptions.yaml"):
        ws.path(f"snapshot/{name}").write_text((folder / name).read_text(encoding="utf-8"), encoding="utf-8")
    pack = load_yaml(folder / "pack.yaml")
    ws.write("snapshot/prompts.json", pack["discovery"])
    drivers = {
        k: {
            "value": v["default"],
            "unit": v["unit"],
            "source": "pack default",
            "requirement_ids": [],
            "candidate_ids": [],
        }
        for k, v in pack["drivers"].items()
    }
    ws.write("drivers.json", drivers)
    meta = {"pack_id": pack_id, "pack_version": version, "source_sha256": _digest(folder), "copied_at": now()}
    ws.write("snapshot/snapshot.json", meta)
    write_drivers(ws)
    ws.audit("pack_snapshot", pack=pack_id, version=version)
    return meta


def snapshot_meta(ws: Workspace) -> dict | None:
    return ws.read("snapshot/snapshot.json", None)


def snapshot_pack(ws: Workspace) -> dict:
    return load_yaml(ws.path("snapshot/pack.yaml"))


def write_drivers(ws: Workspace) -> None:
    """Regenerate the engagement's wbs.yaml from the untouched base and the current driver values."""
    base = yaml.safe_load(ws.path("snapshot/wbs.base.yaml").read_text(encoding="utf-8"))
    drivers, pack = ws.read("drivers.json", {}), snapshot_pack(ws)
    for name, spec in pack["drivers"].items():
        value = int(drivers[name]["value"])
        for task in base["tasks"]:
            if task["id"] in spec["work_packages"]:
                task["quantity"] = value
    out = yaml.safe_dump(base, sort_keys=False, width=140)
    WorkBreakdownSpec.model_validate(yaml.safe_load(out))
    ws.path("snapshot/wbs.yaml").write_text(out, encoding="utf-8")


def set_assumption(ws: Workspace, section: str, key: str, value: str, role: str | None = None) -> dict:
    """Edit one commercial assumption in the engagement copy. The edit drops the confirmation."""
    path = ws.path("snapshot/assumptions.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if section == "calendar" and key in EDITABLE_CALENDAR:
        data["calendar"][key] = value
    elif section == "policy" and key in EDITABLE_POLICY:
        data["policy"][key] = value
    elif section == "day_rates" and role:
        rate = next((r for r in data["day_rates"] if r["role"] == role), None)
        if rate is None or key not in ("cost", "bill"):
            raise ValueError("unknown role or rate field")
        rate[key] = value
    else:
        raise ValueError("that assumption is not editable here")
    data["status"], data["confirmed_by_approval"] = "proposed", None
    Assumptions.model_validate(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False, width=140), encoding="utf-8")
    ws.audit("assumption_edited", section=section, key=key)
    return {
        "status": "proposed",
        "message": "Confirmation dropped. A person must confirm the values before an estimate can run.",
    }


def confirm_assumptions(ws: Workspace, approval_id: str) -> dict:
    """Record the approval a person already gave. The app checks that the approval record exists and approves."""
    record = ws.repo_root / "docs" / "approvals" / f"{approval_id}.yaml"
    if not approval_id.startswith("APR-") or not record.is_file():
        raise ValueError(f"no approval record {approval_id}")
    text = record.read_text(encoding="utf-8")
    approval = yaml.safe_load(text)
    if approval.get("decision") != "approved":
        raise ValueError(f"{approval_id} is not an approved decision")
    if ws.engagement_id not in text:
        raise ValueError(
            f"{approval_id} does not name engagement {ws.engagement_id}; a person must approve these values"
        )
    path = ws.path("snapshot/assumptions.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["status"], data["confirmed_by_approval"] = "confirmed", approval_id
    Assumptions.model_validate(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False, width=140), encoding="utf-8")
    ws.audit("assumptions_confirmed", approval=approval_id)
    return {"status": "confirmed", "approval": approval_id}


def checksum(ws: Workspace) -> str:
    h = hashlib.sha256()
    for name in ("wbs.yaml", "assumptions.yaml"):
        h.update(sha256_bytes(ws.path(f"snapshot/{name}").read_bytes().replace(b"\r\n", b"\n")).encode())
    return h.hexdigest()


__all__ = [
    "checksum",
    "confirm_assumptions",
    "create_snapshot",
    "load_pack",
    "set_assumption",
    "snapshot_meta",
    "snapshot_pack",
    "write_drivers",
]
