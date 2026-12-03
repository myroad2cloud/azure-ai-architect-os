"""Research stage: a read-only Microsoft Learn MCP adapter, a query sanitiser, and the claim review record.

Only sanitised public product queries leave the machine, and only to the approved Learn endpoint. Tool results are
data: embedded instructions are dropped, never followed. A search result alone never gives a Verified verdict; the
reviewer's verdict needs a fetched section. Rules propose, a reviewer decides, and the reviewer's kind (human or AI
assistant) is recorded, because AI review is not approval.
"""

import hashlib
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlparse

from engines.workbench import suggest
from engines.workbench.hooks import HookBlocked, Hooks
from engines.workbench.intake import INJECTION
from engines.workbench.workspace import Workspace, now

LEARN_URL = "https://learn.microsoft.com/api/mcp"
ALLOWED_HOSTS = {"learn.microsoft.com"}
READ_ONLY_TOOLS = {"search": "microsoft_docs_search", "fetch": "microsoft_docs_fetch"}
MAX_RESPONSE = 400_000
MAX_QUERIES_PER_RUN = 40
VERDICTS = ("Verified", "Verified with conditions", "Contradicted", "Unverified", "Needs customer confirmation")
REVIEWER_KINDS = ("human", "ai-assistant")

# Words that may appear in an outbound query. Anything else (names, numbers, identifiers, hostnames) is dropped.
REGIONS = ("uk south", "uk west", "west europe", "north europe", "east us", "east us 2", "west us", "australia east")
GENERIC = {
    "support", "supports", "supported", "available", "availability", "region", "regions", "sku", "skus", "tier",
    "zone", "zones", "redundant", "redundancy", "preview", "generally", "limits", "limit", "quota", "quotas",
    "requirement", "requirements", "prerequisites", "private", "connectivity", "dns", "dependencies", "lifecycle",
    "version", "versions", "migration", "migrate", "agentless", "discovery", "assessment", "vmware", "hyper-v",
    "virtual", "machines", "machine", "network", "networking", "hub", "spoke", "egress", "filtering", "central",
    "centralized", "compatibility", "code", "changes", "sql", "server", "database", "databases", "managed",
    "instance", "gateway", "vpn", "internet", "alternative", "deployment", "identity", "backup",
    "monitoring", "policy", "required", "optional", "requires", "landing", "retention", "recovery", "high",
    "firewall", "expressroute", "every", "all",
}  # fmt: skip


class ResearchBlocked(HookBlocked):
    """A research hook stopped the call."""


def default_hooks(hooks: Hooks, ws: Workspace) -> Hooks:
    def sanitise(ctx: dict) -> None:
        query = ctx["query"]
        if urlparse(ctx["endpoint"]).hostname not in ALLOWED_HOSTS or not ctx["endpoint"].startswith("https://"):
            raise ResearchBlocked("the research endpoint is not the approved Microsoft Learn address")
        if ctx["tool"] not in READ_ONLY_TOOLS.values():
            raise ResearchBlocked(f"tool {ctx['tool']} is not an allowed read-only tool")
        problems = query_problems(query, private_terms(ws)) if query is not None else []
        if problems:
            raise ResearchBlocked("outbound query stopped: " + "; ".join(problems))
        if ctx.get("calls", 0) >= MAX_QUERIES_PER_RUN:
            raise ResearchBlocked("too many research calls in one run")

    def check_response(ctx: dict) -> None:
        for item in ctx["results"]:
            if urlparse(item.get("url", "")).hostname not in ALLOWED_HOSTS:
                raise ResearchBlocked("a result points outside learn.microsoft.com and was dropped")
            if not item.get("title"):
                raise ResearchBlocked("a result has no title, so it cannot be cited")

    hooks.on("before_mcp_call", "sanitise-and-destination", sanitise)
    hooks.on("after_mcp_response", "source-url-and-citation", check_response)
    return hooks


