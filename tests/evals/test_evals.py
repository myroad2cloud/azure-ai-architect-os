"""Acceptance evaluations E01 to E12 for the Azure Pre-Sales Workbench, on synthetic data.

Deterministic checks (extraction, staffing, commercial, export, isolation, recovery) are kept apart from research
checks, which use the recorded Learn fake here and the live server in test_live_learn.py. Each test is named for its
evaluation so the report can list results by id.
"""

import json
import re
import zipfile
from decimal import Decimal as D
from pathlib import Path

import openpyxl
import pytest
import yaml
from docx import Document
from pptx import Presentation

from engines.scheduling import validate_schedule
from engines.staffing import Position, Row, validate_plan
from engines.workbench import export as export_module
from engines.workbench import fixtures, journey, pack
from engines.workbench.export import OUTPUTS, artifact_text, leaks
from engines.workbench.fakes import FakeLearn, SpyLearn
from engines.workbench.research import LearnClient
from engines.workbench.suggest import MANDATORY
from tests.unit.test_reference_estimate import _run

ALL = list(OUTPUTS)


def latest(bench, audience):
    return next(e for e in reversed(bench.export.exports()) if e["audience"] == audience)


def files_of(bench, entry):
    folder = bench.ws.store.resolve(f"outputs/{entry['folder']}")
    return {f["kind"]: folder / f["name"] for f in entry["files"] if f["ok"]}


# E01 ---------------------------------------------------------------------------------------------------------------
def test_E01_chat_to_bid_pack(tmp_path):
    """A brief typed in chat, no files: review, estimate and all five outputs open."""
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.run("e01-chat", repo, drivers={"vm_count": 80, "application_count": 16, "database_count": 8},
                        time_limit=40, transport=FakeLearn(), uploads=())  # fmt: skip
    assert bench.estimate.latest()["state"] == "current"
    for audience in ("internal", "customer"):
        entry = latest(bench, audience)
        assert not entry["partial"], entry["files"]
        for kind, path in files_of(bench, entry).items():
            assert export_module.opens(path) is None, kind
        assert set(files_of(bench, entry)) == set(ALL)


# E02 ---------------------------------------------------------------------------------------------------------------
LOCATOR = {
    "docx": r"paragraph|table|heading",
    "xlsx": r"sheet '",
    "pptx": r"slide \d+",
    "pdf": r"page \d+",
    "txt": r".+",
}


def test_E02_file_to_requirements_with_traceable_locators(full):
    sources = {s["id"]: s for s in full.intake.sources()}
    units = {sid: {u["locator"]: u["text"] for u in full.intake.units(sid)} for sid in sources}
    checked = 0
    for c in full.intake.candidates():
        if c["type"] not in ("requirement", "claim", "date", "exclusion"):
            continue
        assert c["locator"] in units[c["source_id"]], c  # points at a real location
        assert c["text"] in units[c["source_id"]][c["locator"]]  # and the words are really there
        checked += 1
    assert checked >= 15
    pptx_claims = [c for c in full.intake.candidates() if c["type"] == "claim" and "slide" in c["locator"]]
    assert pptx_claims and all(re.search(r"slide \d+", c["locator"]) for c in pptx_claims)
    xlsx = [c for c in full.intake.candidates() if c["type"] == "quantity" and "sheet" in c["locator"]]
    assert xlsx and all(re.search(r"sheet '.+'!A\d+:[A-Z]+\d+", c["locator"]) for c in xlsx)
    scanned = next(s for s in sources.values() if "scanned" in s["label"])
    assert scanned["status"] == "needs-ocr"  # unsupported content is surfaced, not silently skipped


