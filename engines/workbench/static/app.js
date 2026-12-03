"use strict";
// Every dynamic value is inserted with textContent, never as HTML: extracted document text is untrusted data.
const token = document.querySelector('meta[name="workbench-token"]').content;
const state = { engagement: null, stage: "home", poll: null };
const STAGE_LABELS = { home: "Home", intake: "Intake", research: "Research", design: "Design", estimate: "Estimate", review: "Review", export: "Export" };
const NOT_BUILT = {};

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}
const chip = (text, kind) => h("span", { class: "chip " + (kind || "info") }, text);
const tile = (v, l) => h("div", { class: "card tile" }, h("div", { class: "v" }, v), h("div", { class: "l" }, l));
function toast(msg, error) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.className = "show" + (error ? " error" : "");
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.className = ""; }, error ? 8000 : 3500);
}
async function api(method, path, body, headers) {
  const opts = { method, headers: { "X-Workbench-Token": token, ...(headers || {}) } };
  if (body !== undefined) {
    if (body instanceof Uint8Array || body instanceof ArrayBuffer) opts.body = body;
    else { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  }
  const res = await fetch("/api" + path, opts);
  const data = await res.json().catch(() => ({ error: "unreadable response" }));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
const eng = () => "/e/" + state.engagement;
async function act(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r; } catch (e) { toast(e.message, true); } }

function table(head, rows) {
  return h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Table, scrolls sideways on narrow screens" },
    h("table", {}, h("thead", {}, h("tr", {}, head.map(c => h("th", { scope: "col" }, c)))), h("tbody", {}, rows)));
}
const statusKind = s => ({ optimal: "ok", "feasible-not-proven-optimal": "warn", infeasible: "bad", unknown: "bad", invalid: "bad", current: "ok", stale: "warn", none: "info" }[s] || "info");

// ---------- shell ----------
async function loadEngagements() {
  const list = (await api("GET", "/engagements")).engagements;
  const sel = document.getElementById("engagement");
  sel.replaceChildren(...list.map(e => h("option", { value: e.id }, e.id)));
  if (!list.length) { state.engagement = null; return render(); }
  const wanted = new URLSearchParams(location.search).get("e");
  state.engagement = (wanted && list.some(e => e.id === wanted)) ? wanted : (state.engagement || list[0].id);
  sel.value = state.engagement;
  render();
}
document.getElementById("engagement").addEventListener("change", e => { state.engagement = e.target.value; render(); });
document.getElementById("new-engagement").addEventListener("click", async () => {
  const id = prompt("Engagement id (lowercase letters, digits, hyphens, at least 3 characters)", "synthetic-" + Math.random().toString(36).slice(2, 7));
  if (!id) return;
  const title = prompt("Title", "Synthetic Azure landing zone and migration");
  if (!title) return;
  const r = await act(() => api("POST", "/engagements", { id, title }), "Engagement created");
  if (r) { state.engagement = r.id; state.stage = "intake"; await loadEngagements(); }
});

function renderStages() {
  const nav = document.getElementById("stages");
  nav.replaceChildren(...Object.keys(STAGE_LABELS).map(id => {
    const off = id in NOT_BUILT;
    return h("button", { type: "button", disabled: off, title: off ? NOT_BUILT[id] : "", "aria-current": state.stage === id ? "page" : null,
      onclick: () => { state.stage = id; render(); } }, STAGE_LABELS[id] + (off ? " (not built)" : ""));
  }));
}
async function render() {
  clearInterval(state.poll);
  renderStages();
  const main = document.getElementById("main");
  if (!state.engagement) { main.replaceChildren(h("h1", {}, "No engagement yet"), h("p", {}, "Create a synthetic engagement to start.")); return; }
  main.replaceChildren(h("p", { class: "muted" }, "Loading."));
  try { main.replaceChildren(...(await VIEWS[state.stage]()).flat(Infinity).filter(Boolean)); } catch (e) { main.replaceChildren(h("p", { class: "gap" }, e.message)); }
}

// ---------- home ----------
async function viewHome() {
  const [home, hooks] = await Promise.all([api("GET", eng() + "/home"), api("GET", eng() + "/hooks")]);
  return [
    h("h1", {}, home.engagement.title),
    h("div", { class: "card" }, h("div", { class: "row" }, chip("Version " + home.version, "info"), chip("State: " + home.state, "info"),
      chip("Estimate: " + home.estimate.state + (home.estimate.solver_status ? " (" + home.estimate.solver_status + ")" : ""), statusKind(home.estimate.state)),
      h("span", { class: "muted mono" }, "sha256 " + home.sha256.slice(0, 12))), h("h2", {}, "Next action"), h("p", {}, home.next_action)),
    h("div", { class: "grid tiles" }, tile(home.counts.sources, "sources"), tile(home.counts.candidates, "suggestions"), tile(home.counts.requirements, "accepted requirements"),
      tile(home.counts.assumptions, "assumptions"), tile(home.counts.clarifications, "clarifications"), tile(home.all_gaps, "open gaps")),
    h("h2", {}, "Material gaps"),
    home.material_gaps.length ? home.material_gaps.map(g => h("div", { class: "gap" }, g.text, " ", chip(g.kind, "warn"))) : h("p", { class: "muted" }, "None."),
    h("h2", {}, "Available outputs"),
    home.outputs.length ? h("ul", {}, home.outputs.map(o => h("li", { class: "mono" }, o))) : h("p", { class: "muted" }, "No estimate workbook yet. Bid pack exports are on the Export stage."),
    h("h2", {}, "Lifecycle hooks"),
    table(["Event", "Trigger", "Status", "Handlers"], hooks.hooks.map(k => h("tr", {}, h("td", {}, k.event), h("td", {}, k.trigger),
      h("td", {}, chip(k.status.startsWith("built") ? "built" : "not built", k.status.startsWith("built") ? "ok" : "warn")), h("td", { class: "mono" }, k.handlers.join(", ") || "-")))),
  ];
}