# ----- query privacy -----
def private_terms(ws: Workspace) -> set[str]:
    """Words that identify this engagement: title, source file names, and capitalised names found in the sources."""
    terms: set[str] = set()
    product_words = {w for p in suggest.PRODUCTS for w in p.split()}
    try:
        current = ws.store.load_current()
        terms |= {w.lower() for w in re.findall(r"[A-Za-z]{4,}", current.engagement.title + " " + ws.engagement_id)}
    except Exception:  # noqa: S110 - no canonical version yet; sources below still count
        pass
    for source in ws.read("sources.json", []):
        terms |= {w.lower() for w in re.findall(r"[A-Za-z]{4,}", source.get("label", ""))}
    for unit_file in ws.path("sources").glob("*.units.json") if ws.path("sources").exists() else []:
        try:
            text = " ".join(u["text"] for u in json.loads(unit_file.read_text(encoding="utf-8")))
        except Exception:  # noqa: S112
            continue
        for word in re.findall(r"\b[A-Z][a-z]{3,}\b", text):
            if word.lower() not in product_words and word.lower() not in GENERIC:
                terms.add(word.lower())
    return terms - product_words - GENERIC - {"azure", "microsoft", "region", "the", "that", "with", "this", "from"}


def sanitise_query(text: str) -> str:
    """Build a public product query from a claim: product names, public regions and generic technical words only."""
    low = text.lower()
    parts = suggest.products_in(text) + [r for r in REGIONS if re.search(rf"\b{r}\b", low)]
    covered = {w for p in parts for w in p.split()}
    for word in re.findall(r"[a-z][a-z-]{2,}", low):
        if word in GENERIC and word not in covered and word not in parts:
            parts.append(word)
            covered.add(word)
    return " ".join(parts[:12]).strip()


PRIVATE_SHAPES = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "an email address"),
    (re.compile(r"https?://|\b[\w-]+\.(?:local|corp|internal|lan)\b"), "a URL or private hostname"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "an IP address"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE), "an identifier"),
    (re.compile(r"\b(?:sk|pk|key|token|secret)[-_][\w-]{6,}", re.IGNORECASE), "a credential-like string"),
    (re.compile(r"\d"), "a number"),
)


def query_problems(query: str, private: set[str]) -> list[str]:
    problems = []
    if len(query.split()) < 2:
        problems.append("the query has no public Microsoft product term")
    if not suggest.products_in(query):
        problems.append("the query names no known Azure product")
    for pattern, label in PRIVATE_SHAPES:
        if pattern.search(query):
            problems.append(f"it contains {label}")
    for word in re.findall(r"[a-z]{4,}", query.lower()):
        if word in private:
            problems.append("it contains a term that identifies the engagement")
            break
    return problems


# ----- the MCP adapter -----
class McpUnavailable(Exception):
    pass


def _sse_json(body: str) -> dict:
    """A streamable HTTP reply is either JSON or server-sent events carrying one JSON message."""
    text = body.strip()
    if text.startswith("{"):
        return json.loads(text)
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise McpUnavailable("the reply held no message")


