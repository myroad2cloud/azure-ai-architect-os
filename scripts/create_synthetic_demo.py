"""Create canonical version 1 of the synthetic demo engagement (runs once; never overwrites)."""

import hashlib
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from engines.model import (  # noqa: E402
    Assumption,
    CanonicalVersion,
    Clarification,
    Classification,
    Engagement,
    Evidence,
    Requirement,
    Risk,
)
from engines.storage import EngagementStore  # noqa: E402

ENGAGEMENT = "synthetic-demo"
SOURCE = "inputs/rfp-excerpt.md"


def main() -> None:
    store = EngagementStore(REPO_ROOT / "engagements", ENGAGEMENT)
    store.initialise()
    now = datetime.now(UTC).replace(microsecond=0)
    common = {
        "engagement_id": ENGAGEMENT,
        "owner": "unassigned (synthetic)",
        "classification": Classification.INTERNAL,
        "evidence_ids": ("EVD-001",),
        "created_at": now,
        "updated_at": now,
    }
    evidence = Evidence(
        id="EVD-001",
        engagement_id=ENGAGEMENT,
        title="Synthetic RFP excerpt",
        kind="input-file",
        locator=SOURCE,
        sha256=hashlib.sha256(store.resolve(SOURCE).read_bytes()).hexdigest(),
        accessed_at=now,
    )
    texts = [
        ("The supplier must migrate 500 virtual machines to Microsoft Azure.", True),
        ("The supplier must assess and migrate 100 applications.", True),
        ("The supplier must migrate 50 databases.", True),
        ("The supplier must establish an Azure landing zone before any production migration.", True),
        ("The programme should complete within six months of mobilisation.", False),
    ]
    requirements = tuple(
        Requirement(
            id=f"REQ-{n:03d}",
            verbatim=text,
            location=f"{SOURCE}, item R{n}",
            mandatory=mandatory,
            status="clarification-required",
            **common,
        )
        for n, (text, mandatory) in enumerate(texts, start=1)
    )
    snapshot = CanonicalVersion(
        schema_version="0.1.0",
        engagement=Engagement(
            id=ENGAGEMENT,
            title="Synthetic hospitality migration",
            customer_label="Synthetic Hospitality Co (fictional)",
            classification=Classification.INTERNAL,
            data_origin="synthetic",
        ),
        version=1,
        parent_sha256=None,
        created_at=now,
        change_reason="Initial synthetic workspace",
        evidence=(evidence,),
        requirements=requirements,
        clarifications=(
            Clarification(
                id="CLR-001",
                question="Which VMs, applications and databases are in scope, and what inventory is available?",
                requirement_ids=("REQ-001", "REQ-002", "REQ-003"),
                state="open",
                **common,
            ),
            Clarification(
                id="CLR-002",
                question="What is the mobilisation date and which change freezes apply?",
                requirement_ids=("REQ-005",),
                state="open",
                **common,
            ),
        ),
        assumptions=(
            Assumption(
                id="ASM-001",
                statement="Quantities are illustrative and unvalidated by any inventory.",
                provisional=True,
                commercial_impact="No estimate or price may be committed on these quantities.",
                **common,
            ),
        ),
        risks=(
            Risk(
                id="RSK-001",
                description="Six months may be infeasible once dependencies and concurrency limits are known.",
                likelihood="medium",
                impact="high",
                mitigation="Test feasibility with the scheduler before any commitment.",
                state="open",
                **common,
            ),
        ),
    )
    ref = store.commit(snapshot)
    print(f"committed version {ref.version} sha256 {ref.sha256}")


if __name__ == "__main__":
    main()