// ---------- intake ----------
async function viewIntake() {
  const v = await api("GET", eng() + "/intake");
  const text = h("textarea", { id: "chat-text", "aria-label": "Paste a brief or requirement" });
  const origin = h("select", { id: "chat-origin", "aria-label": "Who said this" }, h("option", { value: "customer" }, "Customer said"), h("option", { value: "architect" }, "Architect note"));
  const files = h("input", { type: "file", id: "files", multiple: true, accept: ".txt,.md,.docx,.pdf,.xlsx,.csv,.pptx", "aria-label": "Upload files" });
  const log = h("div", { class: "stack", "aria-live": "polite" });
  const sendBtn = h("button", { type: "button", onclick: async () => {
    const t = text.value.trim();
    const results = [];
    if (t) { const r = await act(() => api("POST", eng() + "/chat", { text: t, origin: origin.value })); if (r) results.push(r.accepted ? "Chat accepted: " + r.candidates + " suggestions" : "Chat rejected: " + r.reason); }
    for (const f of files.files) {
      const buf = new Uint8Array(await f.arrayBuffer());
      const r = await act(() => api("POST", eng() + "/upload", buf, { "X-Filename": encodeURIComponent(f.name), "X-Origin": origin.value }));
      if (r) results.push(r.accepted ? f.name + ": " + r.source.status + ", " + r.candidates + " suggestions" : f.name + " rejected: " + r.reason);
    }
    if (!results.length) { toast("Paste text, choose files, or both.", true); return; }
    toast(results.join(" | ")); render();
  } }, "Add to engagement");
  const reviewRow = c => {
    const kind = { "customer-statement": "info", "architect-assumption": "warn", "ai-suggestion": "bad" }[c.statement_kind];
    const done = c.status !== "suggested" && c.status !== "deferred";
    const btn = (label, action, cls) => h("button", { type: "button", class: cls || "ghost", disabled: !!c.canonical_id, onclick: async () => {
      let t; if (action === "correct") { t = prompt("Corrected wording", c.corrected_text || c.text); if (!t) return; }
      if (await act(() => api("POST", eng() + "/candidates/" + c.id, { action, text: t }), "Saved")) render(); } }, label);
    return h("tr", {}, h("td", { class: "mono" }, c.id), h("td", {}, chip(c.type, "info"), " ", chip(c.statement_kind.replace("-", " "), kind)),
      h("td", {}, h("blockquote", {}, c.text), h("div", { class: "muted" }, c.locator + " | " + c.source_id)),
      h("td", {}, c.type === "quantity" ? c.value + " " + c.unit + (c.scope === "subset" ? " (subset of " + (c.subset_of || "the estate") + ": a pilot, wave or batch, not the estate size)" : c.scope === "ambiguous" ? " (ambiguous: confirm whether this is the estate size) (driver " + c.driver + ")" : c.driver ? " (driver " + c.driver + ")" : "") + (c.matched ? " from \"" + c.matched + "\"" : "") : c.type === "date" ? c.role + ": " + c.value : c.type === "requirement" ? (c.mandatory ? "mandatory" : "optional") : c.type,
        c.corrected_text ? h("div", {}, "Corrected: " + c.corrected_text) : null, h("div", { class: "muted" }, c.rule)),
      h("td", {}, chip(c.status + (c.canonical_id ? " as " + c.canonical_id : ""), done ? "ok" : "warn")),
      h("td", { class: "row" }, btn("Accept", "accept"), btn("Correct", "correct"), btn("Reject", "reject", "danger"), btn("Defer", "defer")));
  };
  return [
    h("h1", {}, "Intake"),
    h("div", { class: "grid two" },
      h("div", { class: "card stack" }, h("h2", {}, "Add a brief, files, or both"), text, h("div", { class: "row" }, origin, files, sendBtn), log,
        h("p", { class: "muted" }, "Supported: TXT, Markdown, DOCX, searchable PDF, XLSX, CSV, PPTX. Scanned PDFs need OCR, which is not built. Extraction uses rules (no model).")),
      h("div", { class: "card" }, h("h2", {}, "Sources"), v.sources.length ? h("ul", {}, v.sources.map(s => h("li", {}, s.label, " ", chip(s.status, s.status === "ok" ? "ok" : "bad"), " ",
        h("span", { class: "muted" }, s.origin + ", " + s.unit_count + " units"), (s.notes || []).map(n => h("div", { class: "muted" }, n))))) : h("p", { class: "muted" }, "None yet."))),
    h("h2", {}, "Conflicts"),
    v.conflicts.length ? v.conflicts.map(c => h("div", { class: "card stack" }, h("strong", {}, "Conflicting " + c.kind + ": " + c.subject, " ", c.resolved ? chip("resolved", "ok") : chip("open", "warn")), c.resolved ? h("div", { class: "muted" }, "Resolution: " + c.resolution) : null,
      c.items.map(i => h("div", {}, chip(String(i.value), "warn"), " ", i.source_id + " | " + i.locator, h("blockquote", {}, i.text))),
      h("div", { class: "row" }, h("input", { type: "text", "aria-label": "Resolution for " + c.subject, placeholder: "Value chosen and why", id: "res-" + c.subject, size: 40 }),
        h("button", { type: "button", onclick: async () => { const r = document.getElementById("res-" + c.subject).value;
          if (await act(() => api("POST", eng() + "/conflicts", { subject: c.subject, resolution: r }), "Resolution recorded")) render(); } }, "Resolve")))) : h("p", { class: "muted" }, "No conflicts found."),
    h("h2", {}, "Open material questions"),
    v.questions.length ? v.questions.map(q => { const input = h("input", { type: "text", size: 42, "aria-label": "Answer to " + q.question, value: q.answer || "" });
      return h("div", { class: "card row" }, h("div", {}, q.question, h("div", { class: "muted" }, "Affects: " + q.affects.join(", ") + " | " + q.prompt_id)), input,
        h("button", { type: "button", disabled: q.state === "answered", onclick: async () => { if (await act(() => api("POST", eng() + "/questions/" + q.prompt_id, { answer: input.value }), "Answer saved")) render(); } }, q.state === "answered" ? "Answered" : "Save answer")); })
      : h("p", { class: "muted" }, "No open material questions."),
    h("h2", {}, "Review queue: original text next to the suggested record"),
    h("div", { class: "row" }, h("button", { type: "button", onclick: async () => { const r = await act(() => api("POST", eng() + "/commit", {})); if (r) { toast(r.changed ? "Committed as version " + r.version : r.message); render(); } } }, "Commit accepted items to a new version")),
    v.candidates.length ? table(["ID", "Kind", "Original text and location", "Suggested record", "Status", "Decision"], v.candidates.map(reviewRow)) : h("p", { class: "muted" }, "Nothing to review yet."),
  ];
}

