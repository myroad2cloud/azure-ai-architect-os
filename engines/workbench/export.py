"""Export stage: a saved snapshot, readiness for issue, and the five-output bid pack for one audience.

Everything in one pack comes from one snapshot, so figures, dates, scope and version ids agree. A draft can carry open
gaps and is marked as a draft. "Ready for issue" is blocked while any material scope, commercial, approval or technical
claim check is unresolved, and an approval is bound to the exact snapshot and audience. A failed file is withheld,
earlier good files and earlier exports are kept, and a retry makes a new export.
"""

import hashlib
import json
import re
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path

import yaml

from engines.deck.checks import check_all as deck_checks
from engines.storage.jsonio import canonical_bytes, parse_strict, write_atomic
from engines.workbench import bidpack_build as build
from engines.workbench import bidpack_data as data
from engines.workbench.guards import INTERNAL_MARKERS
from engines.workbench.hooks import HookBlocked, Hooks
from engines.workbench.workspace import Workspace, now

AUDIENCES = ("internal", "customer")
OUTPUTS = {
    "proposal": ("solution-proposal.docx", "Solution proposal (Word)"),
    "estimate": ("estimate-and-resource-plan.xlsx", "Estimate and resource plan (Excel)"),
    "deck": ("proposal-deck.pptx", "Proposal deck (PowerPoint)"),
    "infographic": ("delivery-infographic.svg", "Infographic (SVG)"),
    "visuals": ("sales-visual-aids.pptx", "Sales visual aids (PowerPoint)"),
}
MAX_CLAIM_AGE_DAYS = 30
SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9.-]{2,80}$")


def default_hooks(hooks: Hooks, ws: Workspace) -> Hooks:
    def before(ctx: dict) -> None:
        if ctx["audience"] not in AUDIENCES:
            raise HookBlocked("audience must be internal or customer")
        unknown = [o for o in ctx["outputs"] if o not in OUTPUTS]
        if unknown or not ctx["outputs"]:
            raise HookBlocked(f"choose from: {', '.join(OUTPUTS)}")
        snap = ctx["snapshot"]
        if data.content_hash(snap) != snap["sha256"]:
            raise HookBlocked("the snapshot no longer matches its recorded hash; create a new snapshot")
        if ctx["audience"] == "customer" and ctx["draft_blockers"]:
            raise HookBlocked("a customer draft is not allowed yet: " + "; ".join(ctx["draft_blockers"]))

    def after(ctx: dict) -> None:
        problems = check_artifact(ctx)
        if problems:
            raise HookBlocked("; ".join(problems))

    hooks.on("before_export", "snapshot-approval-allowlist", before)
    hooks.on("after_export", "format-totals-leakage", after)
    return hooks


# ----- artifact checks -----
def artifact_text(path: Path) -> str:
    """All text in a file, including parts a reader does not see: notes, comments, hidden sheets and properties."""
    if path.suffix == ".svg":
        return path.read_text(encoding="utf-8")
    text = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith((".xml", ".rels", ".vml")):
                text.append(re.sub(r"<[^>]+>", " ", archive.read(name).decode("utf-8", "replace")))
            elif not name.endswith((".png", ".jpg", ".jpeg", ".emf", ".bin")) or name.endswith(".bin"):
                text.append(f"[embedded part {name}]" if name.endswith(".bin") else "")
    return " ".join(text)


def opens(path: Path) -> str | None:
    try:
        if path.suffix == ".docx":
            from docx import Document

            Document(str(path))
        elif path.suffix == ".xlsx":
            import openpyxl

            openpyxl.load_workbook(path).close()
        elif path.suffix == ".pptx":
            from pptx import Presentation

            Presentation(str(path))
        elif path.suffix == ".svg":
            import xml.etree.ElementTree as ET

            ET.parse(path)  # noqa: S314
    except Exception as error:
        return f"the file does not open as {path.suffix}: {type(error).__name__}"
    return None


