"""The committed registries, schemas and synthetic workspace are valid."""

import pytest
from pydantic import ValidationError

from engines.validation.__main__ import REPO_ROOT, check_engagement, check_schemas
from engines.validation.registry import REGISTRIES, Repository, load_registry, load_yaml


@pytest.mark.parametrize("relative", sorted(REGISTRIES))
def test_registry_valid(relative):
    load_registry(REPO_ROOT, relative)


def test_all_candidates_retained_and_none_approved():
    registry = load_registry(REPO_ROOT, "registry/github-repositories.yaml")
    assert [r.id for r in registry.repositories] == [f"{n:02d}" for n in range(1, 30)]
    assert {r.approval_status for r in registry.repositories} == {"not-approved"}


def test_source_registries_complete():
    assert len(load_registry(REPO_ROOT, "registry/presentation-sources.yaml").sources) == 10
    assert len(load_registry(REPO_ROOT, "registry/estimation-sources.yaml").sources) == 3


def test_nine_commands_all_proposed():
    routes = load_registry(REPO_ROOT, "workflows/routing.yaml").routes
    assert len(routes) == 9
    assert {r.status for r in routes} == {"proposed"}


def test_installed_without_approval_rejected():
    row = load_yaml(REPO_ROOT / "registry/github-repositories.yaml")["repositories"][0]
    with pytest.raises(ValidationError, match="without approval"):
        Repository.model_validate({**row, "installation_status": "installed"})


def test_duplicate_yaml_key_rejected(tmp_path):
    path = tmp_path / "x.yaml"
    path.write_text("a: 1\na: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate YAML key"):
        load_yaml(path)


def test_lock_matches_approved_versions():
    lock = (REPO_ROOT / "requirements.lock").read_text(encoding="utf-8").lower()
    for package in load_registry(REPO_ROOT, "registry/approved-versions.yaml").packages:
        if package.status == "approved":
            assert f"{package.name.lower()}=={package.version}" in lock


def test_schemas_current():
    check_schemas(REPO_ROOT)


def test_synthetic_workspace_valid():
    assert "version 1" in check_engagement(REPO_ROOT, "synthetic-demo")