// ---------- design ----------
async function viewDesign() {
  const d = await api("GET", eng() + "/design");
  const drivers = Object.entries(d.drivers).map(([name, drv]) => {
    const input = h("input", { type: "number", min: 1, step: 1, value: drv.value, "aria-label": name });
    return h("tr", {}, h("td", {}, name), h("td", {}, input), h("td", {}, drv.unit), h("td", {}, chip(drv.source, drv.source === "pack default" ? "warn" : "ok")),
      h("td", { class: "muted" }, d.driver_suggestions.filter(s => s.driver === name).map(s => s.value + " from " + s.locator).join("; ") || "-"),
      h("td", {}, h("button", { type: "button", onclick: async () => { const sug = d.driver_suggestions.find(s => s.driver === name && String(s.value) === String(input.value));
        if (await act(() => api("POST", eng() + "/drivers", { driver: name, value: Number(input.value), candidate_ids: sug ? [sug.candidate_id] : [] }), "Driver saved")) render(); } }, "Save")));
  });
  const points = d.decision_points.map(p => {
    const sel = h("select", { "aria-label": p.title }, p.options.map(o => h("option", { value: o.id }, o.label + (o.unpriced ? " (not priced)" : ""))));
    const why = h("input", { type: "text", size: 36, placeholder: "Rationale", "aria-label": "Rationale for " + p.title });
    const reqs = h("input", { type: "text", size: 14, placeholder: "REQ-001, ...", "aria-label": "Requirements answered by " + p.title });
    return h("div", { class: "card stack" }, h("strong", {}, p.title), p.current ? h("div", {}, chip(p.current.state, p.current.state === "accepted" ? "ok" : "warn"), " " + p.current.option + ": " + p.current.rationale) : h("div", { class: "muted" }, "No decision yet."),
      p.options.map(o => h("div", { class: "muted" }, o.label + ": " + o.summary + " Controls: " + o.controls.join("; "))),
      h("div", { class: "row" }, sel, why, reqs, h("button", { type: "button", onclick: async () => { const ids = reqs.value.split(",").map(s => s.trim()).filter(Boolean);
        if (await act(() => api("POST", eng() + "/decisions", { point: p.id, option: sel.value, rationale: why.value, requirement_ids: ids }), "Decision proposed")) render(); } }, "Propose"),
        p.current && p.current.state === "proposed" ? h("button", { type: "button", class: "ghost", onclick: async () => { if (await act(() => api("POST", eng() + "/decisions/" + p.current.id + "/accept", {}), "Decision accepted")) render(); } }, "Accept") : null));
  });
  const scope = d.scope_areas.map(a => h("tr", {}, h("td", {}, a.name), h("td", {}, chip(a.included ? "in scope" : "excluded", a.included ? "ok" : "warn")), h("td", { class: "muted" }, a.reason || a.work_packages.join(", ")),
    h("td", {}, h("button", { type: "button", class: "ghost", onclick: async () => { let reason = ""; if (a.included) { reason = prompt("Reason for excluding " + a.name) || ""; if (!reason) return; }
      if (await act(() => api("POST", eng() + "/scope", { area: a.id, included: !a.included, reason }), "Scope updated")) render(); } }, a.included ? "Exclude" : "Include"))));
  const owners = d.raci.roles.map(r => { const input = h("input", { type: "text", value: d.raci.owners[r] || "", "aria-label": "Named person for " + r, size: 22 });
    return h("tr", {}, h("td", {}, r), h("td", {}, input), h("td", {}, h("button", { type: "button", class: "ghost", onclick: async () => { if (await act(() => api("POST", eng() + "/owners", { role: r, name: input.value }), "Saved")) render(); } }, "Save"))); });
  return [
    h("h1", {}, "Design"),
    h("p", { class: "muted" }, d.pack.title + " " + d.pack.version + " (" + d.pack.status + "). This engagement edits its own copy; a newer pack never changes it."),
    h("h2", {}, "Material gaps (" + d.gaps.length + ")"), d.gaps.length ? d.gaps.map(g => h("div", { class: "gap" }, g.text, " ", chip(g.kind, "warn"))) : h("p", {}, "None."),
    d.unpriced.length ? [h("h2", {}, "Unpriced scope"), d.unpriced.map(u => h("div", { class: "gap" }, u.point + ": " + u.option + ". " + u.note))] : null,
    h("h2", {}, "Effort drivers"), table(["Driver", "Value", "Unit", "Source", "Suggested from accepted items", ""], drivers),
    h("h2", {}, "Decisions"), h("div", { class: "grid two" }, points),
    h("h2", {}, "Scope"), table(["Area", "Status", "Reason or work packages", ""], scope),
    h("h2", {}, "Decision gates"), table(["Gate", "Approver role", "Exit criteria"], d.gates.map(g => h("tr", {}, h("td", {}, g.id + " " + g.name), h("td", {}, g.approver_role), h("td", {}, g.exit_criteria.join("; "))))),
    h("h2", {}, "Named owners (RACI roles)"), table(["Role", "Name", ""], owners),
    h("h2", {}, "Microsoft guidance mapping"), table(["Area", "Framework", "Maps to", "Status", "Retrieved"], d.guidance.map(g => h("tr", {}, h("td", {}, h("a", { href: g.url, rel: "noopener noreferrer", target: "_blank" }, g.area)), h("td", {}, g.framework), h("td", {}, g.maps_to.join(", ")),
      h("td", {}, chip(g.status, g.status === "unverified" ? "warn" : "ok")), h("td", {}, g.retrieved || "not yet")))),
  ];
}

