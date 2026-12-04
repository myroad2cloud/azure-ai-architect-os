"""The Pre-Sales Tools Hub fixture: allowlisted, linked, reconciled and free of restricted values."""

import copy
import json

import pytest

from engines.workbench import guards, hubdata
from engines.workbench.hubdata import CASE_FILE, CLAIMS_FILE, OUT_DIR, validate
from engines.workbench.workspace import REPO_ROOT

CASE = json.loads((OUT_DIR / CASE_FILE).read_text(encoding="utf-8"))
CLAIMS = json.loads((OUT_DIR / CLAIMS_FILE).read_text(encoding="utf-8"))
TRACE = hubdata.load_trace()


def fresh():
    return copy.deepcopy(CASE), copy.deepcopy(CLAIMS)


def test_committed_fixture_is_valid_and_pinned_to_the_snapshot():
    assert validate(CASE, CLAIMS) == []
    assert CASE["source"]["snapshot_sha256"] == TRACE["snapshot"]["sha256"] == CLAIMS["source"]["snapshot_sha256"]
    assert CASE["source"]["snapshot_id"] == TRACE["snapshot"]["id"]
    assert CASE["source"]["status"].startswith("DRAFT")


def test_committed_files_use_the_canonical_rendering():
    assert (OUT_DIR / CASE_FILE).read_text(encoding="utf-8") == hubdata.render(CASE)
    assert (OUT_DIR / CLAIMS_FILE).read_text(encoding="utf-8") == hubdata.render(CLAIMS)


def test_e05_one_requirement_is_fully_traced_and_one_link_is_missing():
    by_id = {r["id"]: r for r in CASE["requirements"]}
    assert by_id["REQ-007"]["trace_status"] == "traced"
    assert (by_id["REQ-007"]["decision"], by_id["REQ-007"]["gate"], by_id["REQ-007"]["work_packages"]) == (
        "DEC-004",
        "G4",
        ["WBS-006"],
    )
    gate = next(g for g in CASE["gates"] if g["id"] == "G4")
    assert gate["owner"] == "delivery director" and "WBS-006" in gate["follows"]
    wp = next(w for w in CASE["work_packages"] if w["id"] == "WBS-006")
    assert wp["positions"] and wp["gates"] == ["G4"] and wp["hours"] > 0
    assert by_id["REQ-011"]["trace_status"] == "missing"
    assert by_id["REQ-011"]["missing"] == ["decision", "gate", "work package"]
    assert "backups" in by_id["REQ-011"]["text"].lower()


def test_trace_links_are_labelled_as_curated_and_unreviewed():
    assert "not been reviewed by a person" in CASE["notes"]["trace"]
    assert TRACE["status"] == "curated-demo-link-not-reviewed-by-a-person"


def test_e06_scenarios_carry_method_status_and_run_settings():
    by_id = {s["id"]: s for s in CASE["scenarios"]}
    assert set(by_id) == {"baseline", "rate-increase", "productivity-reduction", "delay", "scope-increase"}
    assert by_id["rate-increase"]["method"] == "same plan repriced" and by_id["rate-increase"]["run"]["stages"] >= 0
    assert by_id["productivity-reduction"]["changed_input"] == "productivity factor 0.70"
    delay = by_id["delay"]
    assert delay["status_label"].startswith("Proven infeasible") and delay["run"]["proof"] == "capacity pre-check"
    assert delay["total_cost"] is None
    for key in ("baseline", "productivity-reduction", "scope-increase"):
        assert by_id[key]["run"]["solver"] and by_id[key]["run"]["seed"] is not None
        assert by_id[key]["status_label"] == "feasible-not-proven-optimal"


def test_e07_claims_keep_qualifications_and_unverified_stays_unverified():
    by_id = {c["id"]: c for c in CLAIMS["claims"]}
    assert by_id["CLM-005"]["verdict"] == "Unverified" and by_id["CLM-005"]["evidence"] == []
    assert by_id["CLM-005"]["proposed_wording"] == "" and by_id["CLM-005"]["open_question"]
    for cid in ("CLM-002", "CLM-004"):
        assert by_id[cid]["verdict"] == "Verified with conditions" and by_id[cid]["conditions"].strip()
        assert any(e["fetched"] for e in by_id[cid]["evidence"])
    for cid in ("CLM-001", "CLM-003"):
        assert by_id[cid]["verdict"] == "Contradicted" and by_id[cid]["proposed_wording"]
    assert all(c["review"] in ("AI-assisted draft, not a person's review", "Not reviewed") for c in CLAIMS["claims"])


