"""One engagement workspace: intake, design and estimate behind one object for the CLI, the UI and the tests."""

from datetime import UTC, datetime
from pathlib import Path

from engines.model import Classification
from engines.model.records import CanonicalVersion, Engagement
from engines.workbench import pack as packs
from engines.workbench.design import Design
from engines.workbench.estimate import EstimateService
from engines.workbench.export import Exporter
from engines.workbench.hooks import INVENTORY, Hooks
from engines.workbench.intake import Intake, default_hooks
from engines.workbench.research import ClaimReview
from engines.workbench.workspace import REPO_ROOT, Workspace

STAGES = (
    ("intake", "Intake", True),
    ("research", "Research", True),
    ("design", "Design", True),
    ("estimate", "Estimate", True),
    ("review", "Review", True),
    ("export", "Export", True),
)


def create_engagement(
    engagement_id: str,
    title: str,
    pack_id: str = "azure-landing-zone-migration",
    pack_version: str = "1.0.0",
    repo_root: Path = REPO_ROOT,
) -> "Workbench":
    """A new synthetic engagement with version 1, the pack snapshot and an empty workspace."""
    ws = Workspace(engagement_id, repo_root)
    ws.store.initialise()
    ws.ensure_areas()
    moment = datetime.now(UTC).replace(microsecond=0)
    first = CanonicalVersion(
        schema_version="0.2.0",
        engagement=Engagement(
            id=engagement_id,
            title=title,
            customer_label="Synthetic customer",
            classification=Classification.INTERNAL,
            data_origin="synthetic",
        ),
        version=1,
        parent_sha256=None,
        created_at=moment,
        change_reason="Create engagement",
    )
    ws.store.commit(first)
    packs.create_snapshot(ws, pack_id, pack_version)
    ws.audit("engagement_created", pack=pack_id)
    return Workbench(engagement_id, repo_root)


class Workbench:
    def __init__(self, engagement_id: str, repo_root: Path = REPO_ROOT) -> None:
        self.ws = Workspace(engagement_id, repo_root)
        self.hooks = Hooks()
        default_hooks_for_intake = default_hooks(self.ws)
        self.hooks = default_hooks_for_intake
        self.intake = Intake(self.ws, self.hooks)
        self.design = Design(self.ws, self.hooks)
        self.estimate = EstimateService(self.ws, self.hooks)
        self.research = ClaimReview(self.ws, self.hooks)
        self.export = Exporter(self, self.hooks)

    def hook_inventory(self) -> list[dict]:
        wired = self.hooks.registered()
        return [
            {"event": e, "trigger": t, "status": s, "handlers": wired.get(e, [])} for e, (t, s) in INVENTORY.items()
        ]

    def home(self) -> dict:
        store = self.ws.store
        manifest = store.manifest()
        current = store.load_current()
        candidates = self.intake.candidates()
        pending = [c for c in candidates if c["status"] in ("suggested", "deferred") and c["type"] != "claim"]
        uncommitted = [
            c
            for c in candidates
            if c["status"] in ("accepted", "corrected") and not c.get("canonical_id") and c["type"] != "claim"
        ]
        gaps = self.design.gaps()
        material = [g for g in gaps if g["kind"] in ("question", "decision", "conflict", "driver", "owner")]
        latest = self.estimate.latest()
        if not self.intake.sources():
            nxt = "Add a brief in chat or upload files (Intake)."
        elif pending:
            nxt = f"Review {len(pending)} suggested items (Intake)."
        elif uncommitted:
            nxt = f"Commit {len(uncommitted)} accepted items to a new version (Intake)."
        elif any(g["kind"] == "question" for g in gaps):
            nxt = "Answer the open material questions (Intake)."
        elif any(g["kind"] in ("decision",) for g in gaps):
            nxt = "Make the design decisions (Design)."
        elif latest is None or latest["state"] != "current":
            nxt = "Run the estimate (Estimate)."
        elif any(g["kind"] in ("evidence", "flag") for g in gaps) or self.research.summary()["unreviewed"]:
            nxt = "Audit and review the Microsoft claims (Research), then review changes (Review)."
        elif not self.export.snapshots():
            nxt = "Save a snapshot and create the bid pack (Export)."
        else:
            nxt = "Create or review the bid pack (Export). Issue needs an approval bound to the snapshot."
        outputs = sorted(p.name for p in store.resolve("outputs/internal").glob("*.xlsx") if "calculated" not in p.name)
        return {
            "engagement": current.engagement.model_dump(mode="json"),
            "version": current.version,
            "state": manifest.state.value,
            "sha256": manifest.current.sha256,
            "next_action": nxt,
            "material_gaps": material,
            "all_gaps": len(gaps),
            "estimate": {
                "state": latest["state"] if latest else "none",
                "solver_status": latest.get("solver_status") if latest else None,
            },
            "outputs": outputs,
            "stages": [{"id": i, "name": n, "available": a} for i, n, a in STAGES],
            "counts": {
                "sources": len(self.intake.sources()),
                "candidates": len(candidates),
                "requirements": len(current.requirements),
                "assumptions": len(current.assumptions),
                "clarifications": len(current.clarifications),
            },
        }