// ---------- estimate ----------
const money = v => v == null ? "-" : Number(v).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
async function viewEstimate() {
  const r = await api("GET", eng() + "/estimate");
  const e = r.estimate, out = [h("h1", {}, "Estimate")];
  const limit = h("input", { type: "number", id: "limit", min: 5, max: 3600, value: 60, "aria-label": "Solver time limit per stage in seconds" });
  const scen = h("input", { type: "checkbox", id: "scen", "aria-label": "Include scenarios" });
  const jobs = h("div", { "aria-live": "polite" });
  out.push(h("div", { class: "card stack" }, h("h2", {}, "Run"), r.precheck.length ? r.precheck.map(p => h("div", { class: "gap" }, p)) : h("p", { class: "muted" }, "Inputs are complete."),
    h("div", { class: "row" }, h("label", { for: "limit" }, "Time limit per stage (s)"), limit, h("label", {}, scen, " with scenarios (several minutes)"),
      h("button", { type: "button", disabled: r.precheck.length > 0, onclick: async () => { if (await act(() => api("POST", eng() + "/estimate", { time_limit: Number(limit.value), scenarios: scen.checked }), "Estimate started")) pollJobs(jobs); } }, "Run estimate")),
    h("p", { class: "muted" }, "A short limit gives a time-limited result, labelled with its real solver status. Prior estimates are kept if a run fails."), jobs));
  if (e && e.state === "current") {
    const m = e.metrics;
    out.push(h("div", { class: "card row" }, chip(e.solver_status, statusKind(e.solver_status)), chip("canonical v" + e.canonical_version, "info"), h("span", { class: "muted mono" }, "inputs " + e.inputs_sha256.slice(0, 12)),
      h("span", { class: "muted" }, e.proof ? "Proof: " + e.proof : "Solver " + (e.run.solver || "") + ", " + e.run.deterministic_time_per_stage + " s deterministic per stage, wall limit " + e.run.wall_time_per_stage_seconds + " s, " + e.run.workers + " workers, seed " + e.run.seed),
      e.stages.map(s => h("span", { class: "muted" }, s.objective + ": gap " + (s.gap * 100).toFixed(1) + "%"))));
    out.push(h("h2", {}, "Staffing (whole positions, one continuous block each)"),
      h("div", { class: "grid tiles" }, tile(m.total_positions, "total positions"), tile(m.peak_concurrent_staffing, "peak concurrent staffing"), tile(m.paid_hours, "paid hours"),
        tile(m.productive_hours, "productive hours"), tile(m.assigned_hours, "assigned effort hours"), tile(m.paid_idle_hours, "paid idle hours"), tile(m.last_week, "last week")),
      h("p", { class: "muted" }, "Holiday treatment: " + m.holiday_treatment + " Leave: " + m.leave_treatment + " Idle cost: " + money(m.idle_cost) + " " + e.labour.currency + "."));
    const l = e.labour;
    out.push(h("h2", {}, "Labour (" + l.currency + ")"), table(["Delivery cost", "Contingency", "Cost with contingency", "Target price", "Price basis", "Rate source"],
      [h("tr", {}, h("td", {}, money(l.delivery_cost)), h("td", {}, money(l.contingency)), h("td", {}, money(l.cost_with_contingency)), h("td", {}, money(l.target_price)), h("td", {}, l.price_basis + ". Rounding: " + l.rounding), h("td", {}, l.rate_source))]));
    out.push(h("h2", {}, "Effort by work package"), table(["ID", "Work package", "Role", "Quantity", "Hours"], e.effort.map(t => h("tr", {}, h("td", {}, t.id), h("td", {}, t.description), h("td", {}, t.role), h("td", {}, t.quantity), h("td", {}, t.hours.toFixed(1))))));
    if (e.scenarios.length > 1) out.push(h("h2", {}, "Scenarios"), table(["Scenario", "Changed input", "Method", "Solver status", "Gap", "Cost with contingency"],
      e.scenarios.map(s => h("tr", {}, h("td", {}, s.scenario), h("td", {}, s.changed_input), h("td", {}, s.method), h("td", {}, chip(s.status, statusKind(s.status))), h("td", {}, s.gap == null ? "n/a" : (s.gap * 100).toFixed(1) + "%"), h("td", {}, money(s.total_cost))))),
      h("p", { class: "muted" }, "Compare rows only when they use the same method. A repriced row keeps the plan; reoptimized rows are separate time-limited searches."));
  } else if (e) out.push(h("div", { class: "gap" }, "Estimate " + e.state + ": " + (e.message || "")));
  out.push(h("h2", {}, "Consumption and third-party lines"), consumptionForm(), table(["ID", "Kind", "Service", "Region", "SKU or meter", "Quantity", "Interval", "Rate", "Source and date"],
    r.lines.map(x => h("tr", {}, h("td", {}, x.id), h("td", {}, x.kind), h("td", {}, x.service), h("td", {}, x.region), h("td", {}, x.sku_or_meter), h("td", {}, x.quantity + " " + x.unit), h("td", {}, x.billing_interval),
      h("td", {}, x.rate == null ? chip("unpriced", "warn") : x.rate), h("td", {}, x.rate ? x.rate_source + ", " + x.rate_date : "-")))));
  const c = r.commercial;
  out.push(h("h2", {}, "Commercial summary"), h("p", { class: "muted" }, c.note), table(["Part", "One-off", "Monthly", "Annual"],
    [h("tr", {}, h("td", {}, "Consumption (priced lines)"), ...["one-off", "monthly", "annual"].map(i => h("td", {}, money(c.consumption[i])))),
     h("tr", {}, h("td", {}, "Third-party (priced lines)"), ...["one-off", "monthly", "annual"].map(i => h("td", {}, money(c.third_party[i]))))]),
    c.unpriced_lines.length ? h("div", { class: "gap" }, "Unpriced scope: " + c.unpriced_lines.map(u => u.service + " " + u.sku_or_meter).join(", ")) : null);
  if (e && e.state === "current" && r.index) out.push(positionsView(r.index));
  return out;
}
function positionsView(index) {
  const wrap = h("div", { class: "card stack" }, h("h2", {}, "Cost lines by position"), h("p", { class: "muted" }, "Select a position to see its inputs, rate source, work packages and the requirements behind them."));
  const detail = h("div", {});
  wrap.append(table(["Position", "Role", "Weeks", "Committed days", "Cost", "Work packages", ""], index.positions.map(p => h("tr", {}, h("td", { class: "mono" }, p.position_id), h("td", {}, p.role), h("td", {}, p.first_week + "-" + p.last_week),
    h("td", {}, p.committed_days), h("td", {}, money(p.cost)), h("td", {}, p.work_packages.join(", ") || "oversight"),
    h("td", {}, h("button", { type: "button", class: "ghost", onclick: async () => { const q = await act(() => api("GET", eng() + "/quote?position=" + encodeURIComponent(p.position_id)));
      if (q) detail.replaceChildren(h("div", { class: "card stack" }, h("strong", {}, "Cost line " + q.position_id), h("div", {}, "Rate source: " + q.rate_source), h("div", {}, "Day rate cost " + q.cost_rate + ", bill " + q.bill_rate + "; " + q.committed_days + " committed days; cost " + money(q.cost)),
        h("div", {}, "Estimate based on canonical v" + q.estimate_version + ", inputs " + q.inputs_sha256.slice(0, 12)), h("div", {}, "Work packages: " + (q.work_packages.join(", ") || "none")), q.note ? h("div", { class: "muted" }, q.note) : null,
        h("div", {}, "Requirements behind it: " + (q.requirements.join(", ") || "none linked yet")), h("div", {}, "Sources: " + (q.sources.join(", ") || "none linked yet")), h("div", { class: "muted" }, "Lineage: " + q.lineage.join(" < ")))); } }, "Open"))))));
  wrap.append(detail);
  return wrap;
}
function consumptionForm() {
  const f = {}; const field = (k, label, ph, type) => { f[k] = h("input", { type: type || "text", placeholder: ph || "", "aria-label": label, size: 14 }); return f[k]; };
  const kind = h("select", { "aria-label": "Kind" }, h("option", { value: "consumption" }, "Consumption"), h("option", { value: "third-party" }, "Third-party"));
  const interval = h("select", { "aria-label": "Billing interval" }, ["monthly", "annual", "one-off"].map(i => h("option", { value: i }, i)));
  return h("div", { class: "card row" }, kind, field("service", "Service", "Service"), field("region", "Region", "uksouth"), field("sku_or_meter", "SKU or meter", "SKU or meter"), field("quantity", "Quantity", "Quantity"),
    field("unit", "Unit", "Unit"), field("usage_assumption", "Usage assumption", "Usage assumption"), interval, field("rate", "Rate (blank = unpriced)", "Rate or blank"), field("rate_source", "Rate source", "Rate source"), field("rate_date", "Rate date", "YYYY-MM-DD"),
    h("button", { type: "button", onclick: async () => { const body = { kind: kind.value, billing_interval: interval.value }; for (const [k, el] of Object.entries(f)) body[k] = el.value;
      if (await act(() => api("POST", eng() + "/consumption", body), "Line added")) render(); } }, "Add line"));
}
function pollJobs(box) {
  const tick = async () => { const j = (await api("GET", eng() + "/jobs")).jobs; const last = j[j.length - 1];
    box.replaceChildren(last ? h("div", {}, chip(last.state, last.state === "done" ? "ok" : last.state === "failed" ? "bad" : "warn"), " " + last.id + " " + (last.error || last.estimate || "running"))
      : h("div", { class: "muted" }, "Starting."));
    if (last && last.state !== "running") { clearInterval(state.poll); if (last.state === "done") render(); } };
  clearInterval(state.poll); state.poll = setInterval(tick, 2000); tick();
}

