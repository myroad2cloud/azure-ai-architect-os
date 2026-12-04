// Runs shared staffing cases (and optionally a CSV plan) through the browser rules.
// Usage: node run_staffing_cases.js <core.js> <cases.json> [plan.csv]
const fs = require("fs");
const core = require(process.argv[2]);
const data = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const flat = (v) => ({ code: v.code, positions: v.positions, week: v.week });
const label = (role) => data.roles[role] || role;
const cases = data.cases.map((c) => {
  const rows = c.positions.map((p) => ({ id: p.id, role: p.role, allocation: p.allocation }));
  const violations = core.validatePlan(rows, c.weeks);
  const roleOf = {};
  rows.forEach((r) => (roleOf[r.id] = r.role));
  return {
    id: c.id,
    violations: violations.map(flat),
    messages: violations.map((v) => core.message(v, roleOf, label)),
    summary: violations.length ? null : core.summarise(rows, c.weeks),
  };
});
const texts = (data.text_cases || []).map((t) => {
  const parsed = core.parseText(t.text);
  const violations = core.validatePlan(parsed.rows, t.weeks);
  return { text: t.text, unreadable: parsed.unreadable, violations: violations.map(flat) };
});
let csv = null;
if (process.argv[4]) {
  const parsed = core.parseText(fs.readFileSync(process.argv[4], "utf8"));
  const weeks = parsed.rows.length ? parsed.rows[0].allocation.length : 0;
  const violations = core.validatePlan(parsed.rows, weeks);
  csv = {
    rows: parsed.rows.length,
    weeks,
    unreadable: parsed.unreadable,
    violations: violations.map(flat),
    summary: violations.length ? null : core.summarise(parsed.rows, weeks),
  };
}
process.stdout.write(JSON.stringify({ cases, texts, csv }));
