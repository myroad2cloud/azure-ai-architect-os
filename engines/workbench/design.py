"""Design stage: drivers, decisions, scope, gaps and traceability over the engagement's pack snapshot.

The architect owns every choice here. The pack only proposes options; a decision is a record with a rationale and the
requirements it answers. Quantities reach the estimate only through drivers, and a driver edit is a material edit.
"""

from collections import defaultdict, deque

from engines.workbench import pack as packs
from engines.workbench.hooks import Hooks
from engines.workbench.workspace import Workspace, now


class Design:
    def __init__(self, ws: Workspace, hooks: Hooks) -> None:
        self.ws, self.hooks = ws, hooks

    # ----- drivers -----
    def drivers(self) -> dict:
        return self.ws.read("drivers.json", {})

    def driver_suggestions(self) -> list[dict]:
        """Accepted quantity candidates that name a driver, offered to the architect. Nothing is applied."""
        current = self.drivers()
        out = []
        for c in self.ws.read("candidates.json", []):
            if c["type"] == "quantity" and c.get("driver") in current and c["status"] in ("accepted", "corrected"):
                out.append(
                    {
                        "candidate_id": c["id"],
                        "driver": c["driver"],
                        "value": c["value"],
                        "locator": c["locator"],
                        "source_id": c["source_id"],
                        "applied": current[c["driver"]]["value"] == c["value"],
                    }
                )
        return out

    def set_driver(
        self, name: str, value: int, candidate_ids: list[str] | None = None, requirement_ids: list[str] | None = None
    ) -> dict:
        drivers = self.drivers()
        if name not in drivers:
            raise KeyError(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError("a driver quantity is a whole number of at least 1")
        before = drivers[name]["value"]
        drivers[name].update(
            {
                "value": value,
                "source": "architect decision" if not candidate_ids else "accepted intake item",
                "candidate_ids": candidate_ids or [],
                "requirement_ids": requirement_ids or [],
                "changed_at": now(),
            }
        )
        self.ws.write("drivers.json", drivers)
        packs.write_drivers(self.ws)
        self.ws.audit("driver_set", driver=name, before=before, after=value)
        if before != value:
            self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "driver", "ref": name})
        return drivers[name]

    # ----- decisions -----
    def decisions(self) -> list[dict]:
        return self.ws.read("decisions.json", [])

    def decide(self, point: str, option: str, rationale: str, requirement_ids: list[str] | None = None) -> dict:
        spec = next((p for p in packs.snapshot_pack(self.ws)["decision_points"] if p["id"] == point), None)
        if spec is None or option not in {o["id"] for o in spec["options"]}:
            raise ValueError("unknown decision point or option")
        if not rationale.strip():
            raise ValueError("a decision needs a rationale")
        decisions = self.decisions()
        for d in decisions:
            if d["point"] == point and d["state"] != "superseded":
                d["state"] = "superseded"
        record = {
            "id": self.ws.next_id("DEC", [d["id"] for d in decisions]),
            "point": point,
            "option": option,
            "rationale": rationale.strip(),
            "requirement_ids": requirement_ids or [],
            "state": "proposed",
            "at": now(),
        }
        decisions.append(record)
        self.ws.write("decisions.json", decisions)
        self.ws.audit("decision_proposed", decision=record["id"], point=point, option=option)
        self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "decision", "ref": record["id"]})
        return record

    def accept_decision(self, decision_id: str) -> dict:
        decisions = self.decisions()
        item = next((d for d in decisions if d["id"] == decision_id and d["state"] == "proposed"), None)
        if item is None:
            raise KeyError(decision_id)
        item["state"] = "accepted"
        item["accepted_at"] = now()
        self.ws.write("decisions.json", decisions)
        self.ws.audit("decision_accepted", decision=decision_id)
        return item

    # ----- scope and owners -----
    def set_scope(self, area_id: str, included: bool, reason: str) -> dict:
        pack = packs.snapshot_pack(self.ws)
        if area_id not in {a["id"] for a in pack["scope_areas"]}:
            raise KeyError(area_id)
        if not included and not reason.strip():
            raise ValueError("excluding a scope area needs a reason")
        scope = self.ws.read("scope.json", {})
        scope[area_id] = {"included": included, "reason": reason.strip(), "at": now()}
        self.ws.write("scope.json", scope)
        self.ws.audit("scope_set", area=area_id, included=included)
        self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "scope", "ref": area_id})
        return scope[area_id]

    def set_owner(self, role: str, name: str) -> None:
        roles = packs.snapshot_pack(self.ws)["raci"]["roles"]
        if role not in roles:
            raise KeyError(role)
        owners = self.ws.read("owners.json", {})
        owners[role] = name.strip()
        self.ws.write("owners.json", owners)

    # ----- the design view -----
    def view(self) -> dict:
        pack = packs.snapshot_pack(self.ws)
        scope, owners = self.ws.read("scope.json", {}), self.ws.read("owners.json", {})
        current = {d["point"]: d for d in self.decisions() if d["state"] != "superseded"}
        return {
            "pack": {
                "id": pack["id"],
                "version": pack["version"],
                "title": pack["title"],
                "status": pack["status"],
                **(packs.snapshot_meta(self.ws) or {}),
            },
            "scope_areas": [
                {
                    **a,
                    "included": scope.get(a["id"], {}).get("included", a["included"]),
                    "reason": scope.get(a["id"], {}).get("reason", ""),
                }
                for a in pack["scope_areas"]
            ],
            "drivers": self.drivers(),
            "driver_suggestions": self.driver_suggestions(),
            "decision_points": [{**p, "current": current.get(p["id"])} for p in pack["decision_points"]],
            "gates": pack["gates"],
            "raci": {**pack["raci"], "owners": owners},
            "nfrs": pack["nfrs"],
            "guidance": self.guidance(),
            "gaps": self.gaps(),
            "unpriced": self.unpriced(),
        }

    def guidance(self) -> list[dict]:
        """Pack guidance mapping with the evidence stored for it: unverified, then retrieved, then reviewed."""
        evidence = self.ws.read("guidance_evidence.json", {})
        out = []
        for g in packs.snapshot_pack(self.ws)["guidance"]:
            e = evidence.get(g["area"])
            status = "unverified"
            if e and e.get("fetched"):
                status = "reviewed" if e.get("reviewer") else "retrieved"
            out.append({**g, "status": status, "retrieved": e.get("retrieved_at") if e else None, "evidence": e})
        return out

    def unpriced(self) -> list[dict]:
        """Selected options the effort model does not price. They stay visible until someone prices them."""
        pack = packs.snapshot_pack(self.ws)
        out = []
        for d in self.decisions():
            if d["state"] == "superseded":
                continue
            point = next(p for p in pack["decision_points"] if p["id"] == d["point"])
            option = next(o for o in point["options"] if o["id"] == d["option"])
            if option["unpriced"]:
                out.append(
                    {
                        "decision": d["id"],
                        "point": point["title"],
                        "option": option["label"],
                        "note": "no effort or consumption is priced for this choice",
                    }
                )
        return out

    def gaps(self) -> list[dict]:
        """Material gaps. Drafts may carry them; issue is blocked while any remain (enforced at export, slice 4)."""
        pack, gaps = packs.snapshot_pack(self.ws), []
        for q in self.ws.read("questions.json", []):
            if q["state"] == "open":
                gaps.append({"kind": "question", "ref": q["prompt_id"], "text": q["question"], "affects": q["affects"]})
        decided = {d["point"] for d in self.decisions() if d["state"] != "superseded"}
        for p in pack["decision_points"]:
            if p["id"] not in decided:
                gaps.append(
                    {
                        "kind": "decision",
                        "ref": p["id"],
                        "text": f"No decision on: {p['title']}",
                        "affects": ["architecture"],
                    }
                )
        for d in self.decisions():
            if d["state"] == "proposed":
                gaps.append(
                    {
                        "kind": "decision",
                        "ref": d["id"],
                        "text": f"Decision {d['id']} is proposed, not accepted",
                        "affects": ["architecture"],
                    }
                )
        for name, drv in self.drivers().items():
            if drv["source"] == "pack default":
                gaps.append(
                    {
                        "kind": "driver",
                        "ref": name,
                        "text": f"{name} is the pack default, not a customer figure",
                        "affects": ["scope", "staffing", "price"],
                    }
                )
        owners = self.ws.read("owners.json", {})
        missing = [r for r in pack["raci"]["roles"] if r.startswith("Customer") and not owners.get(r)]
        if missing and pack["raci"].get("named_owners_required_before_issue"):
            gaps.append(
                {
                    "kind": "owner",
                    "ref": "RACI",
                    "text": f"No named person for: {', '.join(missing)}",
                    "affects": ["commitments"],
                }
            )
        conflicts_open = self.ws.read("conflicts_resolved.json", [])
        from engines.workbench.suggest import conflicts

        plural = {"quantity": "quantities", "date": "dates"}
        for c in conflicts(self.ws.read("candidates.json", [])):
            if c["subject"] not in conflicts_open:
                gaps.append(
                    {
                        "kind": "conflict",
                        "ref": c["subject"],
                        "text": f"Conflicting {plural[c['kind']]}: {c['subject']}",
                        "affects": ["scope", "price"],
                    }
                )
        for f in self.ws.read("flags.json", []):
            if f["open"]:
                gaps.append({"kind": "flag", "ref": f["ref"], "text": f["reason"], "affects": ["review"]})
        unverified = [g["area"] for g in self.guidance() if g["status"] != "reviewed"]
        if unverified:
            gaps.append(
                {
                    "kind": "evidence",
                    "ref": "guidance",
                    "text": f"{len(unverified)} Microsoft guidance references are not yet fetched and reviewed",
                    "affects": ["technical claims"],
                }
            )
        return gaps

    def resolve_conflict(self, subject: str, resolution: str) -> None:
        """Record the architect's explicit resolution of a conflict, with the reason. Candidates stay as evidence."""
        if not resolution.strip():
            raise ValueError("a resolution needs the reason and the value chosen")
        done = self.ws.read("conflicts_resolved.json", [])
        notes = self.ws.read("conflict_notes.json", {})
        notes[subject] = {"resolution": resolution.strip(), "at": now()}
        if subject not in done:
            done.append(subject)
        self.ws.write("conflicts_resolved.json", done)
        self.ws.write("conflict_notes.json", notes)
        self.ws.audit("conflict_resolved", subject=subject)

    # ----- traceability -----
    def edges(self) -> list[tuple[str, str, str]]:
        pack = packs.snapshot_pack(self.ws)
        edges: list[tuple[str, str, str]] = []
        candidates = self.ws.read("candidates.json", [])
        canonical = {c["id"]: c["canonical_id"] for c in candidates if c.get("canonical_id")}
        for c in candidates:
            edges.append((c["source_id"], c["id"], "extracted as"))
            if c.get("canonical_id"):
                edges.append((c["id"], c["canonical_id"], "accepted as"))
        for name, drv in self.drivers().items():
            for cid in drv.get("candidate_ids", []):
                # The driver is set from the accepted canonical record when there is one, else from the candidate.
                edges.append((canonical.get(cid, cid), f"DRV:{name}", "sets driver"))
            for rid in drv.get("requirement_ids", []):
                edges.append((rid, f"DRV:{name}", "sets driver"))
            for wp in pack["drivers"][name]["work_packages"]:
                edges.append((f"DRV:{name}", wp, "sizes"))
        for d in self.decisions():
            if d["state"] == "superseded":
                continue
            for rid in d["requirement_ids"]:
                edges.append((rid, d["id"], "answered by"))
            point = next(p for p in pack["decision_points"] if p["id"] == d["point"])
            option = next(o for o in point["options"] if o["id"] == d["option"])
            for wp in option["work_packages"]:
                edges.append((d["id"], wp, "shapes"))
        scope = self.ws.read("scope.json", {})
        for a in pack["scope_areas"]:
            if scope.get(a["id"], {}).get("included", a["included"]):
                for wp in a["work_packages"]:
                    edges.append((a["id"], wp, "contains"))
        estimate = self.ws.read("estimate_index.json", None)
        if estimate:
            for pos in estimate["positions"]:
                for wp in pos["work_packages"]:
                    edges.append((wp, f"POS:{pos['position_id']}", "staffed by"))
                edges.append((f"POS:{pos['position_id']}", f"COST:{pos['position_id']}", "costed as"))
        return edges

    def _walk(self, start: str, forward: bool) -> list[str]:
        graph = defaultdict(list)
        for a, b, _ in self.edges():
            graph[a if forward else b].append(b if forward else a)
        seen, queue, order = {start}, deque([start]), []
        while queue:
            node = queue.popleft()
            for nxt in graph[node]:
                if nxt not in seen:
                    seen.add(nxt)
                    order.append(nxt)
                    queue.append(nxt)
        return order

    def lineage(self, node: str) -> list[str]:
        """Everything this record came from: source, extraction, requirement, decision, work package."""
        return self._walk(node, forward=False)

    def impact(self, node: str) -> list[str]:
        """Everything a change to this record reaches: drivers, decisions, work packages, positions, cost lines."""
        return self._walk(node, forward=True)

    def quote_line(self, position_id: str) -> dict:
        """Open one cost line: its inputs, rate source, work packages and the requirements behind them."""
        index = self.ws.read("estimate_index.json", None)
        if not index:
            raise ValueError("no estimate yet")
        pos = next((p for p in index["positions"] if p["position_id"] == position_id), None)
        if pos is None:
            raise KeyError(position_id)
        lineage = self.lineage(f"COST:{position_id}")
        note = (
            ""
            if pos["work_packages"]
            else ("Retained oversight position: committed for the whole programme, not tied to a single work package.")
        )
        return {
            **pos,
            "note": note,
            "rate_source": index["rate_source"],
            "estimate_version": index["canonical_version"],
            "inputs_sha256": index["inputs_sha256"],
            "lineage": lineage,
            "requirements": [n for n in lineage if n.startswith(("REQ-", "ASM-"))],
            "sources": [n for n in lineage if n.startswith("SRC-")],
        }
