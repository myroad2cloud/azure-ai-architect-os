"""Employee bands are synthetic labels: the owner's role table is enforced and the chart is reproducible."""

# ruff: noqa: E501  (exact message text)

import importlib.util
import json

import pytest

from engines.staffing.bands import REGISTRY, demo_band, load_rules, validate_band
from engines.validation.__main__ import REPO_ROOT

RULES = load_rules()
OWNER_TABLE = {
    "Azure Architect": {"SA", "M"},
    "Azure Senior Architect": {"SM", "AD"},
    "Azure IaC Engineer": {"A", "SA"},
    "Azure DevOps Engineer": {"A", "SA"},
    "Azure Database Engineer": {"A", "SA"},
    "Azure Database Architect": {"M", "SM"},
    "Migration Engineer": {"A", "SA"},
    "Migration Architect": {"M", "SM"},
    "Azure DevOps Architect": {"M", "SM"},
    "Project Manager": {"M", "SM", "AD"},
}


def test_registry_matches_the_owners_table_and_is_marked_synthetic():
    assert {role: set(allowed) for role, allowed in RULES.roles.items()} == OWNER_TABLE
    assert RULES.codes == ("A", "SA", "M", "SM", "AD", "D")
    head = REGISTRY.read_text(encoding="utf-8")[:400]
    assert "SYNTHETIC" in head


@pytest.mark.parametrize("role", sorted(OWNER_TABLE))
def test_every_allowed_band_passes_and_every_other_band_fails(role):
    for code in RULES.codes:
        found = validate_band("POS-01", role, code, RULES)
        assert (found == []) == (code in OWNER_TABLE[role]), (role, code)


def test_disallowed_band_names_position_role_and_band():
    (v,) = validate_band("POS-014", "Azure Architect", "A", RULES)
    assert v.code == "BAND_NOT_ALLOWED"
    assert (
        v.detail
        == "Position POS-014: band Associate is not allowed for role Azure Architect (allowed: Senior Associate, Manager)."
    )


def test_missing_and_unknown_bands_fail():
    assert validate_band("POS-01", "Project Manager", None, RULES)[0].code == "BAND_MISSING"
    assert validate_band("POS-01", "Project Manager", "", RULES)[0].code == "BAND_MISSING"
    assert validate_band("POS-01", "Project Manager", "VP", RULES)[0].code == "BAND_UNKNOWN"


def test_a_role_without_an_owner_rule_is_not_checked():
    assert validate_band("POS-01", "Application Engineer", None, RULES) == []


def test_director_band_is_unused_and_every_demo_band_is_allowed():
    assert not any("D" in allowed for allowed in RULES.roles.values())
    for estimate_role, owner_role in RULES.demo_roles.items():
        assert validate_band("X-01", owner_role, demo_band(estimate_role), RULES) == []


def test_bands_do_not_touch_the_split_rule_or_the_cost():
    from engines.staffing import Position

    assert set(Position.__dataclass_fields__) == {"position_id", "role", "tower", "skills"}


def test_published_chart_is_what_the_script_draws():
    spec = importlib.util.spec_from_file_location("build_staffing_chart", REPO_ROOT / "scripts/build_staffing_chart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not module.ESTIMATE.is_file():
        pytest.skip("the saved estimate is not tracked in Git; run the estimate to regenerate it")
    drawn = module.build()
    assert drawn == (REPO_ROOT / "site/staffing.svg").read_text(encoding="utf-8")
    estimate = json.loads(module.ESTIMATE.read_text(encoding="utf-8"))
    assigned = [p for p in estimate["schedule"]["positions"] if sum(p["weeks"]) > 0]
    assert drawn.count('rx="4"') == len(assigned) == 51
