"""A scripted run of the whole workflow on synthetic data: intake, review, design, estimate, claim review, export.

It uses the same service calls as the web UI, so it checks the workflow end to end without a browser. Reviewer entries
are recorded as made by an AI assistant, never as a human: AI review is not approval, and a pack built this way stays a
draft until a person reviews the claims and an approval is bound to the snapshot.
"""

import tempfile
from pathlib import Path

from engines.workbench import fixtures
from engines.workbench.research import LearnClient
from engines.workbench.service import Workbench, create_engagement
from engines.workbench.workspace import REPO_ROOT

REVIEWER = "Claude Code scripted run"
SAMPLE_VERDICTS = {
    # keyed by a phrase in the original claim: (verdict, correction, conditions)
    "ExpressRoute is required": (
        "Contradicted",
        "ExpressRoute is one connectivity option for a migration. A site-to-site VPN or the internet can also carry "
        "Azure Migrate traffic, so the choice depends on bandwidth, latency and security needs.",
        "",
    ),
    "central egress filtering": (
        "Verified with conditions",
        "",
        "Azure Firewall is added to the hub network where FQDN filtering or central egress logging is needed; "
        "it is optional for small estates and needs a dedicated AzureFirewallSubnet.",
    ),
    "Availability zones are available in every": (
        "Contradicted",
        "Many Azure regions offer availability zones, but not every region does. Check the chosen region and each "
        "service before relying on zone redundancy.",
        "",
    ),
    "agentless discovery of VMware": (
        "Verified with conditions",
        "",
        "Agentless discovery needs the Azure Migrate appliance and vCenter Server access, within the VMware support "
        "matrix.",
    ),
}


def run(
    engagement_id: str,
    repo_root: Path = REPO_ROOT,
    drivers: dict[str, int] | None = None,
    time_limit: float = 15,
    scenarios: bool = False,
    transport=None,
    bundle: Path | None = None,
    export: bool = True,
    uploads: tuple[str, ...] = ("rfp", "inventory", "proposal", "annex", "scanned", "injected"),
) -> Workbench:
    """Create the engagement and take it from chat and files to an exported draft bid pack."""
    bench = create_engagement(engagement_id, "Contoso Retail Azure migration (synthetic)", repo_root=repo_root)
    files = fixtures.build(bundle or Path(tempfile.mkdtemp()))
    bench.intake.add_chat(files["chat"].read_text(encoding="utf-8"))
    for role in uploads:
        origin = "architect" if role == "proposal" else "customer"  # the existing proposal is our own document
        bench.intake.add_upload(files[role].name, files[role].read_bytes(), origin)
    for c in bench.intake.candidates():
        if c["status"] == "suggested" and c["type"] != "claim":
            bench.intake.review(c["id"], "accept")
    for c in bench.intake.view()["conflicts"]:
        bench.design.resolve_conflict(
            c["subject"], "Use the RFP and the inventory over the early chat estimate; confirmed against the sources."
        )
    for q in bench.intake.view()["questions"]:
        if q["state"] == "open":
            bench.intake.answer(
                q["prompt_id"], "Synthetic answer for the sample run: to be confirmed with the customer."
            )
    bench.intake.commit_accepted()
    for name, value in (drivers or {"vm_count": 500, "application_count": 100, "database_count": 50}).items():
        bench.design.set_driver(name, value, candidate_ids=None)
    for point, option in (
        ("DEC-P1", "hub-spoke"),
        ("DEC-P2", "hybrid-entra"),
        ("DEC-P3", "caf-hierarchy"),
        ("DEC-P4", "rehost"),
    ):
        decision = bench.design.decide(point, option, "Recommended default for the synthetic sample, from the pack")
        bench.design.accept_decision(decision["id"])
    for role in ("Customer sponsor", "Customer technical owner"):
        bench.design.set_owner(role, "Synthetic named contact")
    job = bench.estimate.run(time_limit=time_limit, scenarios=scenarios)
    if job["state"] != "done":
        raise RuntimeError(f"the estimate did not finish: {job.get('error')}")
    if transport is not None:
        bench.research.client = LearnClient(bench.ws, bench.hooks, transport)
    bench.research.audit_claims()
    bench.research.research_guidance()
    for claim in bench.research.claims():
        phrase = next((p for p in SAMPLE_VERDICTS if p in claim["original_claim"]), None)
        if phrase and claim["evidence"]:
            verdict, correction, conditions = SAMPLE_VERDICTS[phrase]
            bench.research.review(claim["id"], verdict, REVIEWER, "ai-assistant", correction, conditions)
    for g in bench.design.guidance():
        if g["status"] == "retrieved":
            bench.research.review_guidance(g["area"], REVIEWER, "ai-assistant")
    bench.export.acknowledge_review(REVIEWER, "ai-assistant")
    if export:
        snap = bench.export.create_snapshot()
        for audience in ("internal", "customer"):
            bench.export.export(snap["id"], audience, ["proposal", "estimate", "deck", "infographic", "visuals"])
    return bench
