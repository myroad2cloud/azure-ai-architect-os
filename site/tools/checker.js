/* Resource Loading Checker. Synthetic data only.
 * Reads two same-origin files (data/case.json, data/staffing-cases.json). Edits live in memory only:
 * no storage, no cookies, no other requests. Text is always set with textContent, never as markup.
 * Rules come from staffing-core.js. Schedule feasibility is NOT decided here; the Python solver decides it.
 */
(function () {
  "use strict";

  var Core = window.StaffingCore;
  var SVG_NS = "http://www.w3.org/2000/svg";
  var FIXTURE_VERSION = 1;
  var PRACTICE_FALLBACK = {
    weeks: 5,
    roles: { "azure-architect": "Azure Architect", "terraform-engineer": "Terraform Engineer" },
    rows: [
      { id: "A-01", role: "azure-architect", allocation: [0, 1, 1, 1, 0] },
      { id: "T-01", role: "terraform-engineer", allocation: [0, 0, 1, 1, 1] }
    ]
  };

  var datasets = { published: null, practice: null };
  var key = "published";
  var view = "grid";
  var cells = [];
  var focusCell = { r: 0, c: 0 };
  var currentPos = 0;
  var boot = { caseError: "" };

  function $(id) {
    return document.getElementById(id);
  }
  function h(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }
  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }
  function copyRows(rows) {
    return rows.map(function (r) {
      return { id: r.id, role: r.role, allocation: r.allocation.slice() };
    });
  }
  function signature(rows) {
    return JSON.stringify(
      rows.map(function (r) {
        return [r.id, r.role, r.allocation];
      })
    );
  }
  function cur() {
    return datasets[key];
  }
  function labelOf(d, role) {
    return d.roleLabels[role] || role;
  }
  function roleMap(d) {
    var map = {};
    d.work.forEach(function (r) {
      map[r.id] = r.role;
    });
    return map;
  }
  function weekName(n) {
    return "W" + n;
  }
  // 23,24,25,26 -> "W23 to W26". Runs of one or two weeks stay as a list ("W3, W4"), so tied peaks stay visible.
  function weekList(weeks) {
    var parts = [];
    var i = 0;
    while (i < weeks.length) {
      var j = i;
      while (j + 1 < weeks.length && weeks[j + 1] === weeks[j] + 1) {
        j += 1;
      }
      if (j - i >= 2) {
        parts.push(weekName(weeks[i]) + " to " + weekName(weeks[j]));
      } else {
        for (var k = i; k <= j; k++) {
          parts.push(weekName(weeks[k]));
        }
      }
      i = j + 1;
    }
    return parts.join(", ");
  }
  function getJson(url) {
    return fetch(url, { credentials: "omit", cache: "no-cache" }).then(function (response) {
      if (!response.ok) {
        throw new Error(url + " returned " + response.status);
      }
      return response.json();
    });
  }

  // ----- data sets -----
  function makeDataset(k, title, weeks, roleLabels, rows, extra) {
    var d = { key: k, title: title, weeks: weeks, roleLabels: roleLabels, base: copyRows(rows), work: copyRows(rows) };
    d.snapshot = (extra && extra.snapshot) || "";
    d.weekInfo = (extra && extra.weekInfo) || null;
    return d;
  }
  function buildPublished(data) {
    if (data.fixture_version !== FIXTURE_VERSION) {
      throw new Error("unsupported fixture version " + data.fixture_version);
    }
    var labels = {};
    var rows = data.positions.map(function (p) {
      labels[p.role_id] = p.role;
      return { id: p.id, role: p.role_id, allocation: p.weeks.slice() };
    });
    return makeDataset("published", "Published scenario", data.weeks, labels, rows, {
      snapshot: data.source.snapshot_id + ", canonical v" + data.source.canonical_version,
      weekInfo: data.week_info
    });
  }
  function buildPractice(cases) {
    var source = PRACTICE_FALLBACK;
    if (cases && cases.version === 1) {
      var found = cases.cases.filter(function (c) {
        return c.id === "valid-practice";
      })[0];
      if (found) {
        source = { weeks: found.weeks, roles: cases.roles, rows: found.positions };
      }
    }
    return makeDataset("practice", "Practice example (standalone)", source.weeks, source.roles, source.rows, {});
  }

  // ----- results -----
  function changeCounts(d) {
    var baseById = {};
    d.base.forEach(function (r) {
      if (!baseById[r.id]) {
        baseById[r.id] = r;
      }
    });
    var workIds = {};
    var cellsChanged = 0;
    var added = 0;
    d.work.forEach(function (r) {
      workIds[r.id] = true;
      var b = baseById[r.id];
      if (!b) {
        added += 1;
        return;
      }
      for (var i = 0; i < d.weeks; i++) {
        if (r.allocation[i] !== b.allocation[i]) {
          cellsChanged += 1;
        }
      }
    });
    var removed = 0;
    d.base.forEach(function (r) {
      if (!workIds[r.id]) {
        removed += 1;
      }
    });
    return { cells: cellsChanged, added: added, removed: removed };
  }
  function isEdited(d) {
    return signature(d.work) !== signature(d.base);
  }

  function setChips(d, edited) {
    var mode = $("chip-mode");
    if (d.key === "published") {
      mode.textContent = edited ? "Your sandbox edits" : "Published scenario";
      mode.className = "chip " + (edited ? "sandbox" : "published");
      $("chip-snapshot").textContent = "Snapshot " + d.snapshot;
    } else {
      mode.textContent = edited ? "Your sandbox edits" : "Practice example (standalone)";
      mode.className = "chip " + (edited ? "sandbox" : "published");
      $("chip-snapshot").textContent = "Not tied to any snapshot";
    }
  }

  function renderResult(d, violations, summary, edited) {
    setChips(d, edited);
    var roleOf = roleMap(d);
    var verdict = $("verdict");
    var problems = $("problems");
    clear(problems);
    if (violations.length) {
      var word = violations.length === 1 ? "problem" : "problems";
      verdict.textContent = violations.length + " " + word + " to fix. A valid result is withheld until they are fixed.";
      verdict.className = "verdict bad";
      problems.hidden = false;
      violations.slice(0, 25).forEach(function (v) {
        var li = h("li");
        li.appendChild(h("span", "", Core.message(v, roleOf, function (r) { return labelOf(d, r); })));
        var go = h("button", "link-button", v.week ? "Go to " + weekName(v.week) : "Go to position");
        go.type = "button";
        go.addEventListener("click", function () {
          goTo(v);
        });
        li.appendChild(go);
        problems.appendChild(li);
      });
      if (violations.length > 25) {
        problems.appendChild(h("li", "", "And " + (violations.length - 25) + " more. Fix these first."));
      }
      $("tile-peak").textContent = "-";
      $("tile-weeks").textContent = "-";
      $("tile-assigned").textContent = "-";
      $("hint-peak").textContent = "Withheld until the grid is valid";
      $("hint-weeks").textContent = "";
      $("hint-assigned").textContent = "";
      return;
    }
    problems.hidden = true;
    verdict.className = "verdict ok";
    if (d.key === "published") {
      verdict.textContent = edited
        ? "Valid staffing grid. This is your sandbox result. The published figures for " + d.snapshot.split(",")[0] + " are unchanged."
        : "Valid staffing grid. These are the published figures for " + d.snapshot.split(",")[0] + ".";
    } else {
      verdict.textContent = edited
        ? "Valid staffing grid. This is your sandbox result for the practice example."
        : "Valid staffing grid. This is a standalone practice example, not tied to any snapshot.";
    }
    $("tile-peak").textContent = String(summary.peak);
    $("tile-weeks").textContent = summary.peakWeeks.length ? weekList(summary.peakWeeks) : "none";
    $("tile-assigned").textContent = String(summary.assigned);
    var kind = edited ? "Sandbox result" : d.key === "published" ? "Published figure" : "Practice result";
    $("hint-peak").textContent = kind;
    $("hint-weeks").textContent = summary.peakWeeks.length + (summary.peakWeeks.length === 1 ? " week" : " weeks") + " at the peak";
    $("hint-assigned").textContent = "of " + d.work.length + " positions";
  }

  function renderEditSummary(d) {
    var text;
    if (!isEdited(d)) {
      text = "No edits yet. " + d.work.length + " positions.";
    } else {
      var c = changeCounts(d);
      text = d.work.length + " positions. Changed from the original: " + c.cells + " cells, " + c.added + " added, " + c.removed + " removed.";
    }
    $("edit-summary").textContent = text;
    $("reset").textContent = d.key === "published" ? "Reset to published" : "Reset to the practice example";
  }

  // ----- chart and role table -----
  function svg(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs || {}).forEach(function (name) {
      node.setAttribute(name, attrs[name]);
    });
    return node;
  }
  function renderChart(d, summary) {
    var box = $("chart");
    clear(box);
    $("legend-hol").hidden = !(d.weekInfo && d.weekInfo.some(function (w) { return w.reduced; }));
    if (!summary) {
      box.appendChild(h("p", "", "Fix the problems above to see the chart."));
      $("chart-text").textContent = "";
      return;
    }
    var n = d.weeks;
    var step = 22;
    var left = 34;
    var top = 24;
    var plot = 130;
    var width = left + n * step + 12;
    var height = top + plot + 52;
    var peak = Math.max(summary.peak, 1);
    var root = svg("svg", { viewBox: "0 0 " + width + " " + height, role: "img" });
    root.setAttribute(
      "aria-label",
      "Bar chart of weekly headcount over " + n + " weeks. Peak " + summary.peak + (summary.peakWeeks.length ? " in " + weekList(summary.peakWeeks) : "") + "."
    );
    if (n > 12) {
      root.setAttribute("data-wide", "true");
    }
    var defs = svg("defs");
    var pattern = svg("pattern", { id: "hatch", width: "6", height: "6", patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
    pattern.appendChild(svg("line", { x1: "0", y1: "0", x2: "0", y2: "6", stroke: "#8a93d6", "stroke-width": "2" }));
    defs.appendChild(pattern);
    root.appendChild(defs);
    var baseY = top + plot;
    root.appendChild(svg("line", { x1: String(left), y1: String(baseY), x2: String(width - 8), y2: String(baseY), class: "base" }));
    var yMax = svg("text", { x: String(left - 6), y: String(top + 6), class: "axis", "text-anchor": "end" });
    yMax.textContent = String(peak);
    root.appendChild(yMax);
    var yZero = svg("text", { x: String(left - 6), y: String(baseY), class: "axis", "text-anchor": "end" });
    yZero.textContent = "0";
    root.appendChild(yZero);
    summary.weekly.forEach(function (count, i) {
      var barH = Math.round((count / peak) * plot);
      var x = left + i * step + 2;
      var isPeak = summary.peak > 0 && count === summary.peak;
      if (barH > 0) {
        root.appendChild(svg("rect", { x: String(x), y: String(baseY - barH), width: String(step - 4), height: String(barH), class: isPeak ? "bar-peak" : "bar-week" }));
      }
      if (n <= 12 || isPeak) {
        var label = svg("text", { x: String(x + (step - 4) / 2), y: String(baseY - barH - 4), class: "count" });
        label.textContent = String(count);
        root.appendChild(label);
      }
      if (n <= 12 || i % 4 === 0) {
        var wk = svg("text", { x: String(x + (step - 4) / 2), y: String(baseY + 16), class: "axis", "text-anchor": "middle" });
        wk.textContent = weekName(i + 1);
        root.appendChild(wk);
      }
      if (d.weekInfo && d.weekInfo[i] && d.weekInfo[i].reduced) {
        root.appendChild(svg("rect", { x: String(x), y: String(baseY + 24), width: String(step - 4), height: "12", fill: "url(#hatch)", stroke: "#8a93d6" }));
        var hol = svg("text", { x: String(x + (step - 4) / 2), y: String(baseY + 46), class: "axis", "text-anchor": "middle" });
        hol.textContent = "H";
        root.appendChild(hol);
      }
    });
    box.appendChild(root);
    $("chart-text").textContent =
      "Weekly headcount: " + summary.weekly.join(", ") + ". Peak " + summary.peak +
      (summary.peakWeeks.length ? " in " + weekList(summary.peakWeeks) : "") + ". Total assigned positions: " + summary.assigned + ".";
  }

  function renderRoleTable(d, summary) {
    var host = $("role-table");
    clear(host);
    if (!summary) {
      host.appendChild(h("p", "", "Fix the problems above to see headcount by role."));
      return;
    }
    var table = h("table");
    var caption = h("caption", "sr", "Weekly headcount by role. Peak weeks are marked.");
    table.appendChild(caption);
    var thead = h("thead");
    var head = h("tr");
    var corner = h("th", "", "Role");
    corner.scope = "col";
    head.appendChild(corner);
    for (var w = 0; w < d.weeks; w++) {
      var th = h("th", summary.peakWeeks.indexOf(w + 1) !== -1 ? "peak" : "", weekName(w + 1) + (summary.peakWeeks.indexOf(w + 1) !== -1 ? " peak" : ""));
      th.scope = "col";
      head.appendChild(th);
    }
    thead.appendChild(head);
    table.appendChild(thead);
    var tbody = h("tbody");
    Object.keys(summary.byRole).forEach(function (role) {
      var tr = h("tr");
      var rh = h("th", "", labelOf(d, role));
      rh.scope = "row";
      tr.appendChild(rh);
      summary.byRole[role].forEach(function (n) {
        tr.appendChild(h("td", "", String(n)));
      });
      tbody.appendChild(tr);
    });
    var total = h("tr");
    var th2 = h("th", "", "All roles");
    th2.scope = "row";
    total.appendChild(th2);
    summary.weekly.forEach(function (n, i) {
      total.appendChild(h("td", summary.peakWeeks.indexOf(i + 1) !== -1 ? "peak" : "", String(n)));
    });
    tbody.appendChild(total);
    table.appendChild(tbody);
    host.appendChild(table);
  }

  // ----- the grid -----
  function setCell(btn, id, week, value, reduced) {
    var valid = value === 0 || value === 1;
    btn.setAttribute("aria-pressed", value === 1 ? "true" : "false");
    btn.textContent = value === 1 ? "A" : valid ? "." : "?";
    var state = value === 1 ? "Assigned" : valid ? "Unassigned" : "invalid value, press to set Assigned";
    btn.setAttribute("aria-label", id + ", " + weekName(week) + (reduced ? ", reduced capacity" : "") + ": " + state);
  }
  function weekReduced(d, i) {
    return !!(d.weekInfo && d.weekInfo[i] && d.weekInfo[i].reduced);
  }
  function renderGrid() {
    var d = cur();
    var wrap = $("grid-wrap");
    clear(wrap);
    cells = [];
    var table = h("table", "grid");
    table.setAttribute("role", "grid");
    table.setAttribute("aria-label", "Staffing grid: one row per position, one column per week");
    var thead = h("thead");
    var headRow = h("tr");
    var corner = h("th", "", "Position");
    corner.scope = "col";
    headRow.appendChild(corner);
    for (var w = 0; w < d.weeks; w++) {
      var th = h("th", weekReduced(d, w) ? "reduced" : "", weekName(w + 1));
      th.scope = "col";
      if (weekReduced(d, w)) {
        th.appendChild(h("small", "", "H"));
        th.setAttribute("aria-label", "Week " + (w + 1) + ", reduced capacity");
      }
      headRow.appendChild(th);
    }
    thead.appendChild(headRow);
    table.appendChild(thead);
    var tbody = h("tbody");
    d.work.forEach(function (row, r) {
      var tr = h("tr");
      var th = h("th");
      th.scope = "row";
      var head = h("div", "rowhead");
      var names = h("div", "names");
      names.appendChild(h("span", "pid", row.id));
      names.appendChild(h("span", "role", labelOf(d, row.role)));
      head.appendChild(names);
      var remove = h("button", "small-button remove", "Remove");
      remove.type = "button";
      remove.setAttribute("aria-label", "Remove position " + row.id);
      remove.addEventListener("click", function () {
        removePosition(r);
      });
      head.appendChild(remove);
      th.appendChild(head);
      tr.appendChild(th);
      var line = [];
      for (var c = 0; c < d.weeks; c++) {
        var td = h("td", weekReduced(d, c) ? "reduced" : "");
        var btn = h("button", "cellbtn");
        btn.type = "button";
        btn.tabIndex = r === focusCell.r && c === focusCell.c ? 0 : -1;
        btn.setAttribute("data-r", String(r));
        btn.setAttribute("data-c", String(c));
        setCell(btn, row.id, c + 1, row.allocation[c], weekReduced(d, c));
        td.appendChild(btn);
        tr.appendChild(td);
        line.push(btn);
      }
      cells.push(line);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    table.addEventListener("click", function (event) {
      var btn = event.target.closest ? event.target.closest(".cellbtn") : null;
      if (btn) {
        toggle(Number(btn.getAttribute("data-r")), Number(btn.getAttribute("data-c")));
      }
    });
    table.addEventListener("keydown", onGridKey);
    wrap.appendChild(table);
  }
  function moveFocus(r, c, focus) {
    if (!cells.length) {
      return;
    }
    r = Math.max(0, Math.min(cells.length - 1, r));
    c = Math.max(0, Math.min(cells[0].length - 1, c));
    if (cells[focusCell.r] && cells[focusCell.r][focusCell.c]) {
      cells[focusCell.r][focusCell.c].tabIndex = -1;
    }
    focusCell = { r: r, c: c };
    var btn = cells[r][c];
    btn.tabIndex = 0;
    if (focus) {
      btn.focus();
    }
  }
  function onGridKey(event) {
    var btn = event.target.closest ? event.target.closest(".cellbtn") : null;
    if (!btn) {
      return;
    }
    var r = Number(btn.getAttribute("data-r"));
    var c = Number(btn.getAttribute("data-c"));
    var lastC = cells[0].length - 1;
    var moves = {
      ArrowRight: [r, c + 1],
      ArrowLeft: [r, c - 1],
      ArrowDown: [r + 1, c],
      ArrowUp: [r - 1, c],
      Home: [r, 0],
      End: [r, lastC]
    };
    if (moves[event.key]) {
      event.preventDefault();
      moveFocus(moves[event.key][0], moves[event.key][1], true);
    }
  }

  // ----- one position at a time (for phones) -----
  function fillSelect() {
    var d = cur();
    var select = $("pos-select");
    clear(select);
    d.work.forEach(function (row, i) {
      var option = h("option", "", row.id + " (" + labelOf(d, row.role) + ")");
      option.value = String(i);
      select.appendChild(option);
    });
    currentPos = Math.max(0, Math.min(currentPos, d.work.length - 1));
    select.value = String(currentPos);
  }
  function renderOne() {
    var d = cur();
    var list = $("weeks-list");
    clear(list);
    var row = d.work[currentPos];
    $("pos-remove").disabled = !row;
    if (!row) {
      return;
    }
    for (var c = 0; c < d.weeks; c++) {
      var li = h("li");
      var btn = h("button", "weekbtn" + (weekReduced(d, c) ? " reduced" : ""));
      btn.type = "button";
      btn.setAttribute("data-c", String(c));
      var value = row.allocation[c];
      var valid = value === 0 || value === 1;
      btn.setAttribute("aria-pressed", value === 1 ? "true" : "false");
      btn.textContent = weekName(c + 1) + (weekReduced(d, c) ? " (H)" : "") + ": ";
      btn.appendChild(h("small", "", value === 1 ? "Assigned" : valid ? "Unassigned" : "Invalid, press to assign"));
      btn.addEventListener("click", function (event) {
        var col = Number(event.currentTarget.getAttribute("data-c"));
        toggle(currentPos, col);
      });
      li.appendChild(btn);
      list.appendChild(li);
    }
  }
  function updateOneButton(c) {
    var d = cur();
    var btn = $("weeks-list").querySelectorAll(".weekbtn")[c];
    if (!btn) {
      return;
    }
    var value = d.work[currentPos].allocation[c];
    var valid = value === 0 || value === 1;
    btn.setAttribute("aria-pressed", value === 1 ? "true" : "false");
    btn.textContent = weekName(c + 1) + (weekReduced(d, c) ? " (H)" : "") + ": ";
    btn.appendChild(h("small", "", value === 1 ? "Assigned" : valid ? "Unassigned" : "Invalid, press to assign"));
  }

  // ----- marking problems -----
  function markProblems(d, violations) {
    Array.prototype.forEach.call(document.querySelectorAll(".bad"), function (node) {
      if (node.classList.contains("cellbtn") || node.classList.contains("weekbtn") || node.tagName === "TR") {
        node.classList.remove("bad");
      }
    });
    var index = {};
    d.work.forEach(function (row, i) {
      if (index[row.id] === undefined) {
        index[row.id] = i;
      }
    });
    violations.forEach(function (v) {
      v.positions.forEach(function (id) {
        var r = index[id];
        if (r === undefined) {
          return;
        }
        if (cells[r]) {
          cells[r][0].closest("tr").classList.add("bad");
          if (v.week && cells[r][v.week - 1]) {
            cells[r][v.week - 1].classList.add("bad");
          }
        }
        if (r === currentPos && v.week) {
          var weekButtons = $("weeks-list").querySelectorAll(".weekbtn");
          if (weekButtons[v.week - 1]) {
            weekButtons[v.week - 1].classList.add("bad");
          }
        }
      });
    });
  }

  // ----- actions -----
  function refresh() {
    var d = cur();
    var violations = Core.validatePlan(d.work, d.weeks);
    var summary = violations.length ? null : Core.summarise(d.work, d.weeks);
    var edited = isEdited(d);
    renderResult(d, violations, summary, edited);
    renderChart(d, summary);
    renderRoleTable(d, summary);
    renderEditSummary(d);
    markProblems(d, violations);
  }
  function renderEditor() {
    var d = cur();
    fillSelect();
    var roles = [];
    d.work.forEach(function (r) {
      if (roles.indexOf(r.role) === -1) {
        roles.push(r.role);
      }
    });
    Object.keys(d.roleLabels).forEach(function (r) {
      if (roles.indexOf(r) === -1) {
        roles.push(r);
      }
    });
    var select = $("new-role");
    clear(select);
    roles.forEach(function (r) {
      var option = h("option", "", labelOf(d, r));
      option.value = r;
      select.appendChild(option);
    });
    focusCell = { r: Math.min(focusCell.r, Math.max(d.work.length - 1, 0)), c: Math.min(focusCell.c, Math.max(d.weeks - 1, 0)) };
    renderGrid();
    renderOne();
    refresh();
  }
  function toggle(r, c) {
    var d = cur();
    var row = d.work[r];
    if (!row) {
      return;
    }
    row.allocation[c] = row.allocation[c] === 1 ? 0 : 1;
    if (cells[r] && cells[r][c]) {
      setCell(cells[r][c], row.id, c + 1, row.allocation[c], weekReduced(d, c));
    }
    if (r === currentPos) {
      updateOneButton(c);
    }
    refresh();
  }
  function removePosition(r) {
    var d = cur();
    d.work.splice(r, 1);
    renderEditor();
  }
  function goTo(v) {
    var d = cur();
    var id = v.positions[0];
    var r = -1;
    d.work.forEach(function (row, i) {
      if (r === -1 && row.id === id) {
        r = i;
      }
    });
    if (r === -1) {
      return;
    }
    var c = v.week ? v.week - 1 : 0;
    if (view === "grid") {
      moveFocus(r, c, true);
      cells[r][c].scrollIntoView({ block: "nearest", inline: "nearest" });
    } else {
      currentPos = r;
      $("pos-select").value = String(r);
      renderOne();
      markProblems(d, Core.validatePlan(d.work, d.weeks));
      var buttons = $("weeks-list").querySelectorAll(".weekbtn");
      if (buttons[c]) {
        buttons[c].focus();
      }
    }
  }
  function setView(next) {
    view = next;
    $("grid-view").hidden = view !== "grid";
    $("one-view").hidden = view !== "one";
    $("view-grid").checked = view === "grid";
    $("view-one").checked = view === "one";
  }
  function setDataset(next) {
    if (!datasets[next]) {
      return;
    }
    key = next;
    $("dataset").value = next;
    currentPos = 0;
    focusCell = { r: 0, c: 0 };
    renderEditor();
  }

  function addPosition(event) {
    event.preventDefault();
    var d = cur();
    var id = $("new-id").value.trim();
    var note = $("text-note");
    if (id === "") {
      $("verdict").textContent = "Type a position ID first, such as MIG-ENG-09.";
      $("verdict").className = "verdict bad";
      return;
    }
    var allocation = [];
    for (var i = 0; i < d.weeks; i++) {
      allocation.push(0);
    }
    d.work.push({ id: id, role: $("new-role").value, allocation: allocation });
    $("new-id").value = "";
    currentPos = d.work.length - 1;
    note.textContent = "";
    renderEditor();
    var added = cells[d.work.length - 1];
    if (added) {
      moveFocus(d.work.length - 1, 0, false);
    }
  }
  function fillText() {
    var d = cur();
    $("text-area").value = d.work
      .map(function (r) {
        return [r.id, r.role].concat(
          r.allocation.map(function (v) {
            return v === null || v === undefined ? "" : String(v);
          })
        ).join(",");
      })
      .join("\n");
    $("text-note").textContent = "Copied. Change the values, then press Check this text.";
  }
  function applyText() {
    var d = cur();
    var parsed = Core.parseText($("text-area").value);
    var note = $("text-note");
    if (parsed.unreadable.length) {
      note.textContent = "Line " + parsed.unreadable.join(", ") + " could not be read. Use ID,Role,0,1,1,0 on each line. Nothing was changed.";
      return;
    }
    if (!parsed.rows.length) {
      note.textContent = "There is nothing to check. Add at least one line.";
      return;
    }
    d.work = copyRows(parsed.rows);
    currentPos = 0;
    focusCell = { r: 0, c: 0 };
    note.textContent = "Checked " + parsed.rows.length + " positions. See the result and any problems above.";
    renderEditor();
  }

  function showRecovery(text) {
    $("recovery").hidden = false;
    $("recovery-text").textContent = text;
  }

  // ----- start -----
  function start() {
    $("dataset").addEventListener("change", function (e) {
      setDataset(e.target.value);
    });
    $("reset").addEventListener("click", function () {
      var d = cur();
      d.work = copyRows(d.base);
      currentPos = 0;
      focusCell = { r: 0, c: 0 };
      renderEditor();
      $("text-note").textContent = "";
    });
    $("view-grid").addEventListener("change", function () {
      setView("grid");
    });
    $("view-one").addEventListener("change", function () {
      setView("one");
      renderOne();
      refresh();
    });
    $("pos-select").addEventListener("change", function (e) {
      currentPos = Number(e.target.value);
      renderOne();
      refresh();
    });
    $("pos-prev").addEventListener("click", function () {
      var count = cur().work.length;
      currentPos = (currentPos + count - 1) % Math.max(count, 1);
      $("pos-select").value = String(currentPos);
      renderOne();
      refresh();
    });
    $("pos-next").addEventListener("click", function () {
      var count = cur().work.length;
      currentPos = (currentPos + 1) % Math.max(count, 1);
      $("pos-select").value = String(currentPos);
      renderOne();
      refresh();
    });
    $("pos-remove").addEventListener("click", function () {
      removePosition(currentPos);
    });
    $("add-form").addEventListener("submit", addPosition);
    $("fill-text").addEventListener("click", fillText);
    $("apply-text").addEventListener("click", applyText);
    $("reload").addEventListener("click", function () {
      window.location.reload();
    });
    $("use-practice").addEventListener("click", function () {
      $("recovery").hidden = true;
      setDataset("practice");
    });

    var narrow = window.matchMedia && window.matchMedia("(max-width: 48rem)").matches;
    setView(narrow ? "one" : "grid");

    var caseLoad = getJson("data/case.json")
      .then(function (data) {
        datasets.published = buildPublished(data);
      })
      .catch(function (error) {
        boot.caseError = error && error.message ? error.message : "unknown error";
      });
    var casesLoad = getJson("data/staffing-cases.json").catch(function () {
      return null;
    });
    Promise.all([caseLoad, casesLoad]).then(function (results) {
      datasets.practice = buildPractice(results[1]);
      var published = $("dataset").querySelector('option[value="published"]');
      if (!datasets.published) {
        published.disabled = true;
        showRecovery("The published scenario could not be loaded (" + boot.caseError + "). You can reload, or use the practice example.");
        setDataset("practice");
        return;
      }
      setDataset("published");
      var hash = decodeURIComponent((window.location.hash || "").replace(/^#/, ""));
      if (hash) {
        var d = cur();
        for (var i = 0; i < d.work.length; i++) {
          if (d.work[i].id === hash) {
            currentPos = i;
            $("pos-select").value = String(i);
            renderOne();
            moveFocus(i, 0, false);
            cells[i][0].closest("tr").setAttribute("aria-current", "true");
            cells[i][0].scrollIntoView({ block: "center", inline: "nearest" });
            break;
          }
        }
      }
    });
  }

  if (!Core) {
    $("verdict").textContent = "The staffing rules could not be loaded. Reload the page.";
  } else {
    start();
  }
})();
