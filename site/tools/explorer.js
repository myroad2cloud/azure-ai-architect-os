/* RFP-to-Estimate Explorer. Synthetic data only.
 * Reads one same-origin file (data/case.json). Makes no other request. Nothing is stored.
 * Text is always set with textContent, never as markup. The links between steps are curated demo links.
 */
(function () {
  "use strict";

  var FIXTURE_VERSION = 1;
  var data = null;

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
  function byId(list, id) {
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) {
        return list[i];
      }
    }
    return null;
  }
  function fmt(n) {
    return Number(n).toLocaleString("en-GB", { maximumFractionDigits: 0 });
  }
  function words(s) {
    return String(s).replace(/-/g, " ");
  }

  function showError(text) {
    $("recovery-text").textContent = text;
    $("recovery").hidden = false;
    $("verdict").textContent = "The sample case could not be shown.";
    $("verdict").className = "verdict bad";
  }

  function validData(d) {
    return d && d.kind === "case-data" && d.fixture_version === FIXTURE_VERSION && Array.isArray(d.requirements) && d.requirements.length > 0;
  }

  function tile(parent, label, value, hint) {
    var li = h("li", "tile");
    li.appendChild(h("span", "label", label));
    li.appendChild(h("span", "value small", value));
    if (hint) {
      li.appendChild(h("span", "hint", hint));
    }
    parent.appendChild(li);
  }

  function step(chain, title, gapText) {
    var li = h("li", gapText ? "gap" : "");
    li.appendChild(h("h3", null, title));
    chain.appendChild(li);
    if (gapText) {
      li.appendChild(h("p", null, gapText));
    }
    return li;
  }

  function renderSummary(req) {
    var tiles = $("summary-tiles");
    clear(tiles);
    tile(tiles, "Requirement", req.id, words(req.trace_status) + " in this demo");
    tile(tiles, "Gate", req.gate || "None recorded", req.gate ? byId(data.gates, req.gate).owner : "No gate covers it");
    tile(tiles, "Whole plan", data.headline.positions + " positions", "Peak " + data.headline.peak_team + ", " + data.headline.weeks + " weeks");
  }

  function renderChain(req) {
    var chain = $("chain");
    clear(chain);

    var s1 = step(chain, "Requirement and source");
    s1.appendChild(h("p", null, req.text));
    s1.appendChild(h("p", "src-note", "Source: " + req.source + ". " + (req.mandatory ? "Mandatory." : "Not mandatory.") + " Review status: " + words(req.review_status) + "."));

    var dec = req.decision ? byId(data.decisions, req.decision) : null;
    if (dec) {
      var s2 = step(chain, "Architecture decision");
      s2.appendChild(h("p", null, dec.id + ": " + dec.point + ". " + dec.option + "."));
      s2.appendChild(h("p", null, dec.summary));
      s2.appendChild(h("p", "src-note", "State: " + words(dec.state) + "."));
      if (dec.controls && dec.controls.length) {
        var ul = h("ul");
        dec.controls.forEach(function (c) {
          ul.appendChild(h("li", null, c));
        });
        s2.appendChild(ul);
      }
    } else {
      step(chain, "Architecture decision", "No decision is recorded for " + req.id + (req.open_decision ? ". Open: " + req.open_decision : "") + ".");
    }

    var gate = req.gate ? byId(data.gates, req.gate) : null;
    if (gate) {
      var s3 = step(chain, "Gate and owner");
      s3.appendChild(h("p", null, gate.id + ": " + gate.name + ". Owner: " + gate.owner + "."));
      var gl = h("ul");
      gate.exit.forEach(function (e) {
        gl.appendChild(h("li", null, e));
      });
      s3.appendChild(gl);
    } else {
      step(chain, "Gate and owner", "No gate is recorded for " + req.id + ".");
    }

    var wps = req.work_packages.map(function (id) {
      return byId(data.work_packages, id);
    }).filter(Boolean);
    if (wps.length) {
      var s4 = step(chain, "Work package");
      wps.forEach(function (wp) {
        s4.appendChild(h("p", null, wp.id + ": " + wp.description + " (" + wp.phase + "). Deliverable: " + wp.deliverable + "."));
        s4.appendChild(h("p", "src-note", "Acceptance: " + wp.acceptance + "."));
      });
    } else {
      step(chain, "Work package", "No work package is recorded for " + req.id + ".");
    }

    if (wps.length) {
      var s5 = step(chain, "Staffing");
      wps.forEach(function (wp) {
        s5.appendChild(h("p", null, wp.id + ": " + wp.role + ", weeks " + wp.first_week + " to " + wp.last_week + " (" + wp.start + " to " + wp.end + ")."));
        s5.appendChild(h("p", "src-note", "Positions: " + wp.positions.join(", ") + "."));
      });
      var link = h("a", "more", "Check these positions in the Resource Loading Checker");
      link.href = "checker.html";
      var lp = h("p");
      lp.appendChild(link);
      s5.appendChild(lp);

      var s6 = step(chain, "Estimate line");
      var total = 0;
      wps.forEach(function (wp) {
        total += wp.hours;
        s6.appendChild(h("p", null, wp.id + ": " + fmt(wp.hours) + " hours, " + Math.round(wp.share_of_effort * 1000) / 10 + "% of all effort."));
      });
      s6.appendChild(h("p", "src-note", "Together " + fmt(total) + " hours. Money per work package is not published."));
    } else {
      step(chain, "Staffing", "No positions are recorded for " + req.id + " because it has no work package.");
      step(chain, "Estimate line", "No estimate line is recorded for " + req.id + ".");
    }

    var s7 = step(chain, "Artifact");
    s7.appendChild(h("p", null, "Sample outputs from this snapshot: " + data.artifact_kinds.join(", ") + "."));
    s7.appendChild(h("p", "src-note", "Draft files, not approved for issue. Which output mentions which requirement is not recorded."));
    if (req.claims && req.claims.length) {
      req.claims.forEach(function (cid) {
        var a = h("a", "more", "Related claim " + cid + " in the Claim Review Demo");
        a.href = "claims.html#" + cid;
        var p = h("p");
        p.appendChild(a);
        s7.appendChild(p);
      });
    }

    if (req.missing && req.missing.length) {
      $("verdict").className = "verdict bad";
      $("verdict").textContent = "Missing link for " + req.id + ": no " + req.missing.join(", no ") + " is recorded. " + (req.note || "");
    } else if (req.trace_status === "partial") {
      $("verdict").className = "verdict";
      $("verdict").textContent = req.id + " is only partly traced in this demo. Steps with no record are shown as gaps. " + (req.note || "");
    } else {
      $("verdict").className = "verdict ok";
      $("verdict").textContent = req.id + " is traced from requirement to estimate line.";
    }
  }

  function renderScenarios() {
    var wrap = $("scenario-table");
    clear(wrap);
    var table = h("table");
    var thead = h("thead");
    var hr = h("tr");
    ["Scenario", "Changed input", "Method", "Solver status", "Run settings", "Total cost"].forEach(function (t) {
      hr.appendChild(h("th", null, t));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = h("tbody");
    data.scenarios.forEach(function (s) {
      var tr = h("tr");
      tr.appendChild(h("th", null, s.id));
      tr.appendChild(h("td", "wide", s.changed_input));
      tr.appendChild(h("td", null, s.method));
      tr.appendChild(h("td", "wide", s.status_label));
      var run = s.run ? s.run.solver + ", seed " + s.run.seed + ", " + s.run.deterministic_time_per_stage + " s per stage" : "not recorded";
      tr.appendChild(h("td", "wide", run));
      tr.appendChild(h("td", null, fmt(s.total_cost) + " " + s.currency));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
  }

  function select(id, update) {
    var req = byId(data.requirements, id) || data.requirements[0];
    $("req-select").value = req.id;
    renderSummary(req);
    renderChain(req);
    if (update && window.history && history.replaceState) {
      history.replaceState(null, "", "#" + req.id);
    }
  }

  function start() {
    $("recovery").hidden = true;
    fetch("data/case.json", { credentials: "omit", cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) {
          throw new Error("status " + r.status);
        }
        return r.json();
      })
      .then(function (d) {
        if (!validData(d)) {
          showError("The sample data is not a version this page can read.");
          return;
        }
        data = d;
        $("chip-snapshot").textContent = "Snapshot " + d.source.snapshot_id + ", canonical v" + d.source.canonical_version;
        var sel = $("req-select");
        clear(sel);
        d.requirements.forEach(function (r) {
          var o = h("option", null, r.id + " " + r.text.slice(0, 70) + (r.text.length > 70 ? "..." : "") + " (" + words(r.trace_status) + ")");
          o.value = r.id;
          sel.appendChild(o);
        });
        var wanted = (location.hash || "").replace("#", "");
        select(byId(d.requirements, wanted) ? wanted : "REQ-007", false);
        renderScenarios();
      })
      .catch(function () {
        showError("The sample data could not be loaded.");
      });
  }

  $("req-select").addEventListener("change", function () {
    select(this.value, true);
  });
  $("reload").addEventListener("click", start);
  start();
})();