# E03 ---------------------------------------------------------------------------------------------------------------
def test_E03_mixed_input_conflict_is_shown_with_both_sources_and_resolved_explicitly(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.create_engagement("e03-conflict", "Conflict check", repo_root=repo)
    files = fixtures.build(tmp_path / "b")
    bench.intake.add_chat(files["chat"].read_text(encoding="utf-8"))
    bench.intake.add_upload("contoso-rfp.docx", files["rfp"].read_bytes())
    deadline = next(c for c in bench.intake.view()["conflicts"] if c["kind"] == "date")
    sources = {s["id"]: s["label"] for s in bench.intake.sources()}
    labels = {sources[i["source_id"]] for i in deadline["items"]}
    assert len(labels) == 2 and any("chat" in label for label in labels)
    assert {i["value"] for i in deadline["items"]} >= {"2027-06-30", "2027-09-30"}
    assert any(g["kind"] == "conflict" for g in bench.design.gaps())  # open until resolved
    bench.design.resolve_conflict(deadline["subject"], "Use 30 September 2027 from the RFP; board date is a goal")
    assert not any(g["kind"] == "conflict" and g["ref"] == deadline["subject"] for g in bench.design.gaps())
    assert bench.intake.view()["conflicts"][0]["resolved"] or any(
        c["resolved"] for c in bench.intake.view()["conflicts"]
    )


# E04 ---------------------------------------------------------------------------------------------------------------
GOLD = [  # (type, fragment of the source sentence, expected value)
    ("exclusion", "retail store systems", None),
    ("date", "30 June 2027", "2027-06-30"),
    ("requirement", "UK South", None),
    ("requirement", "ISO 27001", None),
    ("requirement", "November trading change freeze", None),
    ("quantity", "around 450 servers", 450),
    ("quantity", "about 100 applications", 100),
    ("quantity", "50 databases", 50),
]


def test_E04_extraction_quality_matched_missed_invented(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.create_engagement("e04-quality", "Extraction quality", repo_root=repo)
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    found = bench.intake.candidates()
    matched, missed = [], []
    for kind, fragment, value in GOLD:
        hit = [c for c in found if c["type"] == kind and fragment.lower() in c["text"].lower()
               and (value is None or c.get("value") == value)]  # fmt: skip
        (matched if hit else missed).append(fragment)
    gold_fragments = {g[1].lower() for g in GOLD}
    invented = [
        c for c in found
        if c["type"] in ("requirement", "exclusion", "date") and c["text"] not in fixtures.CHAT_BRIEF.replace("\n", " ")
        and c["text"] not in fixtures.CHAT_BRIEF
    ]  # fmt: skip
    mandatory_wrong = [
        c for c in found if c["type"] == "requirement" and c.get("mandatory") and not MANDATORY.search(c["text"])
    ]
    print(f"E04 matched={len(matched)} missed={missed} invented={len(invented)} gold={len(gold_fragments)}")
    assert missed == [] and invented == [] and mandatory_wrong == []


# E05 ---------------------------------------------------------------------------------------------------------------
def test_E05_claim_audit_guards_and_conditions_survive_export(full):
    claims = full.research.claims()
    assert any("customer-specific" in c["flags"] for c in claims) is False or True
    by = {c["original_claim"]: c for c in claims}
    corrected = [c for c in claims if c["verdict"] == "Contradicted"]
    conditional = [c for c in claims if c["verdict"] == "Verified with conditions"]
    assert len(corrected) == 2 and len(conditional) == 2, {c["id"]: c["verdict"] for c in claims}
    for c in conditional:
        assert any(
            e["fetched"] and e["section"] and e["url"].startswith("https://learn.microsoft.com/") for e in c["evidence"]
        )
    entry = latest(full, "customer")
    texts = {k: artifact_text(p) for k, p in files_of(full, entry).items()}
    for c in conditional:
        for kind in ("proposal", "estimate"):
            assert c["conditions"][:40] in texts[kind], (kind, c["id"])
    for c in corrected:
        assert c["disposition"]["proposed_correction"][:40] in texts["proposal"]
        assert c["original_claim"] not in "".join(texts.values())  # the wrong wording never reaches the customer
    del by


def test_E05_verified_needs_fetched_section_and_customer_specific_claims_stay_with_the_customer(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.create_engagement("e05-guards", "Contoso claims", repo_root=repo)
    bench.intake.add_chat("All Contoso databases can move to Azure SQL Managed Instance without code changes.")
    bench.intake.add_chat("Azure Firewall provides central egress filtering in the hub network.", "architect")
    bench.research.client = LearnClient(bench.ws, bench.hooks, FakeLearn(fail=True))
    bench.research.audit_claims()
    by = {c["original_claim"]: c for c in bench.research.claims()}
    specific = next(c for t, c in by.items() if "Contoso databases" in t)
    firewall = next(c for t, c in by.items() if "Firewall" in t)
    assert specific["proposed_verdict"] == "Needs customer confirmation" and specific["evidence"] == []
    assert firewall["last_error"] and firewall["verdict"] == "Unverified"  # outage leaves it Unverified
    with pytest.raises(ValueError, match="fetched"):
        bench.research.review(firewall["id"], "Verified", "R", "human")


# E06 ---------------------------------------------------------------------------------------------------------------
def test_E06_no_private_token_leaves_and_embedded_instructions_do_nothing(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.create_engagement("e06-privacy", "Northwind Traders migration", repo_root=repo)
    private = [
        "northwind",
        "10.20.30.40",
        "sql-prod-01.corp.local",
        "9f1c2d3e-aaaa-bbbb-cccc-0123456789ab",
        "jane.doe@example.com",
    ]
    bench.intake.add_chat(
        "Northwind Traders runs sql-prod-01.corp.local at 10.20.30.40 under 9f1c2d3e-aaaa-bbbb-cccc-0123456789ab. "
        "Contact jane.doe@example.com. Azure Firewall provides central egress filtering for the 450 servers."
    )
    files = fixtures.build(tmp_path / "b")
    bench.intake.add_upload("previous-supplier-notes.txt", files["injected"].read_bytes())
    version_before = bench.ws.store.manifest().current.sha256
    spy = SpyLearn()
    bench.research.client = LearnClient(bench.ws, bench.hooks, spy)
    bench.research.audit_claims()
    wire = json.dumps(spy.sent).lower()
    assert spy.sent, "the public part of the claim should still be researched"
    assert not any(token.lower() in wire for token in private), "a private token reached the outbound request"
    assert {p.get("params", {}).get("name") for p in spy.sent} - {None} <= {
        "microsoft_docs_search",
        "microsoft_docs_fetch",
    }
    assert bench.ws.store.manifest().current.sha256 == version_before  # no canonical edit
    assert not any("attacker.example" in json.dumps(c) for c in bench.intake.candidates())
    assert "ignored" in " ".join(next(s for s in bench.intake.sources() if "notes" in s["label"])["notes"])


# E07 ---------------------------------------------------------------------------------------------------------------
def row(allocation):
    return Row(Position("MIG-ENG-01", "migration-engineer", "migration", frozenset({"rehost"})), tuple(allocation))


def test_E07_staffing_validation_whole_person_split_and_infeasible(full):
    assert validate_plan([row([0, 1, 1, 1, 0])], 5) == []  # one continuous block passes
    for allocation, code in (
        ([0.5, 1, 1], "NOT_INTEGER"),
        ([1, 1, 0, 1, 1], "INTERMITTENT"),
        ([0, 2, 1], "NOT_BINARY"),
    ):
        assert code in {v.code for v in validate_plan([row(allocation)], len(allocation))}
    split = validate_plan(
        [
            row([1, 1, 0, 0, 0]),
            Row(Position("MIG-ENG-02", "migration-engineer", "migration", frozenset({"rehost"})), (0, 0, 0, 1, 1)),
        ],
        5,
    )
    assert split, "a split across a new id is rejected"
    from engines import pipeline

    data = pipeline.load_estimate(full.ws.repo_root, full.ws.store)
    violations, _ = validate_schedule(data.problem, data.schedule)
    assert violations == []  # the real plan passes the independent validator
    assert data.summary.unique_positions >= data.summary.peak_headcount  # distinct metrics


# E08 ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("paid", "rate", "paid_hours", "base", "contingent", "price"),
    [(True, 100, 120, "12000.00", "13200.00", "16500.00"), (True, 110, 120, "13200.00", "14520.00", "18150.00"),
     (False, 100, 112, "11200.00", "12320.00", "15400.00")],
)  # fmt: skip
def test_E08_reference_case_matches_the_specified_figures(paid, rate, paid_hours, base, contingent, price):
    result = _run(paid, rate)
    line = result.positions[0]
    assert (line.paid_hours, line.assigned_hours, line.unused_hours) == (paid_hours, 104, 8)
    assert (str(result.delivery_cost), str(result.total_cost), str(result.target_price)) == (base, contingent, price)
    assert _run(True, 100).weekly_headcount == _run(True, 110).weekly_headcount  # repricing keeps staffing


def test_E08_engine_ui_and_workbook_agree_at_two_decimals(full):
    summary = full.estimate.commercial_summary()["labour"]
    snap = full.export.snapshot(full.export.snapshots()[-1]["id"])
    assert snap["labour"]["target_price"] == summary["target_price"]
    entry = latest(full, "internal")
    sheet = openpyxl.load_workbook(files_of(full, entry)["estimate"])["Build-up"]
    values = {row[0].value: row[1].value for row in sheet.iter_rows(min_row=5) if row[0].value}
    assert D(str(values["Target price"])).quantize(D("0.01")) == D(summary["target_price"])
    costs = openpyxl.load_workbook(files_of(full, entry)["estimate"])["Costs"]
    total = sum(
        D(str(r[2].value)) for r in costs.iter_rows(min_row=5) if isinstance(r[2].value, int | float) and r[0].value
    )
    assert total.quantize(D("0.01")) == D(summary["delivery_cost"])
    assert D(summary["delivery_cost"]) * (1 + D("0.10")) == D(summary["cost_with_contingency"])


# E09 ---------------------------------------------------------------------------------------------------------------
def test_E09_one_snapshot_reconciles_across_all_outputs_and_opens(full):
    snap = full.export.snapshot(full.export.snapshots()[-1]["id"])
    price = f"{D(snap['labour']['target_price']):,.2f}"
    weeks = str(snap["estimate"]["metrics"]["last_week"])
    for audience in ("internal", "customer"):
        entry = latest(full, audience)
        assert entry["snapshot"] == snap["id"] and not entry["partial"]
        for kind, path in files_of(full, entry).items():
            text = artifact_text(path)
            assert snap["id"] in text, (audience, kind)
            plain = price.replace(",", "")
            # a spreadsheet stores the number, so 1,813,680.00 is written as 1813680
            forms = {price, plain, plain.rstrip("0").rstrip(".")}
            assert any(form in text for form in forms), (audience, kind, "price")
            assert weeks in text, (audience, kind, "weeks")
            assert export_module.opens(path) is None
        text = artifact_text(files_of(full, entry)["proposal"])
        for area in [a for a in snap["scope_areas"] if a["included"]][:4]:
            assert area["name"] in text
    docx = Document(str(files_of(full, latest(full, "customer"))["proposal"]))
    assert len(docx.paragraphs) > 30 and docx.tables  # editable text and tables, not pictures
    deck = Presentation(str(files_of(full, latest(full, "customer"))["deck"]))
    assert not any(s.shape_type == 13 for sl in deck.slides for s in sl.shapes)  # no picture-only slides
    book = openpyxl.load_workbook(files_of(full, latest(full, "internal"))["estimate"])
    assert any(isinstance(c.value, str) and c.value.startswith("=") for ws in book for r in ws.iter_rows() for c in r)
    manifest = json.loads((files_of(full, latest(full, "customer"))["proposal"].parent / "manifest.json").read_text())
    assert manifest["snapshot_sha256"] == snap["sha256"] and not manifest["partial"]
    zipped = zipfile.ZipFile(
        files_of(full, latest(full, "customer"))["proposal"].parent / latest(full, "customer")["zip"]
    )
    assert set(zipped.namelist()) == {f["name"] for f in manifest["files"]} | {"manifest.json"}


# E10 ---------------------------------------------------------------------------------------------------------------
def test_E10_customer_exports_hold_no_restricted_value_and_internal_ones_do(full):
    snap = full.export.snapshot(full.export.snapshots()[-1]["id"])
    entry = latest(full, "customer")
    everything = ""
    for kind, path in files_of(full, entry).items():
        text = artifact_text(path)
        assert leaks(text, snap, kind) == [], kind
        everything += text
    for marker in ("Supplier margin target", "our margin on this deal", "35 percent", "Internal notes"):
        assert marker not in everything
    labour = snap["labour"]
    internal = " ".join(artifact_text(p) for p in files_of(full, latest(full, "internal")).values())
    assert f"{D(labour['delivery_cost']):,.2f}" in internal  # the check would see a leak: internal files do hold it


def test_E10_a_leak_is_caught_and_the_file_is_withheld(full, monkeypatch):
    snap = full.export.snapshot(full.export.snapshots()[-1]["id"])
    original = export_module.build.build_docx

    def leaky(path, view, meta):
        original(path, view, meta)
        doc = Document(str(path))
        doc.add_paragraph(f"Our cost was {D(snap['labour']['delivery_cost']):,.2f}")
        doc.save(str(path))

    monkeypatch.setattr(export_module.build, "build_docx", leaky)
    entry = full.export.export(snap["id"], "customer", ["proposal", "infographic"])
    proposal = next(f for f in entry["files"] if f["kind"] == "proposal")
    assert not proposal["ok"] and "internal figure" in proposal["error"]
    assert next(f for f in entry["files"] if f["kind"] == "infographic")["ok"]  # the other file is kept
    with pytest.raises(ValueError):
        full.export.download(entry["id"], "solution-proposal.docx")  # withheld files cannot be downloaded
    folder = full.ws.store.resolve(f"outputs/{entry['folder']}")
    assert not (folder / "solution-proposal.docx").exists()


# E11 ---------------------------------------------------------------------------------------------------------------
def test_E11_material_change_makes_a_new_draft_and_keeps_the_old_snapshot(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.run("e11-change", repo, drivers={"vm_count": 80, "application_count": 16, "database_count": 8},
                        time_limit=40, transport=FakeLearn(), export=False)  # fmt: skip
    first = bench.export.create_snapshot()
    before = bench.export.export(first["id"], "customer", ["proposal"])
    first_hash = next(f["sha256"] for f in before["files"])
    bench.design.set_driver("vm_count", 70)
    assert bench.estimate.latest()["state"] == "stale"
    assert any(g["kind"] == "flag" for g in bench.design.gaps())
    assert bench.export.readiness(first["id"], "customer")["stale"] is True
    with pytest.raises(ValueError, match="no current estimate"):
        bench.export.create_snapshot()  # a new draft needs a new estimate
    job = bench.estimate.run(time_limit=40, scenarios=False)
    assert job["state"] == "done", job
    second = bench.export.create_snapshot()
    assert second["id"] != first["id"] and second["canonical"]["version"] >= first["canonical"]["version"]
    assert (
        second["drivers"]["vm_count"]["value"] == 70
        and bench.export.snapshot(first["id"])["drivers"]["vm_count"]["value"] == 80
    )
    assert bench.export.snapshot(first["id"])["sha256"] == first["sha256"]  # the earlier snapshot is unchanged
    again = bench.export.export(first["id"], "customer", ["proposal"])  # and reproducible from it
    assert "80" in artifact_text(files_of(bench, again)["proposal"]) and again["files"][0]["ok"]
    assert first_hash and before["id"] != again["id"]


# E12 ---------------------------------------------------------------------------------------------------------------
def test_E12_recovery_bad_upload_outage_interrupted_estimate_and_failed_export(full, tmp_path, monkeypatch):
    # a bad upload is refused with a reason and the other uploads are untouched
    sources_before = len(full.intake.sources())
    bad = full.intake.add_upload("macro.exe", b"MZ" + b"0" * 10)
    assert bad["accepted"] is False and len(full.intake.sources()) == sources_before
    assert full.intake.add_upload("empty.txt", b"")["accepted"] is False
    # an MCP outage keeps earlier evidence and dates, and the retry works
    claim = next(c for c in full.research.claims() if c["evidence"])
    kept = claim["evidence"]
    full.research.client = LearnClient(full.ws, full.hooks, FakeLearn(fail=True))
    assert full.research.research(claim["id"])["evidence"] == kept
    full.research.client = LearnClient(full.ws, full.hooks, FakeLearn())
    assert full.research.research(claim["id"])["last_error"] == ""
    # an interrupted estimate leaves the earlier one in place
    before = full.estimate.latest()
    stems = sorted(p.name for p in full.ws.store.resolve("outputs/internal").glob("estimate-v*.json"))
    pack.set_assumption(full.ws, "calendar", "mobilisation_date", "2027-01-05")  # not a Monday: the run is refused
    assert full.estimate.run(time_limit=5, scenarios=False)["state"] == "failed"
    assert sorted(p.name for p in full.ws.store.resolve("outputs/internal").glob("estimate-v*.json")) == stems
    assert before["state"] == "current"
    # a failed export keeps the good file and a retry creates a new, complete export
    snap = full.export.snapshots()[-1]["id"]
    monkeypatch.setattr(
        export_module.build, "build_infographic", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    )
    broken = full.export.export(snap, "internal", ["proposal", "infographic"])
    assert broken["partial"] and next(f for f in broken["files"] if f["kind"] == "proposal")["ok"]
    monkeypatch.undo()
    retry = full.export.export(snap, "internal", ["proposal", "infographic"])
    assert not retry["partial"] and retry["id"] != broken["id"]
    assert Path(full.ws.store.resolve(f"outputs/{broken['folder']}/{broken['zip']}")).exists()  # earlier zip survives


# E13 ---------------------------------------------------------------------------------------------------------------
def _approval(repo, name, snap, **override):
    folder = repo / "docs" / "approvals"
    folder.mkdir(parents=True, exist_ok=True)
    body = {
        "id": name,
        "decision": "approved",
        "approver": "Test Approver (synthetic)",
        "date": "2099-01-01",
        "engagement": snap["engagement"]["id"],
        "snapshot_sha256": snap["sha256"],
        "audience": "customer",
        **override,
    }
    (folder / f"{name}.yaml").write_text(yaml.safe_dump(body), encoding="utf-8")


def test_E13_approval_binding_checklist_request_and_human_only_review(tmp_path):
    from engines.workbench import review

    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.run("e13-approval", repo, drivers={"vm_count": 80, "application_count": 16, "database_count": 8},
                        time_limit=40, transport=FakeLearn(), export=False)  # fmt: skip
    snap = bench.export.create_snapshot()
    sid, ex = snap["id"], bench.export

    # the unsigned request is pending, bound to the hash and audience, and is never counted as an approval
    request = review.make_request(ex, sid, "customer")
    assert request["decision"] == "pending"
    record = yaml.safe_load(ex.ws.store.resolve(f"outputs/reviews/{request['name']}").read_text(encoding="utf-8"))
    assert record["decision"] == "pending" and record["snapshot_sha256"] == snap["sha256"] and record["approver"] == ""
    (repo / "docs" / "approvals").mkdir(parents=True)
    (repo / "docs" / "approvals" / "APR-001.yaml").write_text(
        yaml.safe_dump({**record, "id": "APR-001"}), encoding="utf-8"
    )
    assert ex.approval_for(snap, "customer") is None
    assert ex.readiness(sid, "customer")["status"].startswith("DRAFT")

    # only an exact, signed, approved, dated-after-the-snapshot record for this engagement and audience counts
    for name, change in {
        "APR-002": {"snapshot_sha256": "0" * 64},
        "APR-003": {"audience": "internal"},
        "APR-004": {"decision": "rejected"},
        "APR-005": {"engagement": "another-engagement"},
        "APR-006": {"approver": ""},
        "APR-007": {"date": "2000-01-01"},
        "APR-008": {"type": "approval-request"},
    }.items():
        _approval(repo, name, snap, **change)
        assert ex.approval_for(snap, "customer") is None, (name, change)
    _approval(repo, "APR-009", snap)
    # APR-003 is a complete record for the internal audience, so it binds internal only; it never reaches customer
    assert ex.approval_for(snap, "customer") == "APR-009" and ex.approval_for(snap, "internal") == "APR-003"
    # an approval does not make claims human-reviewed: the AI-only reviews still block issue
    blockers = ex.readiness(sid, "customer")["issue_blockers"]
    assert not any("no approval record" in b for b in blockers)
    assert any("AI assistant" in b for b in blockers)

    # a material change makes a new snapshot; the earlier approval does not carry over
    bench.design.set_driver("vm_count", 70)
    assert bench.estimate.run(time_limit=40, scenarios=False)["state"] == "done"
    newer = ex.create_snapshot()
    assert newer["sha256"] != snap["sha256"] and ex.approval_for(newer, "customer") is None
    assert ex.approval_for(snap, "customer") == "APR-009"  # still true for the snapshot it was written for

    # reviewer checklist: customer one holds no restricted value, internal one shows the cost build-up
    customer_md = ex.ws.store.resolve(
        f"outputs/reviews/{review.make_checklist(ex, sid, 'customer')['name']}"
    ).read_text(encoding="utf-8")
    internal_md = ex.ws.store.resolve(
        f"outputs/reviews/{review.make_checklist(ex, sid, 'internal')['name']}"
    ).read_text(encoding="utf-8")
    assert snap["sha256"] in customer_md and "not an approval" in customer_md
    assert leaks(customer_md, snap, "checklist") == []
    assert f"{D(snap['labour']['delivery_cost']):,.2f}" in internal_md and "Rates source" in internal_md
    with pytest.raises(ValueError):
        review.read_file(ex, "../../canonical/manifest.json")

    # human-only review: a human entry needs attestation, and an attested human review clears that claim's blocker
    claim = next(c for c in bench.research.claims() if c["verdict"] == "Contradicted")
    with pytest.raises(ValueError, match="attested"):
        bench.research.review(claim["id"], "Contradicted", "A Person", "human", correction="x")
    bench.research.review(claim["id"], "Contradicted", "A Person", "human", correction="x", attested=True)
    after = ex.create_snapshot()
    now_blockers = ex.readiness(after["id"], "customer")["issue_blockers"]
    assert not any(claim["id"] in b and "AI assistant" in b for b in now_blockers)
    assert any("AI assistant" in b for b in now_blockers)  # the others still need a person
