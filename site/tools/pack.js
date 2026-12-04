/* Sample bid pack page. Synthetic data only.
 * Reads one same-origin file (pack/pack.json) and links to files next to it. Makes no other request. Nothing is stored.
 * Text is always set with textContent, never as markup.
 */
(function () {
  "use strict";

  var PACK_VERSION = 1;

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
  function size(bytes) {
    return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB";
  }
  function safeName(name) {
    return /^[A-Za-z0-9._-]+$/.test(name);
  }

  function showError(text) {
    $("recovery-text").textContent = text;
    $("recovery").hidden = false;
    $("verdict").textContent = "The file list could not be shown.";
    $("verdict").className = "verdict bad";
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

  function row(tbody, f) {
    var tr = h("tr");
    tr.appendChild(h("th", null, f.title));
    tr.appendChild(h("td", "wide", f.what));
    tr.appendChild(h("td", null, f.format));
    tr.appendChild(h("td", null, size(f.size)));
    tr.appendChild(h("td", null, "SHA-256 " + f.sha256.slice(0, 12)));
    var td = h("td");
    if (safeName(f.name)) {
      var a = h("a", "small-button primary", "Download");
      a.href = "pack/" + f.name;
      a.setAttribute("download", "");
      a.setAttribute("aria-label", "Download " + f.title + " (" + f.name + ")");
      td.appendChild(a);
    } else {
      td.textContent = "Withheld: unsafe file name";
    }
    tr.appendChild(td);
    tbody.appendChild(tr);
  }

  function render(d) {
    $("chip-snapshot").textContent = "Snapshot " + d.snapshot;
    $("chip-status").textContent = d.status;
    $("office-note").textContent = d.office_note;

    var tiles = $("pack-tiles");
    clear(tiles);
    tile(tiles, "Files", String(d.files.length), "Plus one ZIP of all of them");
    tile(tiles, "Snapshot", d.snapshot, "SHA-256 " + d.snapshot_sha256.slice(0, 12));
    tile(tiles, "Approval", "None", "Draft, not approved for issue");

    var table = h("table");
    var thead = h("thead");
    var hr = h("tr");
    ["File", "What it shows", "Format", "Size", "Fingerprint", "Get it"].forEach(function (t) {
      hr.appendChild(h("th", null, t));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = h("tbody");
    d.files.forEach(function (f) {
      row(tbody, f);
    });
    row(tbody, {
      title: "Complete pack",
      what: d.zip.what,
      format: "ZIP",
      size: d.zip.size,
      sha256: d.zip.sha256,
      name: d.zip.name
    });
    table.appendChild(tbody);
    clear($("file-table"));
    $("file-table").appendChild(table);

    $("withheld").textContent = d.withheld.length
      ? "Withheld by a release check: " + d.withheld.join("; ") + ". The other files are unaffected."
      : "No file was withheld. Every file passed the release check.";

    var checks = $("check-list");
    clear(checks);
    d.checks.forEach(function (c) {
      checks.appendChild(h("li", null, c));
    });
    var blockers = $("blockers");
    clear(blockers);
    d.issue_blockers.forEach(function (b) {
      blockers.appendChild(h("li", null, b));
    });

    $("verdict").className = "verdict ok";
    $("verdict").textContent = d.files.length + " files and one ZIP, all from " + d.snapshot + ". Draft, not approved.";
  }

  function start() {
    $("recovery").hidden = true;
    fetch("pack/pack.json", { credentials: "omit", cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) {
          throw new Error("status " + r.status);
        }
        return r.json();
      })
      .then(function (d) {
        if (!d || d.kind !== "pack-data" || d.pack_version !== PACK_VERSION || !Array.isArray(d.files)) {
          showError("The file list is not a version this page can read.");
          return;
        }
        render(d);
      })
      .catch(function () {
        showError("The file list could not be loaded.");
      });
  }

  $("reload").addEventListener("click", start);
  start();
})();
