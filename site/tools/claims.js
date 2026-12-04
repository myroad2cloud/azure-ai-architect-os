/* Azure Claim Review Demo. Synthetic data only.
 * Reads one same-origin file (data/claims.json). Makes no other request and runs no lookup.
 * Text is always set with textContent, never as markup. Nothing is stored.
 */
(function () {
  "use strict";

  var FIXTURE_VERSION = 1;
  var data = null;
  var selected = 0;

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
  function badgeClass(verdict) {
    if (verdict === "Contradicted") {
      return "badge contradicted";
    }
    if (verdict === "Unverified") {
      return "badge unverified";
    }
    return "badge verified";
  }
  function isLearn(url) {
    return typeof url === "string" && url.indexOf("https://learn.microsoft.com/") === 0;
  }

  function showError(text) {
    $("recovery-text").textContent = text;
    $("recovery").hidden = false;
    $("verdict").textContent = "The claims could not be shown.";
    $("verdict").className = "verdict bad";
  }

  function validData(d) {
    return d && d.kind === "claims-data" && d.fixture_version === FIXTURE_VERSION && Array.isArray(d.claims) && d.claims.length > 0;
  }

  function renderTiles() {
    var counts = {};
    data.claims.forEach(function (c) {
      counts[c.verdict] = (counts[c.verdict] || 0) + 1;
    });
    var tiles = $("claim-tiles");
    clear(tiles);
    var total = h("li", "tile");
    total.appendChild(h("span", "label", "Claims reviewed"));
    total.appendChild(h("span", "value", String(data.claims.length)));
    tiles.appendChild(total);
    Object.keys(counts).forEach(function (verdict) {
      var li = h("li", "tile");
      li.appendChild(h("span", "label", verdict));
      li.appendChild(h("span", "value", String(counts[verdict])));
      tiles.appendChild(li);
    });
    var unverified = counts.Unverified || 0;
    $("verdict").className = "verdict";
    $("verdict").textContent =
      data.claims.length + " claims reviewed. " + (unverified ? unverified + " still unverified, with no source fetched." : "Every claim has a fetched source.");
    $("chip-snapshot").textContent = "Snapshot " + data.source.snapshot_id;
  }

  function renderList() {
    var list = $("claim-list");
    clear(list);
    data.claims.forEach(function (c, i) {
      var li = h("li");
      var b = h("button");
      b.type = "button";
      b.appendChild(h("span", "cid", c.id));
      b.appendChild(h("span", "cv", c.verdict + ": " + c.original));
      if (i === selected) {
        b.setAttribute("aria-current", "true");
      }
      b.addEventListener("click", function () {
        select(i, true);
      });
      li.appendChild(b);
      list.appendChild(li);
    });
  }

  function section(parent, title) {
    parent.appendChild(h("h3", null, title));
  }

  function renderDetail(focus) {
    var c = data.claims[selected];
    var box = $("claim-detail");
    clear(box);
    var back = h("a", "back-link", "Back to list");
    back.href = "#claim-list";
    box.appendChild(back);

    section(box, c.id + ": " + c.verdict);
    var p = h("p");
    p.appendChild(h("span", badgeClass(c.verdict), c.verdict));
    box.appendChild(p);
    box.appendChild(h("p", null, "Where it appeared: " + c.locator + "."));

    section(box, "Original wording");
    box.appendChild(h("blockquote", null, c.original));

    if (c.conditions) {
      section(box, "Conditions that go with this verdict");
      box.appendChild(h("p", null, c.conditions));
    }
    if (c.proposed_wording) {
      section(box, "Proposed wording (draft)");
      box.appendChild(h("blockquote", null, c.proposed_wording));
    }
    if (c.open_question) {
      section(box, "Still open");
      box.appendChild(h("p", null, c.open_question));
      box.appendChild(h("p", null, "No proposed wording is shown, because nothing supports one yet."));
    }

    section(box, "Applies to");
    var dl = h("dl");
    Object.keys(c.applicability).forEach(function (k) {
      dl.appendChild(h("dt", null, k.replace(/_/g, " ")));
      dl.appendChild(h("dd", null, c.applicability[k]));
    });
    box.appendChild(dl);

    section(box, "Microsoft Learn evidence");
    if (!c.evidence.length) {
      box.appendChild(h("p", null, "No source was fetched. The verdict stays Unverified."));
    }
    c.evidence.forEach(function (e) {
      var src = h("div", "src");
      src.appendChild(h("p", null, e.title + (e.section ? " (section: " + e.section + ")" : "")));
      if (isLearn(e.url)) {
        var a = h("a", null, e.url);
        a.href = e.url;
        a.rel = "noopener noreferrer";
        var line = h("p");
        line.appendChild(a);
        src.appendChild(line);
      }
      src.appendChild(h("p", null, "Fetched " + (e.retrieved_at || "date not recorded") + (e.fetched ? "." : ". Not fetched.")));
      if (e.extract) {
        src.appendChild(h("p", null, "Extract: " + e.extract));
      }
      box.appendChild(src);
    });

    section(box, "Where it matters");
    var out = (c.affects.outputs || []).join(", ") || "none recorded";
    box.appendChild(h("p", null, "Outputs: " + out + "."));
    var dec = (c.affects.decisions || []).join(", ");
    box.appendChild(h("p", null, "Decisions: " + (dec || "no link recorded") + "."));
    box.appendChild(h("p", null, "Review: " + c.review + "."));

    if (focus) {
      box.focus();
    }
  }

  function select(i, focus) {
    selected = i;
    renderList();
    renderDetail(focus);
    if (window.history && history.replaceState) {
      history.replaceState(null, "", "#" + data.claims[i].id);
    }
  }

  function start() {
    $("recovery").hidden = true;
    fetch("data/claims.json", { credentials: "omit", cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) {
          throw new Error("status " + r.status);
        }
        return r.json();
      })
      .then(function (d) {
        if (!validData(d)) {
          showError("The claims file is not a version this page can read.");
          return;
        }
        data = d;
        var wanted = (location.hash || "").replace("#", "");
        data.claims.forEach(function (c, i) {
          if (c.id === wanted) {
            selected = i;
          }
        });
        renderTiles();
        renderList();
        renderDetail(false);
      })
      .catch(function () {
        showError("The sample claims could not be loaded.");
      });
  }

  $("reload").addEventListener("click", start);
  start();
})();
