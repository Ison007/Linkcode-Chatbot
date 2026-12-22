/**
 * Mode 2 Vision Staging Queue reviewer (textContent ONLY — zero innerHTML).
 * Displays GREEN / YELLOW / RED consensus flags and lets admins Approve/Reject or generate Path 2B SFT drafts.
 */
(function () {
  "use strict";

  var tokenInput = document.getElementById("admin-token-input");
  var feedbackEl = document.getElementById("admin-feedback");
  var queueOut = document.getElementById("queue-output");

  function getToken() {
    return (tokenInput && tokenInput.value.trim()) || "";
  }

  function setFeedback(msg, isErr) {
    feedbackEl.textContent = msg;
    feedbackEl.className = "lead-feedback " + (isErr ? "err" : "ok");
  }

  function submitReview(itemId, decision, note) {
    fetch("/api/admin/vision/queue/" + encodeURIComponent(itemId) + "/review", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Token": getToken(),
      },
      body: JSON.stringify({ decision: decision, reviewer_note: note }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Review failed.", true);
          return;
        }
        setFeedback("Item " + itemId + " marked " + res.data.review_state + ".", false);
        loadQueue();
      })
      .catch(function () { setFeedback("Network error during review.", true); });
  }

  function generateDrafts(item) {
    fetch("/api/admin/vision/generate-drafts", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Token": getToken(),
      },
      body: JSON.stringify({
        card_id: item.card_id_suggestion || item.item_id,
        title: item.source_filename || "Approved Flyer",
        approved_markdown: item.proposed_markdown || "",
        vlm_json: item.vlm_structured_json || {},
      }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Draft synthesis failed.", true);
          return;
        }
        var st = res.data.stats || {};
        setFeedback("Drafts staged: " + (st.accepted || 0) + " accepted, " + (st.rejected || 0) + " rejected.", false);
      })
      .catch(function () { setFeedback("Network error during draft generation.", true); });
  }

  function renderQueue(items) {
    queueOut.textContent = "";
    if (!items.length) {
      var empty = document.createElement("p");
      empty.textContent = "No flyers currently in staging queue.";
      queueOut.appendChild(empty);
      return;
    }

    items.forEach(function (item) {
      var card = document.createElement("article");
      card.className = "msg msg-bot";

      var heading = document.createElement("strong");
      heading.textContent = "[" + (item.consensus_status || "?") + "] " + (item.source_filename || item.item_id) + " — " + (item.review_state || "PENDING");
      card.appendChild(heading);

      var flags = item.flags || [];
      if (flags.length) {
        var flagList = document.createElement("ul");
        flags.forEach(function (f) {
          var li = document.createElement("li");
          li.textContent = f.severity + " (" + f.code + "): " + f.message;
          flagList.appendChild(li);
        });
        card.appendChild(flagList);
      }

      var pre = document.createElement("pre");
      pre.textContent = item.proposed_markdown || "(no proposed markdown)";
      card.appendChild(pre);

      var actions = document.createElement("div");
      actions.className = "msg-actions";

      var approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "chip chip-primary";
      approveBtn.textContent = "Approve";
      approveBtn.addEventListener("click", function () { submitReview(item.item_id, "APPROVED", "Approved in Admin UI"); });

      var rejectBtn = document.createElement("button");
      rejectBtn.type = "button";
      rejectBtn.className = "chip";
      rejectBtn.textContent = "Reject";
      rejectBtn.addEventListener("click", function () { submitReview(item.item_id, "REJECTED", "Rejected in Admin UI"); });

      var draftBtn = document.createElement("button");
      draftBtn.type = "button";
      draftBtn.className = "chip";
      draftBtn.textContent = "Generate SFT Drafts";
      draftBtn.addEventListener("click", function () { generateDrafts(item); });

      actions.appendChild(approveBtn);
      actions.appendChild(rejectBtn);
      actions.appendChild(draftBtn);
      card.appendChild(actions);

      queueOut.appendChild(card);
    });
  }

  function loadQueue() {
    var token = getToken();
    if (!token) {
      setFeedback("Enter ADMIN_API_TOKEN first.", true);
      return;
    }
    fetch("/api/admin/vision/queue", { headers: { "X-Admin-Token": token } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Unable to load staging queue.", true);
          return;
        }
        renderQueue(res.data.items || []);
        setFeedback("Loaded " + (res.data.count || 0) + " staged items.", false);
      })
      .catch(function () { setFeedback("Failed to fetch staging queue.", true); });
  }

  document.getElementById("btn-load-ops").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.loadOpsSummary(getToken, setFeedback);
  });
  document.getElementById("btn-load-queue").addEventListener("click", loadQueue);
  document.getElementById("btn-ops-health").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.callOpsEndpoint("/api/admin/ops/system-health", "Ops MCP — System Health", setFeedback);
  });
  document.getElementById("btn-ops-evals").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.callOpsEndpoint("/api/admin/ops/eval-scorecard", "Ops MCP — Eval Scorecards", setFeedback);
  });
  document.getElementById("btn-ops-flagged").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.callOpsEndpoint("/api/admin/ops/flagged-chats", "Ops MCP — Flagged Chats", setFeedback);
  });
})();
