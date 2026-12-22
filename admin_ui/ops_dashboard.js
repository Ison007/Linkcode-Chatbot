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

  function renderJsonBlock(parent, heading, data) {
    var h = document.createElement("h3");
    h.textContent = heading;
    parent.appendChild(h);
    var pre = document.createElement("pre");
    pre.textContent = JSON.stringify(data, null, 2);
    parent.appendChild(pre);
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

    fetch("/api/admin/vision/ops-summary", {
      headers: { "X-Admin-Token": token },
    })
      .then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, status: r.status, data: d }; });
      })
      .then(function (res) {
        if (!res.ok) {
          statusPill.textContent = "Locked";
          statusPill.classList.add("offline");
          setFeedback(res.data.detail || ("Auth failed (" + res.status + ")"), true);
          return;
        }
        statusPill.textContent = "Unlocked";
        statusPill.classList.remove("offline");
        setFeedback("Summary loaded.", false);

        var counts = res.data.staging_counts || {};
        var bridge = res.data.bridge || {};
        addLine(out, "Staging PENDING", counts.PENDING || 0);
        addLine(out, "Staging APPROVED", counts.APPROVED || 0);
        addLine(out, "Staging REJECTED", counts.REJECTED || 0);
        addLine(out, "Supabase Active", bridge.supabase_enabled ? "Yes" : "No (local dev)");
        addLine(out, "Public MCPs", (bridge.public_mcp_servers || []).join(", "));
        addLine(out, "Admin-Only MCPs", (bridge.admin_only_mcp_servers || []).join(", "));
        addLine(out, "Local Leads Logged", bridge.local_leads_count || 0);
        addLine(out, "Local Chat Logs", bridge.local_chat_logs_count || 0);
      })
      .catch(function () {
        setFeedback("Failed to fetch ops summary.", true);
      });
  }

  function callOpsEndpoint(path, heading, setFeedback) {
    var out = document.getElementById("ops-output");
    var token = getOpsToken();
    if (!token) {
      setFeedback("Enter OPS_ADMIN_TOKEN first.", true);
      return;
    }
    fetch(path, { headers: { "X-Ops-Token": token } })
      .then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, status: r.status, data: d }; });
      })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || ("Ops auth failed (" + res.status + ")"), true);
          return;
        }
        out.textContent = "";
        renderJsonBlock(out, heading, res.data);
        setFeedback(heading + " loaded.", false);
      })
      .catch(function () {
        setFeedback("Failed to call " + path, true);
      });
  }

  global.LinkcodeOpsDashboard = {
    loadOpsSummary: loadOpsSummary,
    callOpsEndpoint: callOpsEndpoint,
  };
})(window);
