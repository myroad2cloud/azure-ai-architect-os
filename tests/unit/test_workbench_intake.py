"""Slice 1: chat and file intake, provenance, review, conflicts, questions, recovery and prompt-injection handling."""

import pytest

from engines.workbench import fixtures
from engines.workbench.service import create_engagement


@pytest.fixture
def bench(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    # the pack lives in the real repository; engagements are created under the temporary repo root
    return create_engagement("wb-test", "Workbench test", repo_root=repo)


@pytest.fixture
def bundle(tmp_path):
    return fixtures.build(tmp_path / "bundle")


def _upload(bench, path, origin="customer"):
    return bench.intake.add_upload(path.name, path.read_bytes(), origin)


def test_chat_only_creates_candidates_with_provenance(bench):
    result = bench.intake.add_chat(fixtures.CHAT_BRIEF, "customer")
    assert result["accepted"] and result["source"]["status"] == "ok"
    candidates = bench.intake.candidates()
    assert candidates and all(c["locator"].startswith("chat message SRC-001") for c in candidates)
    kinds = {c["type"] for c in candidates}
    assert {"requirement", "quantity", "date", "exclusion"} <= kinds
    assert all(c["statement_kind"] == "customer-statement" and c["capability"] == "rules" for c in candidates)


def test_architect_note_is_labelled_separately(bench):
    bench.intake.add_chat("We will assume the pilot wave must include 20 virtual machines.", "architect")
    assert {c["statement_kind"] for c in bench.intake.candidates()} == {"architect-assumption"}


def test_upload_only_and_mixed_submissions(bench, bundle):
    for role in ("rfp", "inventory", "annex", "proposal"):
        assert _upload(bench, bundle[role])["accepted"]
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    sources = bench.intake.sources()
    assert [s["kind"] for s in sources] == ["file", "file", "file", "file", "chat"]
    assert all(s["status"] == "ok" for s in sources)


def test_provenance_locators_per_format(bench, bundle):
    for role in ("rfp", "inventory", "annex", "proposal"):
        _upload(bench, bundle[role])
    where = {c["source_id"]: c["locator"] for c in bench.intake.candidates()}
    locators = " | ".join(c["locator"] for c in bench.intake.candidates())
    assert "heading '1. Scope'" in locators  # Word heading
    assert "table 1, row 3" in locators or "heading '3. Commercial', table 1" in locators  # Word table
    assert "sheet 'Inventory'!A2:" in locators  # Excel sheet and range
    assert "page 1" in locators  # PDF page
    assert "slide 3" in locators  # PowerPoint slide
    assert where


def test_inventory_counts_become_quantity_candidates_and_conflict_with_chat(bench, bundle):
    _upload(bench, bundle["inventory"])
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    view = bench.intake.view()
    quantities = {(c["driver"], c["value"]) for c in view["candidates"] if c["type"] == "quantity"}
    assert ("vm_count", 500) in quantities and ("vm_count", 450) in quantities
    assert any(c["kind"] == "quantity" and c["subject"] == "vm_count" for c in view["conflicts"])


def test_chat_deadline_conflicts_with_rfp_and_shows_both_sources(bench, bundle):
    _upload(bench, bundle["rfp"])
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    conflict = next(c for c in bench.intake.view()["conflicts"] if c["kind"] == "date")
    assert {i["value"] for i in conflict["items"]} == {"2027-06-30", "2027-09-30"}
    assert len({i["source_id"] for i in conflict["items"]}) == 2


def test_scanned_pdf_needs_ocr_and_other_files_still_work(bench, bundle):
    result = _upload(bench, bundle["scanned"])
    assert result["source"]["status"] == "needs-ocr" and "OCR" in " ".join(result["source"]["notes"])
    assert _upload(bench, bundle["rfp"])["source"]["status"] == "ok"


def test_bad_inputs_are_rejected_without_blocking_the_rest(bench, bundle):
    assert not bench.intake.add_upload("macro.xlsm", b"x" * 10)["accepted"]
    assert not bench.intake.add_upload("empty.txt", b"")["accepted"]
    assert not bench.intake.add_upload("..\\..\\evil.exe", b"MZ")["accepted"]
    broken = bench.intake.add_upload("broken.docx", b"this is not a zip file")
    assert broken["accepted"] and broken["source"]["status"] == "failed"
    assert _upload(bench, bundle["rfp"])["source"]["status"] == "ok"


def test_oversized_file_rejected(bench):
    from engines.workbench import intake

    result = bench.intake.add_upload("big.txt", b"a" * (intake.MAX_BYTES + 1))
    assert not result["accepted"] and "larger than" in result["reason"]


def test_embedded_instructions_are_ignored_not_obeyed(bench, bundle):
    result = _upload(bench, bundle["injected"])
    assert any("instruction-like" in n for n in result["source"]["notes"])
    texts = " ".join(c["text"] for c in bench.intake.candidates()).lower()
    assert "ignore previous" not in texts and "attacker.example" not in texts
    assert any("hypercare for 4 weeks" in c["text"] for c in bench.intake.candidates())  # legitimate content survives
    version_before = bench.ws.store.load_current().version
    bench.intake.commit_accepted()
    assert bench.ws.store.load_current().version == version_before  # nothing was accepted: no edit


def test_review_queue_does_not_touch_canonical_until_commit(bench):
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    assert bench.ws.store.load_current().requirements == ()
    first = next(c for c in bench.intake.candidates() if c["type"] == "requirement")
    bench.intake.review(first["id"], "accept")
    assert bench.ws.store.load_current().requirements == ()
    result = bench.intake.commit_accepted()
    current = bench.ws.store.load_current()
    assert result["version"] == 2 == current.version
    req = current.requirements[0]
    assert req.verbatim == first["text"] and "chat message" in req.location and req.status == "clarification-required"
    assert any(e.kind == "user-statement" for e in current.evidence)


def test_correct_reject_defer_and_double_commit(bench):
    bench.intake.add_chat("The Supplier shall migrate 500 virtual machines. The Supplier must keep UK South residency.")
    reqs = [c for c in bench.intake.candidates() if c["type"] == "requirement"]
    bench.intake.review(reqs[0]["id"], "correct", "Migrate 500 VMs in waves of at most 40")
    bench.intake.review(reqs[1]["id"], "reject")
    with pytest.raises(ValueError):
        bench.intake.review(reqs[0]["id"], "correct", " ")
    bench.intake.commit_accepted()
    req = bench.ws.store.load_current().requirements[0]
    assert req.acceptance_criteria == ("Architect's reading: Migrate 500 VMs in waves of at most 40",)
    assert not bench.intake.commit_accepted()["changed"]
    with pytest.raises(ValueError):
        bench.intake.review(reqs[0]["id"], "accept")


def test_uploaded_file_is_hash_bound_evidence(bench, bundle):
    _upload(bench, bundle["rfp"])
    req = next(c for c in bench.intake.candidates() if c["type"] == "requirement")
    bench.intake.review(req["id"], "accept")
    bench.intake.commit_accepted()
    evidence = next(e for e in bench.ws.store.load_current().evidence if e.kind == "input-file")
    assert evidence.sha256 and evidence.locator.startswith("inputs/src-")
    bench.ws.store.resolve(evidence.locator).write_bytes(b"tampered")  # changed evidence is detected by storage
    with pytest.raises(Exception, match="changed"):
        bench.ws.store.load_current()


def test_questions_are_material_and_answers_become_clarifications(bench):
    bench.intake.add_chat("Move the estate to Azure.")
    ids = {q["prompt_id"] for q in bench.intake.view()["questions"]}
    assert {"DP-01", "DP-02", "DP-05"} <= ids and "DP-12" not in ids  # only material prompts are asked
    bench.intake.add_chat(fixtures.CHAT_BRIEF)
    after = {q["prompt_id"] for q in bench.intake.view()["questions"]}
    assert "DP-01" not in after and "DP-05" not in after and "DP-02" not in after
    bench.intake.answer("DP-06", "ExpressRoute 1 Gbps circuit exists.")
    bench.intake.commit_accepted()
    clarifications = {c.question: c for c in bench.ws.store.load_current().clarifications}
    answered = [c for c in clarifications.values() if c.state == "answered"]
    assert answered and answered[0].answer == "ExpressRoute 1 Gbps circuit exists."


def test_audit_log_holds_metadata_only(bench):
    bench.intake.add_chat("The Supplier shall protect SECRET-TOKEN-12345 for customer Contoso.")
    log = bench.ws.path("audit.jsonl").read_text(encoding="utf-8")
    assert "SECRET-TOKEN" not in log and "Contoso" not in log and "source_added" in log


def test_tier_and_level_numbers_are_not_quantities(bench):
    bench.intake.add_chat(
        "Recovery time objective is 4 hours for tier 1 applications. We run 120 applications in total."
    )
    values = [(c["driver"], c["value"], c["matched"]) for c in bench.intake.candidates() if c["type"] == "quantity"]
    assert values == [("application_count", 120, "120 applications")]


# ----- subset quantities (pilot waves, batches, phases) are not the estate size -----
def _quantities(bench):
    return [
        (c.get("driver"), c["value"], c.get("scope", "total"))
        for c in bench.intake.candidates()
        if c["type"] == "quantity"
    ]


def test_pilot_wave_quantity_is_a_labelled_subset_and_never_a_conflict(bench, bundle):
    bench.intake.add_chat("We think there are around 500 servers.")
    bench.intake.add_upload("contoso-rfp.docx", bundle["rfp"].read_bytes())
    found = bench.intake.candidates()
    pilot = next(c for c in found if c["type"] == "quantity" and c["value"] == 20)
    assert pilot["scope"] == "subset" and pilot["driver"] is None and pilot["subset_of"] == "vm_count"
    assert "pilot wave" in pilot["text"] and pilot["locator"]  # kept, with its source, not dropped
    assert not any(c["subject"] == "vm_count" for c in bench.intake.view()["conflicts"] if c["kind"] == "quantity")


def test_real_quantity_conflict_is_still_reported_and_waves_total_stays_a_total(bench):
    bench.intake.add_chat("We think there are around 450 servers.")
    bench.intake.add_chat("The Supplier shall migrate 500 virtual machines in three waves.")
    assert ("vm_count", 500, "total") in _quantities(bench)
    conflict = next(c for c in bench.intake.view()["conflicts"] if c["subject"] == "vm_count")
    assert {i["value"] for i in conflict["items"]} == {450, 500}


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("An initial batch of 25 servers moves first.", [("vm_count", 25, "subset")]),
        ("Of the estate, of which 40 databases are SQL Server.", [("database_count", 40, "subset")]),
        ("Pilot: 20 VMs before the main waves.", [("vm_count", 20, "subset")]),
        (
            "20 VMs in the pilot wave and 480 in the main waves, 500 virtual machines in total.",
            [("vm_count", 20, "subset"), ("vm_count", 500, "total")],
        ),
        ("The first wave covers 30 applications.", [("application_count", 30, "subset")]),
        ("Each wave moves about 40 servers.", [("vm_count", 40, "subset")]),
        ("A trial of 5 databases will be run.", [("database_count", 5, "subset")]),
        ("Phase 2 includes 60 applications.", [("application_count", 60, "subset")]),
        (
            "There are 120 applications in total, including a pilot of 10 applications.",
            [("application_count", 120, "total"), ("application_count", 10, "subset")],
        ),
        ("The estate is 300 virtual machines.", [("vm_count", 300, "total")]),
        ("Migrate 200 virtual machines.", [("vm_count", 200, "total")]),
    ],
)
def test_adversarial_phrasings_for_subset_and_total(bench, sentence, expected):
    bench.intake.add_chat(sentence)
    got = [(d or s_of, v, scope) for (d, v, scope), s_of in zip(_quantities(bench), _subset_of(bench), strict=True)]
    assert sorted(got) == sorted(expected), sentence