def check_artifact(ctx: dict) -> list[str]:
    path: Path = ctx["path"]
    meta, snap, view = ctx["meta"], ctx["snapshot"], ctx["view"]
    problems = []
    failed = opens(path)
    if failed:
        return [failed]
    text = artifact_text(path)
    price = data.money(snap["labour"]["target_price"])
    for must, what in (
        (meta["snapshot"], "snapshot id"),
        (meta["date"], "date"),
        (meta["status"].split(":")[0], "status"),
    ):
        if must not in text:
            problems.append(f"{path.name}: the {what} is missing")
    plain = price.replace(",", "")
    # a spreadsheet stores the number, so 3,237,111.40 is written as 3237111.4
    forms = {price, plain, plain.rstrip("0").rstrip(".")}
    if not any(form in text for form in forms):
        problems.append(f"{path.name}: the price {price} does not match the snapshot")
    if f"{view['headline']['weeks']}" not in text:
        problems.append(f"{path.name}: the number of weeks is missing")
    if path.suffix == ".pptx":
        problems += [f"{path.name}: {f}" for f in deck_checks(path)]
    if ctx["audience"] == "customer":
        problems += leaks(text, snap, path.name)
    return problems


def leaks(text: str, snap: dict, name: str) -> list[str]:
    """Restricted values in a customer file. Each hit names what leaked, never the file content."""
    found = []
    low = text.lower()
    r = data.restricted(snap)
    allowed = {data.money(snap["labour"]["target_price"])}
    squashed = re.sub(r"[\s,]", "", text)
    for amount in r["amounts"] - allowed:
        if amount in text or (len(amount) > 6 and amount.replace(",", "") in squashed):
            found.append(f"{name}: an internal figure appears ({amount[:3]}...)")
    for rate in r["rates"]:
        if re.search(rf"(?:USD|\$)\s*{rate}(?:\.00)?\b", text):
            found.append(f"{name}: a day rate appears")
    for word in r["words"] + [m.lower() for m in INTERNAL_MARKERS]:
        if word in low:
            found.append(f"{name}: internal wording '{word}' appears")
    return found