def test_staffing_numbers_reconcile_with_the_positions():
    weekly = [sum(p["weeks"][i] for p in CASE["positions"]) for i in range(CASE["weeks"])]
    assert weekly == CASE["weekly_headcount"]
    assert max(weekly) == CASE["headline"]["peak_team"] == 26
    assert CASE["metrics"]["peak_weeks"] == [i + 1 for i, n in enumerate(weekly) if n == 26]
    assert len(CASE["positions"]) == CASE["headline"]["positions"] == 63


MUTATIONS = {
    "a duplicate position ID": (lambda c, k: c["positions"].append(copy.deepcopy(c["positions"][0])), "duplicate ID"),
    "a fractional value": (lambda c, k: c["positions"][0]["weeks"].__setitem__(3, 0.5), "NOT_INTEGER"),
    "a negative value": (lambda c, k: c["positions"][0]["weeks"].__setitem__(3, -1), "NOT_BINARY"),
    "an interrupted block": (lambda c, k: c["positions"][0]["weeks"].__setitem__(2, 0), "INTERMITTENT"),
    "a missing gate": (lambda c, k: c["requirements"][3].__setitem__("gate", "G9"), "gate G9 does not exist"),
    "a missing work package": (
        lambda c, k: c["requirements"][3]["work_packages"].append("WBS-099"),
        "work package WBS-099 does not exist",
    ),
    "a headcount that does not add up": (lambda c, k: c["weekly_headcount"].__setitem__(5, 99), "weekly headcount"),
    "an unsupported version": (lambda c, k: c.__setitem__("fixture_version", 99), "unsupported fixture_version"),
    "an extra field": (lambda c, k: c.__setitem__("rates", []), "allowlist"),
    "a proven-infeasible scenario without proof": (
        lambda c, k: c["scenarios"][3]["run"].__setitem__("proof", None),
        "without a recorded proof",
    ),
    "a verified claim without fetched evidence": (
        lambda c, k: [e.__setitem__("fetched", False) for e in k["claims"][1]["evidence"]],
        "without fetched official evidence",
    ),
    "a conditional claim that lost its conditions": (
        lambda c, k: k["claims"][1].__setitem__("conditions", ""),
        "lost its conditions",
    ),
    "an unverified claim with proposed wording": (
        lambda c, k: k["claims"][4].__setitem__("proposed_wording", "It works."),
        "unverified claim",
    ),
    "evidence from outside Microsoft Learn": (
        lambda c, k: k["claims"][0]["evidence"][0].__setitem__("url", "https://example.com/x"),
        "not from learn.microsoft.com",
    ),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_a_broken_fixture_is_rejected_and_names_the_problem(name):
    change, expected = MUTATIONS[name]
    case, claims = fresh()
    change(case, claims)
    problems = validate(case, claims)
    assert any(expected in p for p in problems), problems


def test_e10_seeded_internal_values_are_caught():
    snap = {
        "labour": {
            "delivery_cost": "1583956.00",
            "contingency": "143996.00",
            "cost_with_contingency": "1727952.00",
            "target_margin": "777777.00",
            "target_price": "2385774.29",
        },
        "estimate": {"metrics": {"idle_cost": "551975.64"}},
        "rates": [{"cost": "412", "bill": "655"}],
        "positions": [{"cost": "98765.43"}],
    }
    text = '{"a": "1,727,952.00", "b": "USD 412", "c": "day rate", "d": "98,765.43", "e": "777,777"}'
    found = hubdata.leaks(text, snap, CASE)
    assert any("1,7" in f for f in found) and any("98," in f for f in found) and any("777" in f for f in found)
    assert "a day rate appears" in found and any("day rate" in f for f in found)
    assert hubdata.leaks('{"price": "2,385,774.29"}', snap, CASE) == []  # the headline price is allowed


def test_e10_no_restricted_fields_or_rates_in_the_published_data():
    text = (OUT_DIR / CASE_FILE).read_text(encoding="utf-8") + (OUT_DIR / CLAIMS_FILE).read_text(encoding="utf-8")
    for field in (
        '"rates"',
        '"cost"',
        '"paid_hours"',
        '"idle_cost"',
        '"target_margin"',
        '"delivery_cost"',
        '"unused_hours"',
    ):
        assert field not in text, field
    assert "engagements" not in text and "hub-case" not in text
    assert guards.public_leaks(REPO_ROOT, [OUT_DIR / CASE_FILE, OUT_DIR / CLAIMS_FILE]) == []
