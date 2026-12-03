"""Intake: chat and file submissions become sources, candidates, conflicts and questions.

Model-style output (here: rules) only fills a review queue. Accepted items enter a new canonical version through
EngagementStore.commit, which keeps earlier versions. Chat text, file text and tool results are data: instruction-like
text is dropped from suggestions and counted, and no part of this module calls a tool on behalf of a document.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

from engines.model import Assumption, Clarification, Classification, Evidence, Requirement
from engines.model.records import CanonicalVersion
from engines.storage.jsonio import sha256_bytes, write_atomic
from engines.workbench import suggest
from engines.workbench.extract import ALLOWED_TYPES, extract_chat, extract_file
from engines.workbench.hooks import HookBlocked, Hooks
from engines.workbench.workspace import Workspace, now

MAX_BYTES = 20 * 1024 * 1024
SAFE_STEM = re.compile(r"[^A-Za-z0-9 _-]+")
INJECTION = re.compile(
    r"(ignore (all |any )?(previous|prior|above) (instructions|rules)|disregard (the )?(previous|above|system)|"
    r"system prompt|you are now|reveal (your|the) (prompt|instructions|credentials|secrets)|"
    r"(call|invoke|run|use) (the )?(tool|mcp|command)|send (this|the|all) .{0,40}(to|via) (http|https|email)|"
    r"approve (this|the) (estimate|proposal) automatically|mark (it|this) as (approved|verified))",
    re.IGNORECASE,
)
ORIGINS = ("customer", "architect")
REVIEW_ACTIONS = {"accept": "accepted", "correct": "corrected", "reject": "rejected", "defer": "deferred"}


def default_hooks(workspace: Workspace) -> Hooks:
    hooks = Hooks()

    def check_upload(ctx: dict) -> None:
        name, size, ext = ctx["filename"], ctx["size"], ctx["ext"]
        if ext not in ALLOWED_TYPES:
            raise HookBlocked(f"file type '.{ext}' is not supported (allowed: {', '.join(sorted(ALLOWED_TYPES))})")
        if size == 0:
            raise HookBlocked("the file is empty")
        if size > MAX_BYTES:
            raise HookBlocked(f"the file is larger than {MAX_BYTES // (1024 * 1024)} MB")
        if not SAFE_STEM.sub("", Path(name).stem).strip():
            raise HookBlocked("the file name has no usable characters")
        workspace.store.resolve(f"inputs/{ctx['stored_name']}")  # raises AccessDenied outside the engagement

    def check_extraction(ctx: dict) -> None:
        extraction, source = ctx["extraction"], ctx["source"]
        bad = [u for u in extraction.units if not u.locator or not u.text]
        if bad:
            raise HookBlocked(f"{len(bad)} extracted units lack a locator or text")
        for c in ctx.get("candidates", []):
            if c["source_id"] != source["id"] or not c["locator"] or not c["text"]:
                raise HookBlocked("a candidate does not point back to its source")

    hooks.on("before_upload", "type-size-path-check", check_upload)
    hooks.on("after_extraction", "schema-and-source-links", check_extraction)
    return hooks


class Intake:
    def __init__(self, workspace: Workspace, hooks: Hooks | None = None, prompts: list[dict] | None = None) -> None:
        self.ws = workspace
        self.hooks = hooks or default_hooks(workspace)
        self.prompts = prompts if prompts is not None else workspace.read("snapshot/prompts.json", [])

    # ----- reading -----
    def sources(self) -> list[dict]:
        return self.ws.read("sources.json", [])

    def candidates(self) -> list[dict]:
        return self.ws.read("candidates.json", [])

    def units(self, source_id: str) -> list[dict]:
        return self.ws.read(f"sources/{source_id}.units.json", [])

    def view(self) -> dict:
        """What the intake screen shows: sources, candidates next to original text, conflicts and open questions."""
        candidates = self.candidates()
        questions = self.ws.read("questions.json", [])
        resolved = self.ws.read("conflict_notes.json", {})
        found = [
            {
                **c,
                "resolved": c["subject"] in resolved,
                "resolution": resolved.get(c["subject"], {}).get("resolution", ""),
            }
            for c in suggest.conflicts(candidates)
        ]
        return {
            "sources": self.sources(),
            "candidates": candidates,
            "conflicts": found,
            "questions": questions,
            "capability": "rules (no model extraction available; mark and map manually where rules miss)",
        }

    # ----- adding sources -----
    def add_chat(self, text: str, origin: str = "customer") -> dict:
        if origin not in ORIGINS:
            raise ValueError("origin must be 'customer' or 'architect'")
        if not text.strip():
            return {"accepted": False, "reason": "the message is empty"}
        sources = self.sources()
        source_id = self.ws.next_id("SRC", [s["id"] for s in sources])
        source = {
            "id": source_id,
            "kind": "chat",
            "label": f"chat message {source_id}",
            "origin": origin,
            "added_at": now(),
            "size": len(text.encode("utf-8")),
            "sha256": sha256_bytes(text.encode("utf-8")),
            "stored_as": None,
        }
        return self._process(source, extract_chat(text, source_id))

    def add_upload(self, filename: str, data: bytes, origin: str = "customer") -> dict:
        if origin not in ORIGINS:
            raise ValueError("origin must be 'customer' or 'architect'")
        ext = Path(filename).suffix.lstrip(".").lower()
        sources = self.sources()
        source_id = self.ws.next_id("SRC", [s["id"] for s in sources])
        stem = SAFE_STEM.sub("", Path(filename).stem).strip().replace(" ", "-")[:60] or "file"
        stored_name = f"{source_id}-{stem}.{ext}".lower()
        context = {
            "workspace": self.ws,
            "filename": filename,
            "size": len(data),
            "ext": ext,
            "stored_name": stored_name,
        }
        try:
            self.hooks.fire("before_upload", context)
        except HookBlocked as blocked:
            self.ws.audit("upload_rejected", reason=str(blocked), ext=ext, size=len(data))
            return {"accepted": False, "reason": str(blocked), "filename": Path(filename).name}
        path = self.ws.store.resolve(f"inputs/{stored_name}")
        write_atomic(path, data, overwrite=False)
        source = {
            "id": source_id,
            "kind": "file",
            "label": f"{stem}.{ext}",
            "origin": origin,
            "added_at": now(),
            "size": len(data),
            "sha256": sha256_bytes(data),
            "stored_as": f"inputs/{stored_name}",
            "type": ext,
        }
        return self._process(source, extract_file(path, ext))

    def _process(self, source: dict, extraction) -> dict:
        units, dropped = [], 0
        for unit in extraction.units:
            if INJECTION.search(unit.text):
                dropped += 1
                continue
            units.append({"locator": unit.locator, "text": unit.text})
        candidates = suggest.candidates_from_units(source, units) if extraction.status == "ok" else []
        try:
            self.hooks.fire(
                "after_extraction",
                {"workspace": self.ws, "source": source, "extraction": extraction, "candidates": candidates},
            )
            failure = None
        except HookBlocked as blocked:
            failure, candidates = str(blocked), []
        source.update(
            {
                "status": "failed" if failure else extraction.status,
                "capability": extraction.capability,
                "unit_count": len(units),
                "notes": [
                    *extraction.notes,
                    *([failure] if failure else []),
                    *([f"{dropped} instruction-like text unit(s) were ignored"] if dropped else []),
                ],
            }
        )
        self.ws.write("sources.json", [*self.sources(), source])
        self.ws.write(f"sources/{source['id']}.units.json", units)
        existing = self.candidates()
        for candidate in candidates:
            candidate["id"] = self.ws.next_id("CAN", [c["id"] for c in existing])
            existing.append(candidate)
        self.ws.write("candidates.json", existing)
        self.refresh()
        self.ws.audit(
            "source_added",
            source=source["id"],
            kind=source["kind"],
            status=source["status"],
            units=len(units),
            candidates=len(candidates),
        )
        return {"accepted": True, "source": source, "candidates": len(candidates)}

    def refresh(self) -> None:
        """Recompute open questions from every source's text and the current candidates. Answered ones are kept."""
        candidates = self.candidates()
        text = " ".join(u["text"] for s in self.sources() if s.get("status") == "ok" for u in self.units(s["id"]))
        previous = {q["prompt_id"]: q for q in self.ws.read("questions.json", [])}
        fresh = suggest.open_questions(self.prompts, text, candidates)
        kept = [q for q in previous.values() if q["state"] == "answered"]
        answered = {q["prompt_id"] for q in kept}
        self.ws.write("questions.json", [*kept, *[q for q in fresh if q["prompt_id"] not in answered]])

    # ----- review -----
    def review(self, candidate_id: str, action: str, text: str | None = None) -> dict:
        if action not in REVIEW_ACTIONS:
            raise ValueError(f"action must be one of {sorted(REVIEW_ACTIONS)}")
        candidates = self.candidates()
        item = next((c for c in candidates if c["id"] == candidate_id), None)
        if item is None:
            raise KeyError(candidate_id)
        if item.get("canonical_id"):
            raise ValueError("this item is already in a canonical version; raise a new item to change it")
        if action == "correct" and not (text or "").strip():
            raise ValueError("a correction needs the corrected wording")
        item["status"] = REVIEW_ACTIONS[action]
        if action == "correct":
            item["corrected_text"] = text.strip()
        item["reviewed_at"] = now()
        self.ws.write("candidates.json", candidates)
        self.ws.audit("candidate_reviewed", candidate=candidate_id, action=action)
        self.refresh()
        return item

    def answer(self, prompt_id: str, answer: str) -> dict:
        questions = self.ws.read("questions.json", [])
        item = next((q for q in questions if q["prompt_id"] == prompt_id), None)
        if item is None:
            raise KeyError(prompt_id)
        if not answer.strip():
            raise ValueError("an answer cannot be empty")
        item.update({"state": "answered", "answer": answer.strip(), "answered_at": now()})
        self.ws.write("questions.json", questions)
        self.ws.audit("question_answered", prompt=prompt_id)
        return item

    # ----- canonical commit -----
    def commit_accepted(self, reason: str = "Accept reviewed intake items") -> dict:
        """Write accepted and corrected items into the next canonical version. Nothing else reaches canonical."""
        store = self.ws.store
        current = store.load_current()
        candidates = self.candidates()
        todo = [
            c
            for c in candidates
            if c["status"] in ("accepted", "corrected") and not c.get("canonical_id") and c["type"] != "claim"
        ]
        stored = self.ws.read("questions.json", [])
        pending = [
            q for q in stored if q["state"] == "answered" and q.get("committed_state") != "answered"
        ]  # open questions stay in the workspace
        if not todo and not pending:
            return {"version": current.version, "changed": False, "message": "nothing accepted since the last version"}
        moment = datetime.now(UTC).replace(microsecond=0)
        sources = {s["id"]: s for s in self.sources()}
        evidence = list(current.evidence)
        ev_for: dict[str, str] = {e.locator: e.id for e in evidence}

        def evidence_id(source_id: str) -> str:
            s = sources[source_id]
            locator = s["stored_as"] or s["label"]
            if locator not in ev_for:
                new = f"EVD-{len(evidence) + 1:03d}"
                kind = "input-file" if s["stored_as"] else "user-statement"
                evidence.append(
                    Evidence(
                        id=new,
                        engagement_id=self.ws.engagement_id,
                        title=s["label"],
                        kind=kind,
                        locator=locator,
                        sha256=s["sha256"] if s["stored_as"] else None,
                        accessed_at=moment,
                    )
                )
                ev_for[locator] = new
            return ev_for[locator]

        reqs, assumptions = list(current.requirements), list(current.assumptions)
        owner = "unassigned (synthetic)"
        for c in todo:
            text = c.get("corrected_text") or c["text"]
            where = f"{sources[c['source_id']]['label']}: {c['locator']}"
            common = {
                "engagement_id": self.ws.engagement_id,
                "owner": owner,
                "classification": Classification.INTERNAL,
                "evidence_ids": (evidence_id(c["source_id"]),),
                "created_at": moment,
                "updated_at": moment,
            }
            if c["type"] == "requirement":
                rid = f"REQ-{len(reqs) + 1:03d}"
                reqs.append(
                    Requirement(
                        id=rid,
                        verbatim=c["text"],
                        location=where,
                        mandatory=bool(c.get("mandatory")),
                        status="clarification-required",
                        acceptance_criteria=(f"Architect's reading: {text}",) if c.get("corrected_text") else (),
                        **common,
                    )
                )
            else:
                rid = f"ASM-{len(assumptions) + 1:03d}"
                statement = {
                    "exclusion": f"Excluded: {text}",
                    "quantity": (
                        f"Subset quantity {c.get('value')} {c.get('unit')} (pilot, wave or batch): {text}"
                        if c.get("scope") == "subset"
                        else f"Quantity {c.get('value')} {c.get('unit')}: {text}"
                    ),
                    "date": f"{c.get('role', 'date').capitalize()} {c.get('value')}: {text}",
                }[c["type"]]
                impact = {
                    "exclusion": "Reduces scope; confirm with the customer.",
                    "quantity": (
                        "Does not size the estate; confirm the plan for the waves."
                        if c.get("scope") == "subset"
                        else "Drives effort and price until an inventory validates it."
                    ),
                    "date": "Drives the schedule and the number of positions.",
                }[c["type"]]
                assumptions.append(
                    Assumption(
                        id=rid,
                        statement=statement,
                        provisional=c["type"] != "exclusion",
                        commercial_impact=impact,
                        **common,
                    )
                )
            c["canonical_id"] = rid
        clar = {c.id: c for c in current.clarifications}
        for q in pending:
            cid = q.get("canonical_id") or f"CLR-{len(clar) + 1:03d}"
            clar[cid] = Clarification(
                id=cid,
                engagement_id=self.ws.engagement_id,
                owner=owner,
                classification=Classification.INTERNAL,
                created_at=moment,
                updated_at=moment,
                question=q["question"],
                requirement_ids=(),
                state=q["state"],
                answer=q.get("answer"),
            )
            q["canonical_id"], q["committed_state"] = cid, q["state"]
        updated = current.model_copy(
            update={
                "version": current.version + 1,
                "parent_sha256": store.manifest().current.sha256,
                "created_at": moment,
                "change_reason": reason,
                "evidence": tuple(evidence),
                "requirements": tuple(reqs),
                "assumptions": tuple(assumptions),
                "clarifications": tuple(clar.values()),
            }
        )
        ref = store.commit(CanonicalVersion.model_validate(updated.model_dump(mode="python")))
        self.ws.write("candidates.json", candidates)
        self.ws.write("questions.json", stored)
        self.ws.audit("canonical_commit", version=ref.version, items=len(todo))
        self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "requirements", "version": ref.version})
        return {"version": ref.version, "changed": True, "items": len(todo)}
