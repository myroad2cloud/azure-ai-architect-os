"""The committed registries, schemas and synthetic workspace are valid."""

import pytest
from pydantic import ValidationError

from engines.estimation import WorkBreakdownSpec, build_work_breakdown
from engines.validation.__main__ import REPO_ROOT, check_engagement, check_schemas
from engines.validation.registry import REGISTRIES, Assumptions, Repository, load_registry, load_yaml


@pytest.mark.parametrize("relative", sorted(REGISTRIES))
def test_registry_valid(relative):
    load_registry(REPO_ROOT, relative)


def test_all_candidates_retained_and_none_approved():
    registry = load_registry(REPO_ROOT, "config/registry/github-repositories.yaml")
    assert [r.id for r in registry.repositories] == [f"{n:02d}" for n in range(1, 30)]
    assert {r.approval_status for r in registry.repositories} == {"not-approved"}


def test_source_registries_complete():
    assert len(load_registry(REPO_ROOT, "config/registry/presentation-sources.yaml").sources) == 10
    assert len(load_registry(REPO_ROOT, "config/registry/estimation-sources.yaml").sources) == 3


IMPLEMENTED = {"/start", "/setup", "/intake", "/estimate", "/review", "/export", "/outcome", "/reset"}
STILL_PROPOSED = {"/presales", "/architect", "/create-ppt", "/create-doc", "/build", "/research", "/audit", "/content"}


def test_only_the_eight_workflow_commands_are_implemented_and_the_rest_stay_proposed():
    routes = load_registry(REPO_ROOT, "config/workflows/routing.yaml").routes
    assert len(routes) == len(IMPLEMENTED) + len(STILL_PROPOSED)
    assert {r.command for r in routes if r.status == "implemented"} == IMPLEMENTED
    assert {r.command for r in routes if r.status == "proposed"} == STILL_PROPOSED


def test_illustrative_assumptions_name_their_confirmation():
    assumptions = load_registry(REPO_ROOT, "config/registry/illustrative-assumptions.yaml")
    assert (assumptions.status, assumptions.confirmed_by_approval) == ("confirmed", "APR-009")


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(confirmed_by_approval=None), "confirming approval"),
        (lambda d: d["policy"].update(target_gross_margin="1"), "margins"),
        (lambda d: d["policy"].update(contingency_rate=0.1), "valid string"),
        (lambda d: d["calendar"].update(productivity_factor="0"), "productivity"),
        (lambda d: d["day_rates"].append(d["day_rates"][0]), "duplicate day rate"),
        (lambda d: d["complexity"][0].update(demo_share="0.6"), "total 1"),
    ],
)
def test_invalid_assumptions_rejected(mutate, message):
    data = load_yaml(REPO_ROOT / "config/registry/illustrative-assumptions.yaml")
    mutate(data)
    with pytest.raises(ValidationError, match=message):
        Assumptions.model_validate(data)


def test_installed_without_approval_rejected():
    row = load_yaml(REPO_ROOT / "config/registry/github-repositories.yaml")["repositories"][0]
    with pytest.raises(ValidationError, match="without approval"):
        Repository.model_validate({**row, "installation_status": "installed"})


def test_duplicate_yaml_key_rejected(tmp_path):
    path = tmp_path / "x.yaml"
    path.write_text("a: 1\na: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate YAML key"):
        load_yaml(path)


def test_lock_matches_approved_versions():
    lock = (REPO_ROOT / "requirements.lock").read_text(encoding="utf-8").lower()
    for package in load_registry(REPO_ROOT, "config/registry/approved-versions.yaml").packages:
        if package.status == "approved":
            assert f"{package.name.lower()}=={package.version}" in lock


def test_schemas_current():
    check_schemas(REPO_ROOT)


def test_synthetic_workspace_valid():
    assert "version 2" in check_engagement(REPO_ROOT, "synthetic-demo")


def test_demo_cutovers_wait_for_network_and_security_checks():
    spec = WorkBreakdownSpec.model_validate(load_yaml(REPO_ROOT / "config/registry/synthetic-wbs.yaml"))
    assumptions = load_registry(REPO_ROOT, "config/registry/illustrative-assumptions.yaml")
    work = build_work_breakdown(spec, assumptions)
    cutovers = [t.spec for t in work.tasks if t.spec.cutover]
    assert cutovers and all({"WBS-011", "WBS-013"} <= set(t.depends_on) for t in cutovers)
    assert {r.role for r in spec.retained_roles} == {"project-manager", "delivery-director", "azure-architect"}


def test_rl_profile_covers_every_demo_role_and_phase():
    profile = load_registry(REPO_ROOT, "config/registry/synthetic-rl-profile.yaml")
    spec = WorkBreakdownSpec.model_validate(load_yaml(REPO_ROOT / "config/registry/synthetic-wbs.yaml"))
    assert set(spec.position_pool) <= set(profile.roles)
    assert {t.phase for t in spec.tasks} <= {p.id for p in profile.phases}
    assert {t.id for t in spec.tasks} <= set(profile.labels)
    assert (profile.status, profile.confirmed_by_approval) == ("confirmed", "APR-012")
