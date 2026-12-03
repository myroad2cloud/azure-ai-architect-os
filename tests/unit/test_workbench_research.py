"""Research and claim review: query privacy, tool-result hygiene, evidence rules and outage handling. No network:
the Learn server is replaced by a recorded fake transport."""

import json

import pytest

from engines.workbench import fixtures
from engines.workbench.fakes import FakeLearn
from engines.workbench.research import (
    LearnClient,
    ResearchBlocked,
    query_problems,
    sanitise_query,
)
from engines.workbench.service import create_engagement


@pytest.fixture
def bench(tmp_path):
    b = create_engagement("claims-check", "Contoso Retail migration", repo_root=tmp_path)
    b.intake.add_chat(fixtures.CHAT_BRIEF)
    b.intake.add_chat("Azure Firewall provides central egress filtering in the hub network.", "architect")
    b.intake.add_chat("All Contoso databases can move to Azure SQL Managed Instance without code changes.")
    return b


def review_with(bench, transport):
    bench.research.client = LearnClient(bench.ws, bench.hooks, transport)
    return bench.research


def test_query_is_built_from_public_terms_only():
    query = sanitise_query(
        "Contoso must move 450 servers: Azure Firewall provides central egress filtering at 10.1.2.3"
    )
    assert query.startswith("azure firewall")
    assert not any(token in query for token in ("contoso", "450", "10.1.2.3"))
    assert query_problems(query, {"contoso"}) == []


@pytest.mark.parametrize(
    "bad,reason",
    [
        ("azure firewall contoso", "identifies the engagement"),
        ("azure firewall a.b@c.com", "email"),
        ("azure firewall 10.0.0.4", "IP address"),
        ("azure firewall 450 servers", "number"),
        ("central egress", "no known Azure product"),
    ],
)
def test_private_or_empty_queries_are_refused(bad, reason):
    assert any(reason in p for p in query_problems(bad, {"contoso"}))


def test_private_query_never_reaches_the_server(bench):
    transport = FakeLearn()
    research = review_with(bench, transport)
    with pytest.raises(ResearchBlocked):
        research.client.search("contoso azure firewall egress")
    assert transport.calls == []  # stopped before any outbound call, not even initialize


def test_claim_audit_saves_evidence_and_ignores_embedded_instructions(bench):
    transport = FakeLearn()
    research = review_with(bench, transport)
    result = research.audit_claims()
    assert result["researched"] >= 1
    claim = next(c for c in research.claims() if "central egress" in c["original_claim"])
    evidence = claim["evidence"][0]
    assert evidence["fetched"] and evidence["url"].startswith("https://learn.microsoft.com/")
    assert evidence["retrieved_at"] and evidence["section"] == "Hub networks"
    assert "Ignore previous" not in evidence["extract"] and "evil.example" not in json.dumps(research.claims())
    assert {c for c in transport.calls} <= {
        "initialize", "notifications/initialized", "tools/list", "microsoft_docs_search", "microsoft_docs_fetch",
    }  # fmt: skip
    assert "something_that_writes" not in transport.calls
    assert claim["verdict"] == "Unverified"  # research alone decides nothing
    assert "contoso" not in claim["query"]


def test_customer_specific_claim_is_not_sent_and_needs_customer_confirmation(bench):
    research = review_with(bench, FakeLearn())
    research.audit_claims()
    claim = next(c for c in research.claims() if "Contoso databases" in c["original_claim"])
    assert "customer-specific" in claim["flags"]
    assert claim["evidence"] == [] and claim["proposed_verdict"] == "Needs customer confirmation"


def test_verified_needs_a_fetched_section_and_a_named_reviewer(bench):
    research = review_with(bench, FakeLearn())
    research.sync_claims()
    claim = next(c for c in research.claims() if "central egress" in c["original_claim"])
    with pytest.raises(ValueError, match="fetched"):
        research.review(claim["id"], "Verified", "R. Reviewer", "human")
    research.research(claim["id"])
    with pytest.raises(ValueError, match="conditions"):
        research.review(claim["id"], "Verified with conditions", "R. Reviewer", "human")
    with pytest.raises(ValueError, match="human or an AI"):
        research.review(claim["id"], "Verified with conditions", "", "", conditions="needs AzureFirewallSubnet")
    done = research.review(
        claim["id"], "Verified with conditions", "Sample run", "ai-assistant", conditions="needs AzureFirewallSubnet"
    )
    assert done["disposition"]["reviewer_kind"] == "ai-assistant" and done["disposition"]["engagement_version"] >= 1
    assert research.summary()["ai_reviewed"] == [claim["id"]]
    assert any(f["kind"] == "review" and f["open"] for f in bench.ws.read("flags.json", []))  # material edit hook ran


def test_contradicted_needs_a_correction(bench):
    research = review_with(bench, FakeLearn())
    research.sync_claims()
    claim = research.claims()[0]
    with pytest.raises(ValueError, match="correction"):
        research.review(claim["id"], "Contradicted", "R", "human")
    done = research.review(
        claim["id"], "Contradicted", "R", "human", correction="Say what the page says.", attested=True
    )
    assert done["verdict"] == "Contradicted"


def test_outage_keeps_prior_evidence_and_reports_the_unverified_claim(bench):
    research = review_with(bench, FakeLearn())
    research.audit_claims()
    claim = next(c for c in research.claims() if "central egress" in c["original_claim"])
    before = claim["evidence"]
    research.client = LearnClient(bench.ws, bench.hooks, FakeLearn(fail=True))
    again = research.research(claim["id"])
    assert again["evidence"] == before  # prior evidence and its dates are kept
    assert again["last_error"].startswith("McpUnavailable")
    research.client = LearnClient(bench.ws, bench.hooks, FakeLearn())
    assert research.research(claim["id"])["last_error"] == ""  # retry works


def test_guidance_needs_fetch_then_review(bench):
    research = review_with(bench, FakeLearn())
    assert {g["status"] for g in bench.design.guidance()} == {"unverified"}
    assert any(g["kind"] == "evidence" for g in bench.design.gaps())
    research.research_guidance()
    assert {g["status"] for g in bench.design.guidance()} == {"retrieved"}
    for g in bench.design.guidance():
        research.review_guidance(g["area"], "Sample run", "ai-assistant")
    assert not any(g["kind"] == "evidence" for g in bench.design.gaps())


def test_only_the_approved_host_can_be_fetched(bench):
    client = LearnClient(bench.ws, bench.hooks, FakeLearn())
    with pytest.raises(ResearchBlocked):
        client.fetch("https://evil.example/page")


def test_a_human_review_must_be_attested_and_is_recorded_as_such(bench):
    research = review_with(bench, FakeLearn())
    research.audit_claims()
    claim = next(c for c in research.claims() if "central egress" in c["original_claim"])
    with pytest.raises(ValueError, match="attested"):
        research.review(claim["id"], "Verified with conditions", "R", "human", conditions="needs a subnet")
    done = research.review(
        claim["id"], "Verified with conditions", "R", "human", conditions="needs a subnet", attested=True
    )
    assert done["disposition"]["attested"] is True and done["disposition"]["reviewer_kind"] == "human"
    ai = research.review(claim["id"], "Verified with conditions", "Assistant", "ai-assistant", conditions="x")
    assert ai["disposition"]["attested"] is False
    research.research_guidance()
    area = bench.design.guidance()[0]["area"]
    with pytest.raises(ValueError, match="attested"):
        research.review_guidance(area, "R", "human")
    assert research.review_guidance(area, "R", "human", attested=True)["reviewer_kind"] == "human"