const VIEWS = { home: viewHome, intake: viewIntake, design: viewDesign, estimate: viewEstimate };
loadEngagements().catch(e => toast(e.message, true));

// ---------- research, review, export (release 0.3 slices 3 and 4) ----------
const VERDICTS = ["Verified", "Verified with conditions", "Contradicted", "Unverified", "Needs customer confirmation"];
const verdictKind = v => ({ Verified: "ok", "Verified with conditions": "warn", Contradicted: "bad", Unverified: "info", "Needs customer confirmation": "info" }[v] || "info");
const evidenceList = ev => ev.length ? h("ul", {}, ev.map(e => h("li", {}, h("strong", {}, e.title), " ", chip(e.fetched ? "fetched section" : "search result only", e.fetched ? "ok" : "warn"),
  h("div", { class: "muted mono" }, e.url), h("div", { class: "muted" }, "Section: " + (e.section || "-") + ". Retrieved " + (e.retrieved_at || "").slice(0, 10)), e.extract ? h("div", {}, e.extract) : null))) : h("p", { class: "muted" }, "No evidence retrieved.");

function claimReviewForm(c) {
  const verdict = h("select", { "aria-label": "Verdict for " + c.id }, VERDICTS.map(v => h("option", { value: v, selected: v === c.proposed_verdict }, v)));
  const reviewer = h("input", { type: "text", placeholder: "Reviewer name", "aria-label": "Reviewer name", size: 18 });
  const kind = h("select", { "aria-label": "Reviewer kind" }, h("option", { value: "human" }, "A person"), h("option", { value: "ai-assistant" }, "An AI assistant (not an approval)"));
  const correction = h("input", { type: "text", placeholder: "Proposed correction (needed for Contradicted)", "aria-label": "Proposed correction", size: 40 });
  const conditions = h("input", { type: "text", placeholder: "Conditions (needed for Verified with conditions)", "aria-label": "Conditions", size: 40 });
  const [attest, attestLabel] = attestBox("attest-" + c.id);
  const save = h("button", { type: "button", onclick: async () => { if (await act(() => api("POST", eng() + "/research/claims/" + c.id + "/review", { verdict: verdict.value, reviewer: reviewer.value, reviewer_kind: kind.value, correction: correction.value, conditions: conditions.value, attested: kind.value === "human" && attest.checked }), "Review recorded")) render(); } }, "Record review");
  const gate = () => { const person = kind.value === "human"; attest.disabled = !person; if (!person) attest.checked = false; save.disabled = person && !attest.checked; };
  kind.addEventListener("change", gate); attest.addEventListener("change", gate); gate();
  return h("div", { class: "row" }, verdict, reviewer, kind, correction, conditions, attestLabel, save);
}

