/**
 * Internal Ops Summary & Ops MCP renderer (textContent ONLY — zero innerHTML).
 */
(function (global) {
  "use strict";

  function addLine(parent, label, value) {
    var p = document.createElement("p");
    var strong = document.createElement("strong");
    strong.textContent = label + ": ";
    p.appendChild(strong);
    p.appendChild(document.createTextNode(String(value)));
    parent.appendChild(p);
  }

  function getOpsToken() {
    var el = document.getElementById("ops-token-input");
    return (el && el.value.trim()) || "";
  }

  function loadOpsSummary(getToken, setFeedback) {
    var out = document.getElementById("ops-output");
    var statusPill = document.getElementById("admin-status");
    out.textContent = "";

    var token = getToken();
    if (!token) {
      setFeedback("Enter ADMIN_API_TOKEN first.", true);
      return;
    }

    fetch("/api/admin/vision/ops-summary", { headers: { "X-Admin-Token": token } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, status: r.status, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          statusPill.textContent = "Locked";
          statusPill.className = "pill pill-warn";
          setFeedback(res.data.detail || ("Auth failed (" + res.status + ")"), true);
          return;
        }
        statusPill.textContent = "Unlocked";
        statusPill.className = "pill pill-ok";
        var counts = res.data.staging_counts || {};
        var bridge = res.data.bridge || {};
        addLine(out, "Vision Staging", "PENDING=" + (counts.PENDING || 0) + " · APPROVED=" + (counts.APPROVED || 0) + " · REJECTED=" + (counts.REJECTED || 0));
        addLine(out, "Public MCPs (3)", (bridge.public_mcp_servers || []).join(", "));
        addLine(out, "Admin-Only MCPs (2)", (bridge.admin_only_mcp_servers || []).join(", "));
        addLine(out, "Local Leads Logged", bridge.local_leads_count || 0);
        addLine(out, "Local Chat Logs", bridge.local_chat_logs_count || 0);
      })
      .catch(function () { setFeedback("Failed to fetch ops summary.", true); });
  }

  function renderScorecards(container, data) {
    (data.scorecards || []).forEach(function (sc) {
      var card = document.createElement("div");
      card.className = "card";
      var h = document.createElement("h3");
      h.textContent = sc.version + (sc.source_path ? " (" + sc.source_path + ")" : "");
      card.appendChild(h);

      var tbl = document.createElement("table");
      tbl.className = "metric-table";
      var tbody = document.createElement("tbody");
      Object.keys(sc.metrics || {}).forEach(function (k) {
        var tr = document.createElement("tr");
        var th = document.createElement("th");
        th.textContent = k;
        var td = document.createElement("td");
        td.textContent = String(sc.metrics[k]);
        tr.appendChild(th);
        tr.appendChild(td);
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      card.appendChild(tbl);
      container.appendChild(card);
    });
  }

  function callOpsEndpoint(path, heading, setFeedback) {
    var container = document.getElementById("ops-results");
    var token = getOpsToken();
    if (!token) {
      setFeedback("Enter OPS_ADMIN_TOKEN first.", true);
      return;
    }
    fetch(path, { headers: { "X-Ops-Token": token } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, status: r.status, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || ("Ops auth failed (" + res.status + ")"), true);
          return;
        }
        container.textContent = "";
        if (path.indexOf("eval-scorecard") !== -1 && (res.data.scorecards || []).length) {
          renderScorecards(container, res.data);
        } else {
          var card = document.createElement("div");
          card.className = "card";
          var h = document.createElement("h3");
          h.textContent = heading;
          card.appendChild(h);
          var pre = document.createElement("pre");
          pre.className = "code-box";
          pre.textContent = JSON.stringify(res.data, null, 2);
          card.appendChild(pre);
          container.appendChild(card);
        }
        setFeedback(heading + " loaded.", false);
      })
      .catch(function () { setFeedback("Failed to call " + path, true); });
  }

  function rollbackHandbook(setFeedback) {
    var token = getOpsToken();
    var target = document.getElementById("rollback-version-input").value.trim();
    var out = document.getElementById("rollback-output");
    if (!token) {
      setFeedback("Enter OPS_ADMIN_TOKEN first.", true);
      return;
    }
    if (!target) {
      setFeedback("Enter a target version ID.", true);
      return;
    }
    out.classList.remove("hidden");
    out.textContent = "Running rollback...";
    fetch("/api/admin/ops/rollback-handbook", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Ops-Token": token },
      body: JSON.stringify({ target_version: target }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        out.textContent = JSON.stringify(res.data, null, 2);
        setFeedback(res.ok ? "Rollback call completed." : (res.data.detail || "Rollback failed."), !res.ok);
      })
      .catch(function () {
        out.textContent = "Network error.";
        setFeedback("Network error during rollback.", true);
      });
  }

  global.LinkcodeOpsDashboard = {
    loadOpsSummary: loadOpsSummary,
    callOpsEndpoint: callOpsEndpoint,
    rollbackHandbook: rollbackHandbook,
  };
})(window);