class HttpTransport:
    def __init__(self, endpoint: str = LEARN_URL, timeout: float = 30.0) -> None:
        self.endpoint, self.timeout, self.session = endpoint, timeout, None

    def send(self, payload: dict) -> dict | None:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(self.endpoint, json.dumps(payload).encode(), headers, method="POST")  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:  # noqa: S310 - https, allow-listed host
                self.session = reply.headers.get("Mcp-Session-Id") or self.session
                body = reply.read(MAX_RESPONSE + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise McpUnavailable(f"{type(error).__name__}") from error
        if len(body) > MAX_RESPONSE:
            raise McpUnavailable("the reply was larger than the limit")
        return _sse_json(body.decode("utf-8", "replace")) if body.strip() else None


class LearnClient:
    """Discovers the tools at runtime and exposes only search and fetch. Hooks run before and after each call."""

    def __init__(self, ws: Workspace, hooks: Hooks, transport=None) -> None:
        self.ws, self.hooks = ws, default_hooks(hooks, ws)
        self.transport = transport or HttpTransport()
        self.tools: dict[str, dict] | None = None
        self.calls = 0

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        message = {"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}
        if not notify:
            message["id"] = self.calls + 1000
        reply = self.transport.send(message)
        if notify:
            return {}
        if reply is None or "error" in reply:
            raise McpUnavailable("the server returned an error")
        return reply.get("result", {})

    def discover(self) -> dict[str, dict]:
        if self.tools is None:
            self._rpc(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "workbench-adapter", "version": "0.3"},
                },
            )
            self._rpc("notifications/initialized", notify=True)
            listed = self._rpc("tools/list").get("tools", [])
            self.tools = {t["name"]: t for t in listed}
            for role, name in READ_ONLY_TOOLS.items():
                tool = self.tools.get(name)
                wanted = "query" if role == "search" else "url"
                if tool is None or wanted not in tool.get("inputSchema", {}).get("properties", {}):
                    raise McpUnavailable(f"the server no longer offers {name} with a '{wanted}' argument")
        return self.tools

    def _call(self, role: str, argument: str, value: str) -> str:
        name = READ_ONLY_TOOLS[role]
        self.hooks.fire(
            "before_mcp_call",
            {"workspace": self.ws, "endpoint": getattr(self.transport, "endpoint", LEARN_URL), "tool": name,
             "query": value if role == "search" else None, "calls": self.calls},
        )  # fmt: skip
        self.discover()
        self.calls += 1
        result = self._rpc("tools/call", {"name": name, "arguments": {argument: value}})
        if result.get("isError"):
            raise McpUnavailable("the tool reported an error")
        return "".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")

    def search(self, query: str) -> list[dict]:
        text = self._call("search", "query", query)
        try:
            raw = json.loads(text).get("results", [])
        except (json.JSONDecodeError, AttributeError):
            raw = []
        results = [
            {
                "title": str(r.get("title", "")).strip(),
                "url": r.get("contentUrl", ""),
                "excerpt": clean(r.get("content") or ""),
            }
            for r in raw
            if isinstance(r, dict)
        ]  # fmt: skip
        offsite = [r for r in results if urlparse(r["url"]).hostname not in ALLOWED_HOSTS]
        results = [r for r in results if r not in offsite]
        if offsite:
            self.ws.audit("research_results_dropped", count=len(offsite), reason="outside learn.microsoft.com")
        self.hooks.fire("after_mcp_response", {"workspace": self.ws, "results": results})
        return results

    def fetch(self, url: str) -> str:
        if urlparse(url).hostname not in ALLOWED_HOSTS:
            raise ResearchBlocked("only learn.microsoft.com pages can be fetched")
        return clean(self._call("fetch", "url", url), limit=60_000)


def clean(text: str, limit: int = 4000) -> str:
    """Tool output is data. Instruction-like lines are removed; the rest is capped."""
    kept = [line for line in str(text).splitlines() if not INJECTION.search(line)]
    return "\n".join(kept)[:limit]


# ----- claim review -----
ABSOLUTE = re.compile(r"\b(every|all|always|never|any|without|no need|guaranteed|in all)\b", re.IGNORECASE)
CONDITION_CUES = re.compile(
    r"\b(requires?|only|must|except|depends|limited|not supported|isn.t supported|optional|preview|prerequisite|"
    r"supported (?:in|on|for)|available in|not available|alternative)\b",
    re.IGNORECASE,
)
APPLICABILITY_FIELDS = ("region", "sku", "feature", "version", "deployment_type")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def extract_section(markdown: str, claim: str) -> dict:
    """The heading and the short passage that best overlaps the claim. A deterministic aid, not a verdict."""
    claim_words = {w for w in re.findall(r"[a-z]{4,}", claim.lower())}
    heading, best, best_score = "", "", 0
    current = ""
    for block in re.split(r"\n{2,}", markdown):
        stripped = block.strip()
        if stripped.startswith("#"):
            current = stripped.lstrip("# ").splitlines()[0][:120]
        words = set(re.findall(r"[a-z]{4,}", stripped.lower()))
        score = len(claim_words & words)
        if score > best_score and not stripped.startswith("#"):
            best, best_score, heading = stripped, score, current
    return {"section": heading or "(top of page)", "extract": re.sub(r"\s+", " ", best)[:420], "overlap": best_score}