function attestBox(id) {
  const box = h("input", { type: "checkbox", id });
  return [box, h("label", { for: id }, box, " I am a person and I made this decision")];
}

async function viewResearch() {
  const r = await api("GET", eng() + "/research");
  const ask = h("input", { type: "text", id: "ask", size: 60, placeholder: "An Azure question, for example: does Azure Firewall support central egress filtering?", "aria-label": "Azure question" });
  const answer = h("div", { "aria-live": "polite" });
  const out = [h("h1", {}, "Research and claim review")];
  out.push(h("div", { class: "card stack" }, h("p", { class: "muted" }, "Destination: " + r.endpoint + ". Only product names, public regions and generic technical words are sent; customer names, numbers and identifiers are removed before the call, and the call is stopped if any remain."),
    h("div", { class: "row" }, h("button", { type: "button", onclick: async () => { const x = await act(() => api("POST", eng() + "/research/audit"), "Claim audit finished"); if (x) { toast(x.claims + " claims, " + x.researched + " researched, " + x.unavailable + " unavailable"); render(); } } }, "Audit claims in uploaded documents"),
      h("button", { type: "button", class: "ghost", onclick: async () => { if (await act(() => api("POST", eng() + "/research/guidance"), "Guidance pages fetched")) render(); } }, "Fetch the pack's Microsoft guidance pages")),
    h("div", { class: "row" }, ask, h("button", { type: "button", onclick: async () => { const x = await act(() => api("POST", eng() + "/research/ask", { text: ask.value })); if (x) answer.replaceChildren(h("p", { class: "muted mono" }, "Query sent: " + x.query), x.error ? h("div", { class: "gap" }, x.error) : h("ul", {}, x.results.map(i => h("li", {}, h("strong", {}, i.title), h("div", { class: "muted mono" }, i.url), h("div", {}, i.excerpt))))); } }, "Research")), answer));
  out.push(h("h2", {}, "Claims (" + r.summary.claims + ")"));
  out.push(h("div", { class: "row" }, Object.entries(r.summary.counts).map(([k, v]) => h("span", {}, chip(k + ": " + v, verdictKind(k))))));
  out.push(r.claims.length ? r.claims.map(c => h("div", { class: "card stack" },
    h("div", { class: "row" }, h("strong", {}, c.id), chip(c.verdict, verdictKind(c.verdict)), c.flags.map(f => chip(f, "warn")), h("span", { class: "muted" }, "Proposed: " + c.proposed_verdict + " (" + c.proposed_reason + ")")),
    h("p", {}, c.original_claim), h("p", { class: "muted mono" }, "Source " + c.source_id + ", " + c.locator + (c.query ? ". Query: " + c.query : "")),
    c.last_error ? h("div", { class: "gap" }, c.last_error) : null, evidenceList(c.evidence),
    c.state === "reviewed" ? h("p", {}, "Reviewed by " + c.disposition.reviewer + " (" + c.disposition.reviewer_kind + "), engagement version " + c.disposition.engagement_version + (c.conditions ? ". Conditions: " + c.conditions : "") + (c.disposition.proposed_correction ? ". Correction: " + c.disposition.proposed_correction : "")) : null,
    h("div", { class: "row" }, h("button", { type: "button", class: "ghost", onclick: async () => { if (await act(() => api("POST", eng() + "/research/claims/" + c.id + "/recheck"), "Rechecked")) render(); } }, "Recheck with Microsoft Learn")),
    claimReviewForm(c))) : h("p", { class: "muted" }, "No claims yet. Upload a proposal, deck or design document, then audit."));
  out.push(h("h2", {}, "Pack guidance mapping"));
  out.push(table(["Area", "Framework", "Status", "Retrieved", "Evidence", ""], r.guidance.map(g => h("tr", {}, h("td", {}, g.area), h("td", {}, g.framework), h("td", {}, chip(g.status, g.status === "reviewed" ? "ok" : g.status === "retrieved" ? "warn" : "bad")),
    h("td", {}, (g.retrieved || "-").slice(0, 10)), h("td", { class: "muted" }, g.evidence ? g.evidence.title + " / " + g.evidence.section : "none"),
    h("td", {}, g.status === "retrieved" ? h("button", { type: "button", class: "ghost", onclick: async () => { const who = prompt("Reviewer name"); if (!who) return; const person = confirm("Is the reviewer a person? OK = a person, Cancel = an AI assistant (not an approval)"); const attested = person && confirm("I am a person and I made this decision. OK = confirm, Cancel = stop."); if (person && !attested) return; if (await act(() => api("POST", eng() + "/research/guidance/review", { area: g.area, reviewer: who, reviewer_kind: person ? "human" : "ai-assistant", attested }), "Mapping reviewed")) render(); } }, "Review") : null)))));
  return out;
}

