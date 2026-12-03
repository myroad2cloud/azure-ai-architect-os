"""Rule-based suggestions from extracted text. Capability used: "rules" (no model).

Output is a review queue of candidates. Nothing here edits canonical records. Every candidate keeps the original
wording and the locator it came from, and is labelled as a customer statement, an architect assumption or a suggestion
by the rule that produced it.
"""

import re
from collections import defaultdict

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH_RE = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE_PATTERNS = (
    re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"),
    re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_RE})\.?,?\s+(\d{{4}})\b", re.IGNORECASE),
    re.compile(rf"\b({MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.IGNORECASE),
)
QUARTER = re.compile(r"\bQ([1-4])\s*(\d{4})\b", re.IGNORECASE)
MODAL = re.compile(
    r"\b(shall|must|requires?|required to|is required|are required|needs? to|will need to|should|expected to)\b",
    re.IGNORECASE,
)
MANDATORY = re.compile(r"\b(shall|must|requires?|required)\b", re.IGNORECASE)
EXCLUSION = re.compile(
    r"\b(out of scope|excluded|not included|is not in scope|are not in scope|will not be|not part of|"
    r"nothing\b.{0,60}\bin scope)\b",
    re.IGNORECASE,
)
QUANTITY = re.compile(
    r"(?<!tier )(?<!level )(?<!phase )(?<!wave )(?<!stage )\b(\d[\d,]*)\s+"
    r"(vms?|virtual machines?|servers?|applications?|apps?|databases?|dbs?|subscriptions?|sites?|users?)\b",
    re.IGNORECASE,
)
SUBSET_WORDS = re.compile(
    r"\b(pilot|waves?|batch(?:es)?|phases?|initial|first|trial|sample|poc|proof of concept|of which|including|"
    r"main|each|per)\b",
    re.IGNORECASE,
)
SUBSET_AFTER = re.compile(
    r"^\s*(?:in|per|for|during|within)\s+(?:the |each |every |a |our |this )?"
    r"(?:pilot|waves?|batch|phase|first|initial|main|trial)\b",
    re.IGNORECASE,
)
TOTAL_AFTER = re.compile(
    r"^.{0,12}\b(?:in total|in all|overall|altogether)\b|"
    r"^\s*(?:in|over|across|within)\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|several|multiple)\s+"
    r"(?:waves|batches|phases)\b",
    re.IGNORECASE,
)
TOTAL_BEFORE = re.compile(r"\b(?:total of|totalling|overall|entire|whole|all)\s*$", re.IGNORECASE)
BEFORE_WINDOW = 48


def quantity_scope(sentence: str, match: re.Match) -> str:
    """Is this number the estate size, a subset of it (pilot, wave, batch), or unclear?

    total: stated as a total, or no subset wording near it. subset: a pilot, wave, batch or phase within the estate.
    ambiguous: subset wording is in the sentence but not next to the number; the architect confirms.
    """
    before = sentence[max(0, match.start() - BEFORE_WINDOW) : match.start()]
    after = sentence[match.end() : match.end() + 40]
    if TOTAL_AFTER.search(after) or TOTAL_BEFORE.search(before):
        return "total"
    if SUBSET_WORDS.search(before) or SUBSET_AFTER.search(after):
        return "subset"
    if SUBSET_WORDS.search(sentence):
        return "ambiguous"
    return "total"


UNIT_DRIVER = {
    "vm": "vm_count",
    "virtual machine": "vm_count",
    "server": "vm_count",
    "application": "application_count",
    "app": "application_count",
    "database": "database_count",
    "db": "database_count",
}
DEADLINE_WORDS = re.compile(
    r"\b(go-?live|cut-?over|complete|completion|deadline|finish|deliver|no later than|due|target|live by|migrate by)\b",
    re.IGNORECASE,
)
START_WORDS = re.compile(r"\b(start|kick-?off|mobili[sz]ation|commence)\b", re.IGNORECASE)
PRODUCTS = (
    "azure firewall",
    "expressroute",
    "vpn gateway",
    "azure migrate",
    "azure policy",
    "defender for cloud",
    "entra",
    "private link",
    "private endpoint",
    "azure monitor",
    "site recovery",
    "azure sql",
    "managed instance",
    "availability zone",
    "aks",
    "landing zone",
    "virtual wan",
    "azure backup",
    "key vault",
    "azure openai",
    "foundry",
    "azure bastion",
    "application gateway",
    "front door",
    "azure vmware",
    "azure files",
)
ASSERTION = re.compile(
    r"\b(supports?|provides?|is available|are available|available in|generally available|ga\b|preview|"
    r"zone-redundant|sla|guarantees?|includes?|enables?|requires?|required|only|region|sku|tier|limit|"
    r"can move|can be|without|every|all)\b",
    re.IGNORECASE,
)