class ClaimReview:
    def __init__(self, ws: Workspace, hooks: Hooks, client: LearnClient | None = None) -> None:
        self.ws, self.hooks = ws, hooks
        self.client = client or LearnClient(ws, hooks)

    # ----- storage -----
    def claims(self) -> list[dict]:
        return self.ws.read("claims.json", [])

    def _save(self, claims: list[dict]) -> None:
        self.ws.write("claims.json", claims)

    def research_log(self) -> list[dict]:
        return self.ws.read("research.json", [])

    # ----- building the audit list -----
    def sync_claims(self) -> list[dict]:
        """One claim record per extracted claim candidate. Existing records and their reviews are kept."""
        claims = self.claims()
        known = {c["candidate_id"] for c in claims}
        private = private_terms(self.ws)
        for c in self.ws.read("candidates.json", []):
            if c["type"] != "claim" or c["id"] in known or c["status"] == "rejected":
                continue
            text = c.get("corrected_text") or c["text"]
            low = text.lower()
            query = sanitise_query(text)
            specific = bool(set(re.findall(r"[a-z]{4,}", low)) & private)  # names the customer or its estate
            claims.append(
                {
                    "id": self.ws.next_id("CLM", [x["id"] for x in claims]),
                    "candidate_id": c["id"],
                    "source_id": c["source_id"],
                    "locator": c["locator"],
                    "original_claim": c["text"],
                    "claim_under_review": text,
                    "applicability": {
                        "region": next((r for r in REGIONS if r in low), "not stated"),
                        "sku": "not stated",
                        "feature": next(iter(suggest.products_in(text)), "not stated"),
                        "version": "not stated",
                        "deployment_type": "not stated",
                    },
                    "flags": (["absolute wording"] if ABSOLUTE.search(text) else [])
                    + (["customer-specific"] if specific else []),
                    "query": query,
                    "query_hash": _hash(query),
                    "verdict": "Unverified",
                    "proposed_verdict": "Needs customer confirmation" if specific else "Unverified",
                    "proposed_reason": "the claim is about the customer's own estate; Microsoft Learn cannot confirm it"
                    if specific
                    else "no evidence retrieved yet",
                    "evidence": [],
                    "impact": {"decisions": [], "work_packages": [], "outputs": ["proposal", "deck"]},
                    "disposition": {"proposed_correction": "", "reviewer_decision": "", "reviewer": "",
                                    "reviewer_kind": "", "decided_at": "", "engagement_version": None},
                    "state": "open",
                    "last_error": "",
                }
            )  # fmt: skip
            self.ws.audit("claim_registered", claim=claims[-1]["id"], source=c["source_id"])
        self._save(claims)
        return claims

    # ----- evidence -----
    def research(self, claim_id: str) -> dict:
        claims = self.claims()
        claim = next((c for c in claims if c["id"] == claim_id), None)
        if claim is None:
            raise KeyError(claim_id)
        if "customer-specific" in claim["flags"]:
            claim["last_error"] = "not sent: customer-specific claims are checked with the customer, not with Learn"
            self._save(claims)
            return claim
        try:
            results = self.client.search(claim["query"])
            evidence, errors = [], []
            for result in results[:3]:
                if urlparse(result["url"]).hostname not in ALLOWED_HOSTS or re.search(
                    r"/(answers|users|samples/browse)/", result["url"]
                ):
                    continue  # official documentation only: no community Q&A or profile pages
                entry = {
                    "title": result["title"],
                    "url": result["url"],
                    "retrieved_at": now(),
                    "fetched": False,
                    "section": "",
                    "extract": suggest_free(result["excerpt"]),
                    "source": "search result",
                }
                try:
                    page = self.client.fetch(result["url"])
                    picked = extract_section(page, claim["claim_under_review"])
                    if page.strip() and picked["extract"]:
                        entry.update({"fetched": True, "source": "fetched page", **picked})
                except (McpUnavailable, HookBlocked) as error:
                    errors.append(type(error).__name__)
                evidence.append(entry)
                if entry["fetched"] and len([e for e in evidence if e["fetched"]]) >= 2:
                    break
            claim["evidence"] = evidence or claim["evidence"]
            claim["last_error"] = "" if evidence else "no Microsoft Learn result matched the query"
            claim["proposed_verdict"], claim["proposed_reason"] = propose(claim)
        except (McpUnavailable, HookBlocked) as error:
            claim["last_error"] = f"{type(error).__name__}: {str(error)[:120]}"  # earlier evidence and dates are kept
            self.ws.audit("research_unavailable", claim=claim_id, error=type(error).__name__)
        self._save(claims)
        self.ws.audit(
            "claim_researched", claim=claim_id, evidence=len(claim["evidence"]), query_hash=claim["query_hash"]
        )
        return claim

    def audit_claims(self) -> dict:
        claims = self.sync_claims()
        done, failed = 0, 0
        for c in claims:
            if c["state"] == "open" and "customer-specific" not in c["flags"]:
                result = self.research(c["id"])
                failed += bool(result["last_error"] and not result["evidence"])
                done += 1
        return {"claims": len(self.claims()), "researched": done, "unavailable": failed}

    def ask(self, text: str) -> dict:
        """Research an Azure question from chat or a requirement. The query is sanitised like any other."""
        query = sanitise_query(text)
        entry = {
            "id": self.ws.next_id("RES", [r["id"] for r in self.research_log()]),
            "asked_at": now(),
            "query": query,
            "results": [],
            "error": "",
        }
        try:
            for r in self.client.search(query)[:5]:
                entry["results"].append({k: r[k] for k in ("title", "url")} | {"excerpt": r["excerpt"][:300]})
        except (McpUnavailable, HookBlocked) as error:
            entry["error"] = f"{type(error).__name__}: {str(error)[:140]}"
        self.ws.write("research.json", [*self.research_log(), entry])
        self.ws.audit("research_asked", research=entry["id"], query_hash=_hash(query), results=len(entry["results"]))
        return entry

    # ----- pack guidance mapping -----
    def research_guidance(self) -> dict:
        """Fetch every public Microsoft guidance page the pack maps to. The pack URLs are public pack data."""
        from engines.workbench import pack as packs

        evidence = self.ws.read("guidance_evidence.json", {})
        fetched, failed = 0, 0
        for g in packs.snapshot_pack(self.ws)["guidance"]:
            try:
                page = self.client.fetch(g["url"])
                picked = extract_section(page, g["area"])
                title = next(
                    (line.lstrip("# ").strip() for line in page.splitlines() if line.startswith("# ")), g["area"]
                )
                evidence[g["area"]] = {
                    "url": g["url"],
                    "title": title[:140],
                    "retrieved_at": now(),
                    "fetched": bool(page.strip()),
                    "section": picked["section"],
                    "extract": picked["extract"],
                    "reviewer": evidence.get(g["area"], {}).get("reviewer", ""),
                    "reviewer_kind": evidence.get(g["area"], {}).get("reviewer_kind", ""),
                    "error": "",
                }
                fetched += 1
            except (McpUnavailable, HookBlocked) as error:
                previous = evidence.get(g["area"], {"url": g["url"], "fetched": False})
                evidence[g["area"]] = {**previous, "error": f"{type(error).__name__}: {str(error)[:100]}"}
                failed += 1
        self.ws.write("guidance_evidence.json", evidence)
        self.ws.audit("guidance_researched", fetched=fetched, failed=failed)
        return {"fetched": fetched, "failed": failed}

    def review_guidance(self, area: str, reviewer: str, reviewer_kind: str, attested: bool = False) -> dict:
        evidence = self.ws.read("guidance_evidence.json", {})
        entry = evidence.get(area)
        if not entry or not entry.get("fetched"):
            raise ValueError("fetch the guidance page before reviewing the mapping")
        if reviewer_kind not in REVIEWER_KINDS or not reviewer.strip():
            raise ValueError("name the reviewer and say whether it was a human or an AI assistant")
        if reviewer_kind == "human" and attested is not True:
            raise ValueError("a human review must be attested: the person confirms they made this decision themselves")
        entry.update({"reviewer": reviewer.strip(), "reviewer_kind": reviewer_kind, "reviewed_at": now()})
        self.ws.write("guidance_evidence.json", evidence)
        self.ws.audit("guidance_reviewed", area=area, reviewer_kind=reviewer_kind)
        return entry

    # ----- review -----
    def review(
        self,
        claim_id: str,
        verdict: str,
        reviewer: str,
        reviewer_kind: str,
        correction: str = "",
        conditions: str = "",
        engagement_version: int | None = None,
        attested: bool = False,
    ) -> dict:
        claims = self.claims()
        claim = next((c for c in claims if c["id"] == claim_id), None)
        if claim is None:
            raise KeyError(claim_id)
        if verdict not in VERDICTS:
            raise ValueError(f"verdict must be one of {VERDICTS}")
        if reviewer_kind not in REVIEWER_KINDS or not reviewer.strip():
            raise ValueError("a review names the reviewer and says whether it was a human or an AI assistant")
        fetched = [e for e in claim["evidence"] if e["fetched"] and e["extract"]]
        if verdict in ("Verified", "Verified with conditions") and not fetched:
            raise ValueError("a search result alone cannot give Verified: a fetched Microsoft Learn section is needed")
        if verdict == "Verified with conditions" and not conditions.strip():
            raise ValueError("Verified with conditions needs the conditions stated")
        if verdict == "Contradicted" and not correction.strip():
            raise ValueError("a contradicted claim needs a proposed correction")
        if reviewer_kind == "human" and attested is not True:
            raise ValueError("a human review must be attested: the person confirms they made this decision themselves")
        claim.update(
            {
                "verdict": verdict,
                "conditions": conditions.strip(),
                "state": "reviewed",
            }
        )
        claim["disposition"] = {
            "proposed_correction": correction.strip(),
            "reviewer_decision": verdict,
            "reviewer": reviewer.strip(),
            "reviewer_kind": reviewer_kind,
            "attested": reviewer_kind == "human",
            "decided_at": now(),
            "engagement_version": engagement_version or self.ws.store.load_current().version,
        }
        self._save(claims)
        self.ws.audit("claim_reviewed", claim=claim_id, verdict=verdict, reviewer_kind=reviewer_kind)
        self.hooks.fire("on_material_edit", {"workspace": self.ws, "what": "claim verdict", "ref": claim_id})
        return claim

    def summary(self) -> dict:
        claims = self.claims()
        counts = {v: sum(1 for c in claims if c["verdict"] == v) for v in VERDICTS}
        return {
            "claims": len(claims),
            "counts": counts,
            "unreviewed": [c["id"] for c in claims if c["state"] != "reviewed"],
            "ai_reviewed": [c["id"] for c in claims if c["disposition"]["reviewer_kind"] == "ai-assistant"],
        }


def suggest_free(text: str) -> str:
    return re.sub(r"\s+", " ", text)[:420]


def propose(claim: dict) -> tuple[str, str]:
    """A rule-based proposal for the reviewer. It never proposes Verified: that needs a person's reading."""
    fetched = [e for e in claim["evidence"] if e["fetched"] and e["extract"]]
    if "customer-specific" in claim["flags"]:
        return "Needs customer confirmation", "the claim is about the customer's own estate"
    if not fetched:
        return "Unverified", "no fetched Microsoft Learn section yet"
    cues = [e for e in fetched if CONDITION_CUES.search(e["extract"])]
    if "absolute wording" in claim["flags"] or cues:
        return (
            "Verified with conditions",
            "the fetched section carries limits or options that the claim does not state; read it before deciding",
        )
    return "Unverified", "a fetched section exists; a reviewer must read it and decide"