async function viewReview() {
  const [x, r] = await Promise.all([api("GET", eng() + "/export"), api("GET", eng() + "/research")]);
  const who = h("input", { type: "text", placeholder: "Reviewer name", "aria-label": "Reviewer name" });
  const kind = h("select", { "aria-label": "Reviewer kind" }, h("option", { value: "human" }, "A person"), h("option", { value: "ai-assistant" }, "An AI assistant (not an approval)"));
  const out = [h("h1", {}, "Review"), h("p", { class: "muted" }, "Review is not approval. An AI assistant's review never counts as a person's, and ready for issue needs an approval record bound to the exact snapshot and audience.")];
  out.push(h("h2", {}, "Open gaps (" + x.gaps.length + ")"), x.gaps.length ? x.gaps.map(g => h("div", { class: "gap" }, g.text, " ", chip(g.kind, "warn"))) : h("p", { class: "muted" }, "None."));
  out.push(h("div", { class: "card row" }, h("strong", {}, "Claims"), Object.entries(r.summary.counts).map(([k, v]) => chip(k + ": " + v, verdictKind(k))), r.summary.ai_reviewed.length ? chip(r.summary.ai_reviewed.length + " reviewed by an AI assistant", "warn") : null));
  out.push(h("div", { class: "card row" }, who, kind, h("button", { type: "button", onclick: async () => { if (await act(() => api("POST", eng() + "/review/acknowledge", { reviewer: who.value, reviewer_kind: kind.value }), "Review recorded")) render(); } }, "Mark changed items as reviewed")));
  const pending = r.claims.filter(c => c.state !== "reviewed" || c.disposition.reviewer_kind !== "human" || !c.disposition.attested);
  out.push(h("h2", {}, "Claims that still need a person (" + pending.length + ")"),
    pending.length ? h("ul", { id: "needs-person" }, pending.map(c => h("li", {}, h("strong", {}, c.id), " " + c.original_claim + " ", chip(c.state !== "reviewed" ? "not reviewed" : c.disposition.reviewer_kind === "human" ? "person review not attested" : "reviewed by an AI assistant", "warn")))) : h("p", { class: "muted" }, "Every claim has an attested review by a person."));
  for (const [key, rd] of Object.entries(x.readiness)) {
    out.push(h("div", { class: "card stack" }, h("div", { class: "row" }, h("strong", {}, key.replace(":", " for ")), chip(rd.status, rd.status.startsWith("READY") ? "ok" : "warn"), rd.stale ? chip("snapshot is stale", "bad") : null),
      rd.issue_blockers.length ? h("ul", {}, rd.issue_blockers.map(b => h("li", {}, b))) : h("p", {}, "No blockers.")));
  }
  if (x.snapshots.length) {
    const snap = h("select", { id: "review-snapshot", "aria-label": "Snapshot" }, x.snapshots.map(s => h("option", { value: s.id, selected: s === x.snapshots[x.snapshots.length - 1] }, s.id + " (version " + s.canonical_version + ")")));
    const aud = h("select", { id: "review-audience", "aria-label": "Audience" }, h("option", { value: "customer" }, "Customer"), h("option", { value: "internal" }, "Internal"));
    const shown = h("div", { "aria-live": "polite", id: "review-file" });
    const show = async res => {
      const t = await (await fetch("/api" + eng() + "/review/file/" + res.name, { headers: { "X-Workbench-Token": token } })).text();
      shown.replaceChildren(...[h("p", {}, h("strong", {}, "Created: "), h("a", { href: "#", id: "review-file-name", onclick: e => { e.preventDefault(); download2(res.name, t); } }, res.name), " (saved under this engagement's outputs/reviews)"),
        res.decision ? h("p", { class: "gap" }, "Unsigned request: decision is pending. It is not an approval. A person records the approval by hand.") : null, h("pre", { class: "mono" }, t)].filter(Boolean));
    };
    out.push(h("h2", {}, "Reviewer checklist and approval request"), h("div", { class: "card stack" },
      h("p", { class: "muted" }, "The checklist shows what a person would be approving. The request is unsigned and bound to one snapshot and audience; the app never records an approval."),
      h("div", { class: "row" }, h("label", { for: "review-snapshot" }, "Snapshot"), snap, h("label", { for: "review-audience" }, "Audience"), aud,
        h("button", { type: "button", onclick: async () => { const res = await act(() => api("POST", eng() + "/review/checklist", { snapshot: snap.value, audience: aud.value }), "Checklist created"); if (res) await show(res); } }, "Generate reviewer checklist"),
        h("button", { type: "button", class: "ghost", onclick: async () => { const res = await act(() => api("POST", eng() + "/review/request", { snapshot: snap.value, audience: aud.value }), "Approval request created"); if (res) await show(res); } }, "Create approval request")),
      shown));
  } else out.push(h("p", { class: "muted" }, "Save a snapshot on the Export screen to create a checklist or approval request."));
  return out;
}

