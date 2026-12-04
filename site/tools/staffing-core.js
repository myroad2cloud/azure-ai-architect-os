/* Staffing rules for the Resource Loading Checker. Synthetic data only.
 *
 * This mirrors the rules of the Python validator (engines/staffing/rules.py) that the browser can verify:
 * position identity, one row per position, a value in every week, whole numbers 0 or 1, one continuous block,
 * and the split rule (same role with blocks that never overlap). It does NOT decide whether a delivery schedule
 * is feasible: capacity, dependencies and change windows are checked by the Python solver and validator.
 *
 * Shared test cases: fixtures/hub/staffing-cases.json. Python and this file must both agree with them.
 * No network access, no DOM access, no storage.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.StaffingCore = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var POSITION_ID = /^[A-Z]+(-[A-Z]+)*-[0-9]{2,3}$/;

  function isMissing(value) {
    return value === null || value === undefined || value === "";
  }

  // Row-level checks, in the same order as the Python validator. One violation per bad value.
  function validateRow(row, slotCount) {
    var id = row.id;
    var allocation = row.allocation;
    if (!Array.isArray(allocation) || allocation.length !== slotCount) {
      var length = Array.isArray(allocation) ? allocation.length : 0;
      return [{ code: "WRONG_LENGTH", positions: [id], week: null, detail: length + " values for " + slotCount + " weeks" }];
    }
    var found = [];
    for (var i = 0; i < allocation.length; i++) {
      var value = allocation[i];
      if (isMissing(value)) {
        found.push({ code: "MISSING_VALUE", positions: [id], week: i + 1, detail: "week " + (i + 1) });
      } else if (typeof value !== "number" || !Number.isInteger(value)) {
        found.push({ code: "NOT_INTEGER", positions: [id], week: i + 1, detail: "week " + (i + 1) });
      } else if (value !== 0 && value !== 1) {
        found.push({ code: "NOT_BINARY", positions: [id], week: i + 1, detail: "week " + (i + 1) + ": " + value });
      }
    }
    if (found.length) {
      return found;
    }
    var first = allocation.indexOf(1);
    var last = allocation.lastIndexOf(1);
    if (first !== -1) {
      for (var j = first; j <= last; j++) {
        if (allocation[j] !== 1) {
          return [{ code: "INTERMITTENT", positions: [id], week: j + 1, detail: "gap in week " + (j + 1) }];
        }
      }
    }
    return [];
  }

  function blockOf(allocation) {
    var first = allocation.indexOf(1);
    return first === -1 ? null : [first, allocation.lastIndexOf(1)];
  }

  // Whole-plan checks: identity, duplicates, rows, then the split rule on the rows that are otherwise valid.
  function validatePlan(rows, slotCount) {
    var found = [];
    var seen = Object.create(null);
    var valid = [];
    rows.forEach(function (row) {
      var id = row.id;
      if (typeof id !== "string" || !POSITION_ID.test(id)) {
        found.push({ code: "BAD_ID", positions: [String(id)], week: null, detail: "expected an ID such as MIG-ENG-01" });
      }
      if (seen[id]) {
        found.push({ code: "DUPLICATE_ID", positions: [id], week: null, detail: "each position needs exactly one row" });
      }
      seen[id] = true;
      var problems = validateRow(row, slotCount);
      found = found.concat(problems);
      if (!problems.length) {
        valid.push(row);
      }
    });
    for (var a = 0; a < valid.length; a++) {
      for (var b = a + 1; b < valid.length; b++) {
        if (valid[a].role !== valid[b].role) {
          continue;
        }
        var left = blockOf(valid[a].allocation);
        var right = blockOf(valid[b].allocation);
        if (!left || !right) {
          continue;
        }
        if (left[1] < right[0] || right[1] < left[0]) {
          found.push({
            code: "SPLIT_ACROSS_POSITIONS",
            positions: [valid[a].id, valid[b].id].sort(),
            week: null,
            detail: "same role with non-overlapping blocks"
          });
        }
      }
    }
    return found;
  }

  // Counts. Only call this on a plan with no violations: an invalid plan has no valid result to show.
  function summarise(rows, slotCount) {
    var weekly = [];
    var byRole = {};
    var assigned = 0;
    for (var w = 0; w < slotCount; w++) {
      weekly.push(0);
    }
    rows.forEach(function (row) {
      if (!byRole[row.role]) {
        byRole[row.role] = [];
        for (var k = 0; k < slotCount; k++) {
          byRole[row.role].push(0);
        }
      }
      var any = false;
      for (var i = 0; i < slotCount; i++) {
        if (row.allocation[i] === 1) {
          weekly[i] += 1;
          byRole[row.role][i] += 1;
          any = true;
        }
      }
      if (any) {
        assigned += 1;
      }
    });
    var peak = weekly.reduce(function (m, n) {
      return n > m ? n : m;
    }, 0);
    var peakWeeks = [];
    if (peak > 0) {
      weekly.forEach(function (n, i) {
        if (n === peak) {
          peakWeeks.push(i + 1);
        }
      });
    }
    return { weekly: weekly, peak: peak, peakWeeks: peakWeeks, assigned: assigned, byRole: byRole };
  }

  // Plain-language message that names the position and the week.
  function message(violation, roleOf, labelOf) {
    var ids = violation.positions;
    var who = function (id) {
      var role = roleOf[id];
      return (role ? labelOf(role) + " " : "") + id;
    };
    var week = violation.week === null ? "" : "W" + violation.week;
    switch (violation.code) {
      case "INTERMITTENT":
        return who(ids[0]) + " has an assignment gap in " + week + ". A position must have one continuous staffing block.";
      case "NOT_INTEGER":
        return who(ids[0]) + " has a value in " + week + " that is not a whole number. Use Assigned or Unassigned.";
      case "NOT_BINARY":
        return who(ids[0]) + " has a value in " + week + " that is not 0 or 1. Use Assigned or Unassigned.";
      case "MISSING_VALUE":
        return who(ids[0]) + " has no value in " + week + ". Every week needs Assigned or Unassigned.";
      case "WRONG_LENGTH":
        return who(ids[0]) + " has the wrong number of weeks. Every position needs a value for every week.";
      case "DUPLICATE_ID":
        return "Position ID " + ids[0] + " is used more than once. Each position needs exactly one row.";
      case "BAD_ID":
        return ids[0] + " is not a valid position ID. Use capital letters and a number, such as MIG-ENG-01.";
      case "SPLIT_ACROSS_POSITIONS":
        return (
          who(ids[0]) + " and " + ids[1] + " are the same role with blocks that never overlap. A role cannot be split across positions."
        );
      default:
        return ids.join(", ") + ": " + violation.code;
    }
  }

  // Turn one text token into a value without hiding a bad value: "0.5" and "1.0" stay text so they are rejected.
  function tokenValue(token) {
    var t = token.trim();
    if (t === "") {
      return "";
    }
    if (/^-?[0-9]+$/.test(t)) {
      return Number(t);
    }
    return t;
  }

  // "ID,Role,0,1,1,..." per line. Returns rows plus lines that could not be read at all.
  function parseText(text) {
    var rows = [];
    var unreadable = [];
    text.split(/\r?\n/).forEach(function (line, index) {
      if (line.trim() === "") {
        return;
      }
      var parts = line.split(",");
      if (parts.length < 3 || parts[0].trim() === "" || parts[1].trim() === "") {
        unreadable.push(index + 1);
        return;
      }
      rows.push({ id: parts[0].trim(), role: parts[1].trim(), allocation: parts.slice(2).map(tokenValue) });
    });
    return { rows: rows, unreadable: unreadable };
  }

  return {
    POSITION_ID: POSITION_ID,
    validateRow: validateRow,
    validatePlan: validatePlan,
    summarise: summarise,
    message: message,
    parseText: parseText
  };
});