# ----- the exporter -----
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Exporter:
    def __init__(self, bench, hooks: Hooks) -> None:
        self.bench, self.ws = bench, bench.ws
        self.hooks = default_hooks(hooks, self.ws)

    # ----- snapshots -----
    def snapshots(self) -> list[dict]:
        folder = self.ws.path("exports")
        out = []
        for p in sorted(folder.glob("SNAP-*.json")) if folder.exists() else []:
            snap = parse_strict(p.read_bytes())
            out.append(
                {
                    "id": snap["id"],
                    "sha256": snap["sha256"],
                    "created_at": snap["created_at"],
                    "canonical_version": snap["canonical"]["version"],
                    "estimate": snap["estimate"]["stem"],
                    "open_gaps": len(snap["open_gaps"]),
                }
            )
        return out

    def snapshot(self, snapshot_id: str) -> dict:
        if not re.fullmatch(r"SNAP-[0-9]{3}", snapshot_id):
            raise ValueError("unknown snapshot")
        path = self.ws.path(f"exports/{snapshot_id}.json")
        if not path.exists():
            raise ValueError("unknown snapshot")
        return parse_strict(path.read_bytes())

    def create_snapshot(self) -> dict:
        content = data.collect(self.ws, self.bench)
        existing = [s["id"] for s in self.snapshots()]
        for sid in existing:  # identical content is not saved twice
            old = self.snapshot(sid)
            if old["sha256"] == data.content_hash(content):
                return old
        snap = {**content, "id": self.ws.next_id("SNAP", existing)}
        snap["sha256"] = data.content_hash(snap)
        path = self.ws.path(f"exports/{snap['id']}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, canonical_bytes(snap), overwrite=False)  # immutable: never overwritten
        self.ws.audit("snapshot_created", snapshot=snap["id"], version=snap["canonical"]["version"])
        return snap

    # ----- readiness -----
    def approval_for(self, snap: dict, audience: str) -> str | None:
        folder = self.ws.repo_root / "docs" / "approvals"
        for record in sorted(folder.glob("APR-*.yaml")) if folder.is_dir() else []:
            try:
                body = yaml.safe_load(record.read_text(encoding="utf-8"))
            except yaml.YAMLError:
                continue
            if (
                isinstance(body, dict)
                and body.get("type") != "approval-request"
                and body.get("decision") == "approved"
                and str(body.get("approver", "")).strip()
                and body.get("snapshot_sha256") == snap["sha256"]
                and body.get("audience") == audience
                and body.get("engagement") == self.ws.engagement_id
                and not self._older_than_snapshot(body.get("date"), snap)
            ):
                return str(body["id"])
        return None

    @staticmethod
    def _older_than_snapshot(approved_on, snap: dict) -> bool:
        """An approval dated before its snapshot was saved cannot be an approval of it."""
        try:
            day = approved_on if isinstance(approved_on, date) else date.fromisoformat(str(approved_on))
        except ValueError:
            return True
        return day < date.fromisoformat(snap["created_at"][:10])

    def stale(self, snap: dict) -> bool:
        latest = self.bench.estimate.latest()
        manifest = self.ws.store.manifest()
        return (
            not latest
            or latest.get("state") != "current"
            or manifest.current.sha256 != snap["canonical"]["sha256"]
            or latest.get("inputs_sha256") != snap["estimate"]["inputs_sha256"]
        )

    def readiness(self, snapshot_id: str, audience: str) -> dict:
        snap = self.snapshot(snapshot_id)
        draft = []
        if data.content_hash(snap) != snap["sha256"]:
            draft.append("the snapshot was altered after it was saved")
        issue = []
        stale = self.stale(snap)
        if stale:
            issue.append("the engagement changed after this snapshot: create a new snapshot and review it")
        for g in snap["open_gaps"]:
            issue.append(f"open {g['kind']}: {g['text']}")
        today = datetime.now(UTC)
        for c in snap["claims"]:
            if c["verdict"] in ("Unverified", "Needs customer confirmation"):
                issue.append(f"claim {c['id']} is {c['verdict']}")
            if c["reviewer_kind"] == "ai-assistant":
                issue.append(f"claim {c['id']} was reviewed by an AI assistant, not a person")
            elif c["reviewer_kind"] == "human" and not c.get("attested"):
                issue.append(f"claim {c['id']} has a human review that was not attested by the person")
            for e in c["evidence"]:
                age = (today - datetime.fromisoformat(e["retrieved_at"].replace("Z", "+00:00"))).days
                if age > MAX_CLAIM_AGE_DAYS:
                    issue.append(f"claim {c['id']} evidence is {age} days old: recheck before export")
                    break
        ai_guidance = [
            g["area"] for g in snap["guidance"] if g["status"] == "reviewed" and g["reviewer_kind"] != "human"
        ]
        if ai_guidance:
            issue.append(
                f"{len(ai_guidance)} Microsoft guidance references were reviewed by an AI assistant, not a person"
            )
        guidance_open = [g["area"] for g in snap["guidance"] if g["status"] != "reviewed"]
        if guidance_open:
            issue.append(f"{len(guidance_open)} Microsoft guidance references are not fetched and reviewed")
        if "confirmed" not in snap["assumptions_status"]:
            issue.append("the commercial assumptions are not confirmed")
        if snap["unpriced"]:
            issue.append(f"{len(snap['unpriced'])} chosen options have no price")
        approval = self.approval_for(snap, audience)
        if approval is None:
            issue.append(f"no approval record is bound to {snap['id']} for the {audience} audience")
        return {
            "snapshot": snap["id"], "audience": audience, "stale": stale, "approval": approval,
            "draft_blockers": draft, "issue_blockers": issue,
            "status": "READY FOR ISSUE" if not issue and not draft else "DRAFT: not approved for issue",
        }  # fmt: skip

    def acknowledge_review(self, reviewer: str, reviewer_kind: str) -> dict:
        if reviewer_kind not in ("human", "ai-assistant") or not reviewer.strip():
            raise ValueError("name the reviewer and say whether it was a human or an AI assistant")
        self.ws.clear_flags("review")
        self.ws.audit("review_acknowledged", reviewer_kind=reviewer_kind)
        return {"cleared": True, "reviewer_kind": reviewer_kind}

    # ----- exporting -----
    def exports(self) -> list[dict]:
        return self.ws.read("exports.json", [])

    def export(self, snapshot_id: str, audience: str, outputs: list[str]) -> dict:
        snap = self.snapshot(snapshot_id)
        ready = self.readiness(snapshot_id, audience)
        self.hooks.fire(
            "before_export",
            {"workspace": self.ws, "snapshot": snap, "audience": audience, "outputs": outputs,
             "draft_blockers": ready["draft_blockers"]},
        )  # fmt: skip
        export_id = self.ws.next_id("EXP", [e["id"] for e in self.exports()])
        folder = self.ws.store.resolve(f"outputs/bidpack/{audience}/{snapshot_id.lower()}-{export_id.lower()}")
        (folder / "withheld").mkdir(parents=True, exist_ok=True)
        meta = {
            "snapshot": snap["id"], "audience": audience, "status": ready["status"],
            "date": datetime.now(UTC).strftime("%d %b %Y").lstrip("0"),
        }  # fmt: skip
        view = build.views(snap, audience)
        builders = {
            "proposal": build.build_docx, "estimate": build.build_xlsx, "deck": build.build_deck,
            "infographic": build.build_infographic, "visuals": build.build_visuals,
        }  # fmt: skip
        files = []
        for kind in outputs:
            name = OUTPUTS[kind][0]
            work = folder / "withheld" / name
            record = {"kind": kind, "name": name, "ok": False, "error": ""}
            try:
                builders[kind](work, view, meta)
                self.hooks.fire(
                    "after_export",
                    {"workspace": self.ws, "path": work, "kind": kind, "audience": audience, "snapshot": snap,
                     "view": view, "meta": meta},
                )  # fmt: skip
                work.replace(folder / name)
                record.update({"ok": True, "sha256": _sha256(folder / name), "size": (folder / name).stat().st_size})
            except (HookBlocked, Exception) as error:  # a failed file is withheld; the others are kept
                record["error"] = (
                    f"{type(error).__name__}: {str(error)[:300]}"
                    if not isinstance(error, HookBlocked)
                    else str(error)[:300]
                )
                self.ws.audit("export_file_withheld", export=export_id, kind=kind, audience=audience)
            files.append(record)
        good = [f for f in files if f["ok"]]
        manifest = {
            "export": export_id, "snapshot": snap["id"], "snapshot_sha256": snap["sha256"], "audience": audience,
            "status": meta["status"], "engagement_version": snap["canonical"]["version"], "generated_at": now(),
            "partial": len(good) != len(files), "approval": ready["approval"],
            "issue_blockers": ready["issue_blockers"], "files": files,
        }  # fmt: skip
        (folder / "manifest.json").write_bytes(json.dumps(manifest, indent=2).encode("utf-8"))  # after the file checks
        zip_name = f"bidpack-{snap['id'].lower()}-{audience}.zip"
        with zipfile.ZipFile(folder / zip_name, "w", zipfile.ZIP_DEFLATED) as archive:
            for f in good:
                archive.write(folder / f["name"], f["name"])
            archive.write(folder / "manifest.json", "manifest.json")
        entry = {
            "id": export_id, "snapshot": snap["id"], "audience": audience, "status": meta["status"],
            "folder": str(folder.relative_to(self.ws.store.resolve("outputs"))).replace("\\", "/"),
            "files": files, "zip": zip_name, "partial": manifest["partial"], "created_at": manifest["generated_at"],
        }  # fmt: skip
        self.ws.write("exports.json", [*self.exports(), entry])
        self.ws.audit(
            "export_written", export=export_id, audience=audience, ok=len(good), failed=len(files) - len(good)
        )
        return entry

    def download(self, export_id: str, name: str) -> tuple[str, bytes]:
        entry = next((e for e in self.exports() if e["id"] == export_id), None)
        allowed = {f["name"] for f in (entry or {}).get("files", []) if f["ok"]} | {
            "manifest.json",
            (entry or {}).get("zip"),
        }
        if entry is None or name not in allowed or not SAFE_NAME.match(name):
            raise ValueError("no such file in this export")
        path = self.ws.store.resolve(f"outputs/{entry['folder']}/{name}")
        return name, path.read_bytes()
