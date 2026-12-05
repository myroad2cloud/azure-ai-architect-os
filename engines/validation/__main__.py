"""Validate the repository: `python -m engines.validation [--export-schemas]`."""

import argparse
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from pydantic import BaseModel

from engines.model import records
from engines.storage.jsonio import canonical_bytes, parse_strict
from engines.storage.store import EngagementStore, approval_is_current
from engines.validation.registry import REGISTRIES, load_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS: dict[str, type[BaseModel]] = {
    "canonical-version": records.CanonicalVersion,
    "manifest": records.Manifest,
    "approval": records.Approval,
    "artifact": records.Artifact,
    "validation-result": records.ValidationResult,
}


def schema_bytes(name: str) -> bytes:
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema"}
    schema.update(SCHEMAS[name].model_json_schema(mode="validation"))
    return canonical_bytes(schema)


def check_schemas(repo_root: Path) -> None:
    for name in SCHEMAS:
        path = repo_root / "config" / "schemas" / f"{name}.schema.json"
        if not path.exists() or path.read_bytes() != schema_bytes(name):
            raise ValueError(f"{path.name} is missing or out of date; run with --export-schemas")
        Draft202012Validator.check_schema(parse_strict(path.read_bytes()))


def check_engagement(repo_root: Path, engagement_id: str) -> str:
    store = EngagementStore(repo_root / "engagements", engagement_id)
    manifest = store.manifest()
    snapshot = store.load_current()
    for name, relative in (
        ("manifest", "manifest.json"),
        ("canonical-version", f"canonical/v{snapshot.version:04d}.json"),
    ):
        schema = parse_strict((repo_root / "config" / "schemas" / f"{name}.schema.json").read_bytes())
        Draft202012Validator(schema).validate(parse_strict(store.resolve(relative).read_bytes()))
    current = 0
    for path in sorted(store.resolve("approvals").glob("*.json")):
        approval = records.Approval.model_validate_json(path.read_bytes())
        current += approval_is_current(approval, manifest)
    return f"version {snapshot.version}, state {manifest.state}, current approvals {current}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-schemas", action="store_true")
    args = parser.parse_args()

    if args.export_schemas:
        (REPO_ROOT / "config" / "schemas").mkdir(parents=True, exist_ok=True)
        for name in SCHEMAS:
            (REPO_ROOT / "config" / "schemas" / f"{name}.schema.json").write_bytes(schema_bytes(name))
        print(f"exported {len(SCHEMAS)} schemas")

    checks = [("schemas", lambda: check_schemas(REPO_ROOT) or f"{len(SCHEMAS)} current")]
    checks += [(rel, lambda rel=rel: load_registry(REPO_ROOT, rel) and "valid") for rel in REGISTRIES]
    checks += [("engagements/synthetic-demo", lambda: check_engagement(REPO_ROOT, "synthetic-demo"))]

    failed = 0
    for name, check in checks:
        try:
            print(f"PASS  {name}: {check()}")
        except Exception as error:  # report every failing check, then exit non-zero
            failed += 1
            print(f"FAIL  {name}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
