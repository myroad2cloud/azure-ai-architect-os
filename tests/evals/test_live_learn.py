"""Live Microsoft Learn check. Skipped unless WORKBENCH_LIVE=1, because it sends a sanitised public query over the
network (approved for release 0.3). Passing the deterministic evals is not evidence for this integration."""

import os

import pytest

from engines.workbench import journey
from engines.workbench.research import LearnClient

pytestmark = pytest.mark.skipif(os.environ.get("WORKBENCH_LIVE") != "1", reason="live check not requested")


def test_E05_live_learn_search_then_fetch(tmp_path):
    repo = tmp_path / "repo"
    (repo / "engagements").mkdir(parents=True)
    bench = journey.create_engagement("live-check", "Live check", repo_root=repo)
    bench.intake.add_chat("Azure Migrate supports agentless discovery of VMware virtual machines.", "architect")
    bench.research.client = LearnClient(bench.ws, bench.hooks)  # real HTTPS transport
    result = bench.research.audit_claims()
    assert result["unavailable"] == 0, result
    claim = bench.research.claims()[0]
    fetched = [e for e in claim["evidence"] if e["fetched"]]
    assert fetched and all(e["url"].startswith("https://learn.microsoft.com/") for e in fetched)
    assert all(e["retrieved_at"] for e in fetched) and "contoso" not in claim["query"]
    print("live retrieval", fetched[0]["retrieved_at"], fetched[0]["url"])