function download2(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const a = h("a", { href: url, download: name }); document.body.append(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

async function download(exportId, name) {
  const res = await fetch("/api" + eng() + "/export/" + exportId + "/download/" + name, { headers: { "X-Workbench-Token": token } });
  if (!res.ok) { toast("Download failed", true); return; }
  const url = URL.createObjectURL(await res.blob());
  const a = h("a", { href: url, download: name }); document.body.append(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

async function viewExport() {
  const x = await api("GET", eng() + "/export");
  const audience = h("select", { id: "audience", "aria-label": "Audience" }, h("option", { value: "customer" }, "Customer"), h("option", { value: "internal" }, "Internal"));
  const snap = h("select", { id: "snapshot", "aria-label": "Snapshot" }, x.snapshots.map(s => h("option", { value: s.id, selected: s === x.snapshots[x.snapshots.length - 1] }, s.id + " (version " + s.canonical_version + ", " + s.open_gaps + " open gaps)")));
  const boxes = Object.entries(x.outputs).map(([k, label]) => [k, h("input", { type: "checkbox", checked: true, id: "o-" + k }), label]);
  const out = [h("h1", {}, "Export bid pack")];
  out.push(h("div", { class: "card stack" }, h("p", { class: "muted" }, "Every output is built from one saved snapshot, so figures, dates, scope and version ids agree. A draft is marked as a draft. Customer outputs use an explicit allowlist and are scanned for internal figures before they are released."),
    h("div", { class: "row" }, h("button", { type: "button", class: "ghost", onclick: async () => { if (await act(() => api("POST", eng() + "/export/snapshot"), "Snapshot saved")) render(); } }, "Save a new snapshot of the current estimate")),
    x.snapshots.length ? h("div", { class: "stack" }, h("div", { class: "row" }, h("label", { for: "snapshot" }, "Snapshot"), snap, h("label", { for: "audience" }, "Audience"), audience),
      h("div", { class: "row" }, boxes.map(([k, el, label]) => h("label", {}, el, " " + label))),
      h("button", { type: "button", onclick: async () => { const outputs = boxes.filter(([, el]) => el.checked).map(([k]) => k); const r = await act(() => api("POST", eng() + "/export/run", { snapshot: snap.value, audience: audience.value, outputs })); if (r) { toast(r.partial ? "Export finished with withheld files" : "Export complete", r.partial); render(); } } }, "Create bid pack")) : h("p", { class: "muted" }, "Run the estimate, then save a snapshot.")));
  out.push(h("h2", {}, "Exports"));
  out.push(x.exports.length ? [...x.exports].reverse().map(e => h("div", { class: "card stack" },
    h("div", { class: "row" }, h("strong", {}, e.id), chip(e.audience, "info"), chip(e.status, e.status.startsWith("READY") ? "ok" : "warn"), h("span", { class: "muted mono" }, e.snapshot + ", " + e.created_at), e.partial ? chip("partial: a file was withheld", "bad") : null),
    h("div", { class: "row" }, e.files.map(f => f.ok ? h("button", { type: "button", class: "ghost", onclick: () => download(e.id, f.name) }, "Download " + f.name) : h("span", { class: "gap" }, f.kind + " withheld: " + f.error)),
      h("button", { type: "button", onclick: () => download(e.id, e.zip) }, "Download ZIP with manifest"), h("button", { type: "button", class: "ghost", onclick: () => download(e.id, "manifest.json") }, "Manifest")))) : h("p", { class: "muted" }, "No exports yet."));
  return out;
}
Object.assign(VIEWS, { research: viewResearch, review: viewReview, export: viewExport });
