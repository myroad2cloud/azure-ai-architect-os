"""Slice 2: pack snapshot, drivers, decisions, gaps, traceability, estimate hooks, consumption lines and recovery."""

import pytest

from engines import pipeline
from engines.workbench import fixtures, pack
from engines.workbench.service import create_engagement


@pytest.fixture
def bench(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    return create_engagement("wb-design", "Design test", repo_root=repo)


def _quantity_candidate(bench, driver, value):
    return next(
        c
        for c in bench.intake.candidates()
        if c["type"] == "quantity" and c.get("driver") == driver and c["value"] == value
    )


def test_snapshot_is_a_copy_and_pack_update_does_not_change_it(bench):
    meta = pack.snapshot_meta(bench.ws)
    assert meta["pack_id"] == "azure-landing-zone-migration" and meta["pack_version"] == "1.0.0"
    before = bench.ws.path("snapshot/wbs.yaml").read_bytes()
    with pytest.raises(ValueError, match="already has a pack snapshot"):
        pack.create_snapshot(bench.ws, "azure-landing-zone-migration", "1.0.0")
    assert bench.ws.path("snapshot/wbs.yaml").read_bytes() == before


def test_drivers_come_from_accepted_requirements_and_resize_the_wbs(bench, tmp_path):
    files = fixtures.build(tmp_path / "bundle")
    bench.intake.add_upload("contoso-inventory.xlsx", files["inventory"].read_bytes())
    vm = _quantity_candidate(bench, "vm_count", 500)
    assert bench.design.driver_suggestions() == []  # nothing offered until the architect accepts the item
    bench.intake.review(vm["id"], "accept")
    suggestion = bench.design.driver_suggestions()[0]
    assert suggestion["driver"] == "vm_count" and suggestion["value"] == 500
    bench.design.set_driver("vm_count", 480, candidate_ids=[vm["id"]])
    _, spec, _ = pipeline.load_inputs(bench.ws.repo_root, bench.ws.engagement_id)
    assert {t.id: t.quantity for t in spec.tasks}["WBS-006"] == 480 and {t.id: t.quantity for t in spec.tasks}[
        "WBS-001"
    ] == 480
    with pytest.raises(ValueError):
        bench.design.set_driver("vm_count", 0)
    with pytest.raises(ValueError):
        bench.design.set_driver("vm_count", 12.5)


def test_material_edit_flags_the_estimate_and_review(bench):
    bench.design.set_driver("application_count", 90)
    flags = [f for f in bench.ws.read("flags.json", []) if f["open"]]
    assert {f["kind"] for f in flags} == {"estimate", "review"}
    assert any(g["kind"] == "flag" for g in bench.design.gaps())


def test_decisions_are_architect_owned_and_unpriced_choices_stay_visible(bench):
    with pytest.raises(ValueError):
        bench.design.decide("DEC-P4", "replatform-databases", "  ")
    first = bench.design.decide("DEC-P4", "replatform-databases", "Customer wants managed databases", ["REQ-001"])
    assert first["state"] == "proposed"
    assert any(g["text"].startswith("Decision DEC-001 is proposed") for g in bench.design.gaps())
    bench.design.accept_decision(first["id"])
    assert bench.design.unpriced()[0]["option"].startswith("Rehost VMs and replatform")
    second = bench.design.decide("DEC-P4", "rehost", "Pilot first")
    states = {d["id"]: d["state"] for d in bench.design.decisions()}
    assert states[first["id"]] == "superseded" and states[second["id"]] == "proposed"
    with pytest.raises(ValueError):
        bench.design.decide("DEC-P4", "nonexistent", "x")


def test_excluding_scope_needs_a_reason_and_named_owners_are_a_gap(bench):
    with pytest.raises(ValueError):
        bench.design.set_scope("SA-05", False, "")
    bench.design.set_scope("SA-05", False, "Customer security team delivers this")
    assert next(a for a in bench.design.view()["scope_areas"] if a["id"] == "SA-05")["included"] is False
    assert any(g["kind"] == "owner" for g in bench.design.gaps())
    for role in ("Customer sponsor", "Customer technical owner"):
        bench.design.set_owner(role, "Named Person")
    assert not any(g["kind"] == "owner" for g in bench.design.gaps())


def test_assumption_edit_drops_confirmation_and_blocks_the_estimate(bench):
    assert pack.set_assumption(bench.ws, "policy", "contingency_rate", "0.15")["status"] == "proposed"
    job = bench.estimate.run(time_limit=5, scenarios=False)
    assert job["state"] == "failed" and "not confirmed" in job["error"]
    approvals = bench.ws.repo_root / "docs" / "approvals"
    approvals.mkdir(parents=True)
    for name, decision, scope in (
        ("APR-900", "approved", "wb-design edited contingency"),
        ("APR-901", "rejected", "wb-design"),
        ("APR-902", "approved", "another engagement"),
    ):
        (approvals / f"{name}.yaml").write_text(
            "\n".join([f"id: {name}", f"decision: {decision}", f"scope: [{scope}]", ""]), encoding="utf-8"
        )
    for bad, message in (
        ("APR-999", "no approval record"),
        ("APR-901", "not an approved"),
        ("APR-902", "does not name engagement"),
    ):
        with pytest.raises(ValueError, match=message):
            pack.confirm_assumptions(bench.ws, bad)
    assert pack.confirm_assumptions(bench.ws, "APR-900")["status"] == "confirmed"
    assert pipeline.load_inputs(bench.ws.repo_root, bench.ws.engagement_id)[0].confirmed_by_approval == "APR-900"
    assert bench.estimate.jobs()[-1]["state"] == "failed"


def test_consumption_lines_keep_unpriced_scope_visible_and_never_join_labour(bench):
    good = {
        "service": "Azure Virtual Machines",
        "region": "uksouth",
        "sku_or_meter": "D4s v5",
        "quantity": "10",
        "unit": "instances",
        "usage_assumption": "730 hours a month",
        "billing_interval": "monthly",
        "rate": "0.20",
        "rate_source": "manual entry",
        "rate_date": "2026-12-03",
    }
    bench.estimate.add_line(good)
    bench.estimate.add_line({**good, "service": "Azure Firewall", "sku_or_meter": "Standard", "rate": None})
    with pytest.raises(ValueError, match="rate source"):
        bench.estimate.add_line({**good, "rate_source": ""})
    with pytest.raises(ValueError):
        bench.estimate.add_line({**good, "billing_interval": "weekly"})
    summary = bench.estimate.commercial_summary()
    assert summary["consumption"]["monthly"] == "2.00" and summary["labour"] is None
    assert [u["service"] for u in summary["unpriced_lines"]] == ["Azure Firewall"]
    assert "not added to labour" in summary["note"]


def test_estimate_end_to_end_with_trace_metrics_and_recovery(bench, tmp_path):
    """Runs the real scheduler with a short limit, so the status is a time-limited result, not a proof of optimality."""
    files = fixtures.build(tmp_path / "bundle")
    bench.intake.add_upload("contoso-rfp.docx", files["rfp"].read_bytes())
    req = next(c for c in bench.intake.candidates() if c["type"] == "requirement")
    bench.intake.review(req["id"], "accept")
    bench.intake.commit_accepted()
    bench.design.decide("DEC-P1", "hub-spoke", "RFP asks for hub and spoke", ["REQ-001"])
    for name, value in (
        ("vm_count", 80),
        ("application_count", 16),
        ("database_count", 8),
    ):  # small case: solves in seconds
        bench.design.set_driver(name, value)
    job = bench.estimate.run(time_limit=40, scenarios=False)
    assert job["state"] == "done", job
    latest = bench.estimate.latest()
    assert latest["state"] == "current" and latest["solver_status"] in ("optimal", "feasible-not-proven-optimal")
    metrics = latest["metrics"]
    assert metrics["total_positions"] >= metrics["peak_concurrent_staffing"] >= 1
    assert "Not charged separately" in metrics["holiday_treatment"]
    assert latest["run"]["deterministic_time_per_stage"] == 40 and latest["labour"]["currency"] == "USD"
    assert not any(f["open"] and f["kind"] == "estimate" for f in bench.ws.read("flags.json", []))
    # quote line: inputs, rate source, work package and the requirement behind it
    positions = bench.ws.read("estimate_index.json", None)["positions"]
    retained = next(x for x in positions if not x["work_packages"])
    assert (
        "oversight" in bench.design.quote_line(retained["position_id"])["note"]
    )  # not tied to one work package, and says so
    position = next(x for x in positions if x["work_packages"])["position_id"]
    line = bench.design.quote_line(position)
    assert line["rate_source"].startswith("ILL-001") and line["work_packages"]
    assert "DRV:vm_count" in line["lineage"] or any(n.startswith("WBS-") for n in line["lineage"])
    # changing a requirement-derived driver reaches the work packages and the cost lines
    reach = bench.design.impact("DRV:vm_count")
    assert "WBS-006" in reach and any(n.startswith("COST:") for n in reach)
    # material edit makes the estimate stale but keeps the earlier result on disk
    first_files = sorted(p.name for p in bench.ws.store.resolve("outputs/internal").glob("estimate-v*.json"))
    bench.design.set_driver("vm_count", 450)
    assert bench.estimate.latest()["state"] == "stale"
    assert sorted(p.name for p in bench.ws.store.resolve("outputs/internal").glob("estimate-v*.json")) == first_files
    # a failed run keeps the earlier estimate, and the problem is reported
    pack.set_assumption(bench.ws, "calendar", "mobilisation_date", "2027-01-05")  # a Tuesday
    failed = bench.estimate.run(time_limit=5, scenarios=False)
    assert failed["state"] == "failed" and any(
        p.name for p in bench.ws.store.resolve("outputs/internal").glob("estimate-v*.json")
    )


def test_requirement_lineage_and_impact(bench, tmp_path):
    files = fixtures.build(tmp_path / "bundle")
    bench.intake.add_upload("contoso-rfp.docx", files["rfp"].read_bytes())
    req = next(c for c in bench.intake.candidates() if c["type"] == "requirement")
    bench.intake.review(req["id"], "accept")
    bench.intake.commit_accepted()
    decision = bench.design.decide("DEC-P1", "virtual-wan", "Many sites", ["REQ-001"])
    assert decision["id"] in bench.design.impact("REQ-001") and "WBS-010" in bench.design.impact("REQ-001")
    assert "SRC-001" in bench.design.lineage("REQ-001") and req["id"] in bench.design.lineage("REQ-001")
    assert "REQ-001" in bench.design.lineage(decision["id"])


def test_hook_inventory_lists_every_hook_as_built(bench):
    inventory = {h["event"]: h for h in bench.hook_inventory()}
    assert inventory["before_upload"]["handlers"] and inventory["before_estimate"]["handlers"]
    assert inventory["on_material_edit"]["handlers"] and inventory["before_mcp_call"]["status"].startswith("built")
    assert inventory["before_export"]["handlers"] and inventory["after_mcp_response"]["handlers"] is not None


def test_home_reports_next_action_and_gaps(bench):
    assert bench.home()["next_action"].startswith("Add a brief")
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    home = bench.home()
    assert home["version"] == 1 and "Review" in home["next_action"] and home["estimate"]["state"] == "none"
    assert {s["id"]: s["available"] for s in home["stages"]} == {
        "intake": True,
        "research": True,
        "design": True,
        "estimate": True,
        "review": True,
        "export": True,
    }


def test_cost_line_traces_through_the_accepted_assumption_to_the_source(bench, tmp_path):
    files = fixtures.build(tmp_path / "bundle")
    bench.intake.add_upload("contoso-inventory.xlsx", files["inventory"].read_bytes())
    vm = _quantity_candidate(bench, "vm_count", 500)
    bench.intake.review(vm["id"], "accept")
    bench.intake.commit_accepted()
    canonical_id = next(c for c in bench.intake.candidates() if c["id"] == vm["id"])["canonical_id"]
    bench.design.set_driver("vm_count", 500, candidate_ids=[vm["id"]])
    lineage = bench.design.lineage("WBS-006")
    assert canonical_id in lineage and vm["id"] in lineage and "SRC-001" in lineage and "DRV:vm_count" in lineage
    assert canonical_id.startswith("ASM-") and "WBS-006" in bench.design.impact(canonical_id)