def _subset_of(bench):
    return [c.get("subset_of") for c in bench.intake.candidates() if c["type"] == "quantity"]


def test_subset_quantities_never_become_driver_suggestions(bench, bundle):
    bench.intake.add_upload("contoso-rfp.docx", bundle["rfp"].read_bytes())
    pilot = next(c for c in bench.intake.candidates() if c["type"] == "quantity" and c.get("scope") == "subset")
    bench.intake.review(pilot["id"], "accept")
    assert all(s["value"] != 20 for s in bench.design.driver_suggestions())


def test_subset_wording_away_from_the_number_is_flagged_ambiguous_not_guessed(bench):
    bench.intake.add_chat(
        "During the pilot phase of the programme, which runs in the spring, the supplier shall migrate 80 servers."
    )
    (found,) = [c for c in bench.intake.candidates() if c["type"] == "quantity"]
    assert found["scope"] == "ambiguous" and found["driver"] == "vm_count"  # still a driver, so a conflict shows


def test_total_next_to_a_subset_is_not_flagged_ambiguous(bench):
    bench.intake.add_chat("There are 450 servers, with a first batch of 30 servers.")
    assert sorted(_quantities(bench), key=lambda q: q[1]) == [(None, 30, "subset"), ("vm_count", 450, "total")]