PRODUCT_RE = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in PRODUCTS) + r")s?\b", re.IGNORECASE)


def products_in(text: str) -> list[str]:
    """Product names as whole words ('central' is not 'entra')."""
    return list(
        dict.fromkeys(
            m.group(0).lower().rstrip("s") if m.group(0).lower() not in PRODUCTS else m.group(0).lower()
            for m in PRODUCT_RE.finditer(text)
        )
    )


ORIGIN_KIND = {"customer": "customer-statement", "architect": "architect-assumption"}


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9])", text)
    return [p.strip() for p in parts if len(p.strip()) > 12]


def normalise_date(text: str) -> list[str]:
    found = []
    m = DATE_PATTERNS[0].search(text)
    if m:
        found.append(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")
    for m in DATE_PATTERNS[1].finditer(text):
        month = MONTHS.index(m.group(2).lower()[:3]) + 1
        found.append(f"{int(m.group(3)):04d}-{month:02d}-{int(m.group(1)):02d}")
    for m in DATE_PATTERNS[2].finditer(text):
        month = MONTHS.index(m.group(1).lower()[:3]) + 1
        found.append(f"{int(m.group(3)):04d}-{month:02d}-{int(m.group(2)):02d}")
    found.extend(f"{m.group(2)}-Q{m.group(1)}" for m in QUARTER.finditer(text))
    return list(dict.fromkeys(found))


def _driver_for(unit_word: str) -> str | None:
    word = unit_word.lower().rstrip("s")
    return UNIT_DRIVER.get(word)


def candidates_from_units(source: dict, units: list[dict]) -> list[dict]:
    """One reviewable candidate per finding. `source` is the register entry, `units` the extracted text units."""
    kind = ORIGIN_KIND.get(source["origin"], "ai-suggestion")
    found = []

    def add(kind_name: str, text: str, locator: str, rule: str, **extra) -> None:
        found.append(
            {
                "type": kind_name,
                "text": text,
                "locator": locator,
                "source_id": source["id"],
                "statement_kind": kind,
                "rule": rule,
                "capability": "rules",
                "status": "suggested",
                **extra,
            }
        )

    for unit in units:
        for sentence in _sentences(unit["text"]):
            primary = None
            if EXCLUSION.search(sentence):
                primary = "exclusion"
                add("exclusion", sentence, unit["locator"], "exclusion wording")
            elif MODAL.search(sentence):
                primary = "requirement"
                add(
                    "requirement",
                    sentence,
                    unit["locator"],
                    "obligation wording",
                    mandatory=bool(MANDATORY.search(sentence)),
                )
            matches = list(QUANTITY.finditer(sentence))
            scopes = [quantity_scope(sentence, m) for m in matches]
            if "subset" in scopes:  # the subset wording is explained by another number in this sentence
                scopes = ["total" if s == "ambiguous" else s for s in scopes]
            for m, scope in zip(matches, scopes, strict=True):
                driver = _driver_for(m.group(2))
                add(
                    "quantity",
                    sentence,
                    unit["locator"],
                    "number with a unit" if scope != "subset" else "subset quantity (pilot, wave or batch)",
                    value=int(m.group(1).replace(",", "")),
                    unit=m.group(2).lower(),
                    # A subset never sizes the estate: no driver, so no driver conflict and no driver suggestion.
                    driver=None if scope == "subset" else driver,
                    subset_of=driver if scope == "subset" else None,
                    scope=scope,
                    matched=m.group(0),
                )
            dates = normalise_date(sentence)
            if dates:
                role = (
                    "start"
                    if START_WORDS.search(sentence) and not DEADLINE_WORDS.search(sentence)
                    else ("deadline" if DEADLINE_WORDS.search(sentence) else "date")
                )
                for d in dates:
                    add("date", sentence, unit["locator"], "date in text", value=d, role=role)
            if products_in(sentence) and ASSERTION.search(sentence) and primary != "exclusion":
                add("claim", sentence, unit["locator"], "Azure product assertion (for the Microsoft claim audit)")
    # Inventory sheets: count rows by a "type" column when the sheet has one.
    found.extend(_inventory_candidates(source, units))
    return found


def _inventory_candidates(source: dict, units: list[dict]) -> list[dict]:
    by_sheet = defaultdict(list)
    for unit in units:
        m = re.match(r"sheet '([^']+)'!A(\d+):", unit["locator"])
        if m and "(header)" not in unit["locator"]:
            by_sheet[m.group(1)].append((int(m.group(2)), unit))
    out = []
    for sheet, rows in by_sheet.items():
        counts: dict[str, int] = defaultdict(int)
        for _, unit in rows:
            m = re.search(r"(?:^|; )(?:type|workload type|kind)=([^;]+)", unit["text"], re.IGNORECASE)
            if m:
                counts[m.group(1).strip().lower()] += 1
        first, last = rows[0][0], rows[-1][0]
        for label, count in counts.items():
            driver = _driver_for(label)
            last_column = rows[-1][1]["locator"].split(":")[1].rstrip("0123456789")
            out.append(
                {
                    "type": "quantity",
                    "text": f"{count} rows of type '{label}' in sheet '{sheet}'",
                    "locator": f"sheet '{sheet}'!A{first}:{last_column}{last}",
                    "source_id": source["id"],
                    "statement_kind": ORIGIN_KIND.get(source["origin"], "ai-suggestion"),
                    "rule": "row count by type column",
                    "capability": "rules",
                    "status": "suggested",
                    "value": count,
                    "unit": label,
                    "driver": driver,
                }
            )
    return out


def conflicts(candidates: list[dict]) -> list[dict]:
    """Same kind of fact with different values, shown with both sources. Rejected candidates are ignored."""
    live = [c for c in candidates if c["status"] != "rejected"]
    out = []
    by_role = defaultdict(list)
    for c in live:
        if c["type"] == "date" and c.get("role") in ("deadline", "start"):
            by_role[c["role"]].append(c)
    for role, items in by_role.items():
        values = {c["value"] for c in items}
        if len(values) > 1:
            out.append({"kind": "date", "subject": f"{role} date", "items": [_cite(c) for c in items]})
    by_driver = defaultdict(list)
    for c in live:
        if c["type"] == "quantity" and c.get("driver"):
            by_driver[c["driver"]].append(c)
    for driver, items in by_driver.items():
        if len({c["value"] for c in items}) > 1:
            out.append({"kind": "quantity", "subject": driver, "items": [_cite(c) for c in items]})
    return out


def _cite(c: dict) -> dict:
    return {
        "candidate_id": c.get("id"),
        "value": c.get("value"),
        "source_id": c["source_id"],
        "locator": c["locator"],
        "text": c["text"][:200],
        "status": c["status"],
    }


def open_questions(prompts: list[dict], all_text: str, candidates: list[dict]) -> list[dict]:
    """Ask only about material gaps: an answer that could change scope, design, staffing, price or commitments."""
    questions = []
    for prompt in prompts:
        if not prompt.get("material"):
            continue
        if prompt.get("detect") and re.search(prompt["detect"], all_text, re.IGNORECASE):
            continue
        if prompt.get("driver") and any(
            c.get("driver") == prompt["driver"] for c in candidates if c["status"] != "rejected"
        ):
            continue
        questions.append(
            {
                "prompt_id": prompt["id"],
                "question": prompt["question"],
                "affects": prompt["affects"],
                "state": "open",
                "answer": None,
            }
        )
    return questions
