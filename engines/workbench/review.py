"""Human review path: a reviewer checklist and an unsigned approval request for one snapshot and audience.

The app never approves anything. The checklist shows a person what they would be signing for. The request file is
`decision: pending`, bound to the exact snapshot hash and audience; the person records the approval themselves, by hand,
as docs/approvals/APR-NNN.yaml. A customer-audience checklist is built from the customer view only and is scanned for
internal figures and wording before it is written.
"""

import re

import yaml

from engines.workbench import bidpack_data as data
from engines.workbench.bidpack_build import views
from engines.workbench.export import leaks
from engines.workbench.workspace import now

REVIEW_DIR = "outputs/reviews"
SAFE_FILE = re.compile(r"^(?:review|REQUEST)-[A-Za-z0-9][A-Za-z0-9.-]{2,120}\.(?:md|yaml)$")


def _names(exporter, snapshot_id: str, audience: str) -> tuple[str, str]:
    stem = f"{exporter.ws.engagement_id}-{snapshot_id.lower()}-{audience}"
    return f"review-{stem}.md", f"REQUEST-{stem}.yaml"


def _folder(exporter):
    folder = exporter.ws.store.resolve(REVIEW_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def checklist_text(exporter, snap: dict, audience: str, ready: dict) -> str:
    view = views(snap, audience)
    h = view["headline"]
    lines = [
        f"# Reviewer checklist: {view['engagement']['title']}",
        "",
        f"- Snapshot {snap['id']} (engagement version {snap['canonical']['version']})",
        f"- Snapshot hash `{snap['sha256']}`",
        f"- Audience: {audience}",
        f"- Prepared {now()} by the workbench. This is not an approval.",
        f"- Status now: {ready['status']}",
        "",
        "## What you would be approving",
        f"- Delivery in {h['weeks']} weeks from {data.long_date(view['calendar']['mobilisation'])}, "
        f"peak team of {h['peak_team']}, fixed labour price {h['currency']} {h['price']}.",
        f"- Scope in: {', '.join(a['name'] for a in view['scope_areas'] if a['included']) or 'none recorded'}.",
        f"- Excluded: {', '.join(a['name'] for a in view['scope_areas'] if not a['included']) or 'nothing recorded'}.",
    ]
    if "internal" in view:
        labour = view["internal"]["labour"]
        lines += [
            f"- Internal: delivery cost {data.money(labour['delivery_cost'])}, contingency {data.money(labour['contingency'])}, "
            f"target margin {data.money(labour['target_margin'])} ({labour['price_basis']}). Rates source: {labour['rate_source']}.",
        ]
    lines += [
        "",
        "## Microsoft claims",
        "",
        "| Claim | Verdict | Reviewed by | Conditions or correction | Evidence |",
        "|---|---|---|---|---|",
    ]
    source = snap["claims"] if audience == "internal" else None
    for c in source if source is not None else view["claims"]:
        if audience == "internal":
            who = (
                "a person"
                if c["reviewer_kind"] == "human"
                else ("an AI assistant" if c["reviewer_kind"] else "nobody yet")
            )
            ev = "; ".join(
                f"{e['title']} ({e['url']}, {e['section']}, retrieved {e['retrieved_at'][:10]})" for e in c["evidence"]
            )
            text, note = c["original"], c["conditions"] or c["correction"] or "-"
            lines.append(f"| {c['id']} {text} | {c['verdict']} | {who} | {note} | {ev or 'none'} |")
        else:
            ev = "; ".join(
                f"{e['title']} ({e['url']}, {e['section']}, retrieved {e['retrieved_at'][:10]})" for e in c["evidence"]
            )
            lines.append(
                f"| {c['id']} {c['statement']} | {c['verdict']} | see internal checklist | {c['conditions'] or '-'} | {ev or 'none'} |"
            )
    if audience == "customer" and view["to_confirm"]:
        lines += ["", "Held back from the customer until confirmed:"] + [f"- {t}" for t in view["to_confirm"]]
    lines += ["", "## Choices without a price"]
    lines += [f"- {u['point']}: {u['option']}" for u in view["unpriced"]] or ["- none"]
    lines += ["", "## Decisions"]
    lines += [f"- {d['point']}: {d['option']}" for d in view["decisions"]] or ["- none recorded"]
    lines += ["", "## Blockers to ready for issue"]
    lines += [f"- [ ] {b}" for b in ready["issue_blockers"]] or ["- none"]
    lines += [
        "",
        "## How to approve (a person does this by hand, outside the app)",
        f"Create docs/approvals/APR-NNN.yaml with `decision: approved`, `engagement: {snap['engagement']['id']}`, "
        f"`snapshot_sha256: {snap['sha256']}`, `audience: {audience}`, your `approver` name and the `date`. "
        "A change after this snapshot makes a new snapshot; this approval will not carry over to it.",
    ]
    return "\n".join(lines) + "\n"


def make_checklist(exporter, snapshot_id: str, audience: str) -> dict:
    if audience not in ("internal", "customer"):
        raise ValueError("audience must be internal or customer")
    snap = exporter.snapshot(snapshot_id)
    ready = exporter.readiness(snapshot_id, audience)
    text = checklist_text(exporter, snap, audience, ready)
    if audience == "customer":
        found = leaks(text, snap, "checklist")
        if found:
            raise ValueError(
                "the customer checklist would hold internal content and was not written: " + "; ".join(found)
            )
    name, _ = _names(exporter, snapshot_id, audience)
    (_folder(exporter) / name).write_text(text, encoding="utf-8")
    exporter.ws.audit("review_checklist_written", snapshot=snapshot_id, audience=audience)
    return {"name": name, "status": ready["status"], "blockers": len(ready["issue_blockers"])}


def make_request(exporter, snapshot_id: str, audience: str) -> dict:
    """An unsigned request. It has no way to say approved: the decision is fixed to pending."""
    if audience not in ("internal", "customer"):
        raise ValueError("audience must be internal or customer")
    snap = exporter.snapshot(snapshot_id)
    ready = exporter.readiness(snapshot_id, audience)
    _, name = _names(exporter, snapshot_id, audience)
    record = {
        "id": name.removesuffix(".yaml"),
        "type": "approval-request",
        "decision": "pending",
        "engagement": snap["engagement"]["id"],
        "snapshot": snap["id"],
        "snapshot_sha256": snap["sha256"],
        "audience": audience,
        "approver": "",
        "date": "",
        "created_at": now(),
        "blockers": ready["issue_blockers"],
        "note": "A person decides and records APR-NNN.yaml by hand. This file is not an approval.",
    }
    (_folder(exporter) / name).write_text(yaml.safe_dump(record, sort_keys=False, width=140), encoding="utf-8")
    exporter.ws.audit("approval_request_written", snapshot=snapshot_id, audience=audience)
    return {"name": name, "decision": "pending", "blockers": len(ready["issue_blockers"])}


def read_file(exporter, name: str) -> tuple[str, bytes]:
    if not SAFE_FILE.match(name):
        raise ValueError("no such review file")
    path = exporter.ws.store.resolve(f"{REVIEW_DIR}/{name}")
    if not path.is_file():
        raise ValueError("no such review file")
    return name, path.read_bytes()
