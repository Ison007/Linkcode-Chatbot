/**
 * Tab controller & Mode 2 Vision Staging Queue reviewer (textContent ONLY — zero innerHTML).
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
    feedbackEl.className = "toast " + (isErr ? "err" : "ok");
  }

  function switchTab(tabId) {
    document.querySelectorAll(".tab").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    document.querySelectorAll(".tab-panel").forEach(function (panel) {
      panel.classList.toggle("hidden", panel.id !== tabId);
    });
  }

  document.querySelectorAll(".tab[data-tab]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      switchTab(btn.getAttribute("data-tab"));
    });
  });

  function submitReview(itemId, decision, note) {
    fetch("/api/admin/vision/queue/" + encodeURIComponent(itemId) + "/review", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Admin-Token": getToken() },
      body: JSON.stringify({ decision: decision, reviewer_note: note }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Review failed.", true);
          return;
        }
        setFeedback("Item " + itemId + " marked " + res.data.review_state + " and RAG hot-reloaded.", false);
        loadQueue();
      })
      .catch(function () { setFeedback("Network error during review.", true); });
  }

  function generateDrafts(item) {
    fetch("/api/admin/vision/generate-drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Admin-Token": getToken() },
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
      var emptyCard = document.createElement("div");
      emptyCard.className = "card";
      var p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No flyers in staging queue yet. Drop a flyer into data/raw_flyers/ and trigger Mode 2 extraction when ready.";
      emptyCard.appendChild(p);
      queueOut.appendChild(emptyCard);
      return;
    }

    items.forEach(function (item) {
      var card = document.createElement("article");
      card.className = "card";

      var head = document.createElement("div");
      head.className = "course-header";
      var heading = document.createElement("h3");
      heading.textContent = (item.source_filename || item.item_id) + " — " + (item.review_state || "PENDING");
      head.appendChild(heading);

      var pill = document.createElement("span");
      var st = item.consensus_status || "YELLOW";
      pill.className = "pill " + (st === "GREEN" ? "pill-ok" : st === "RED" ? "pill-red" : "pill-warn");
      pill.textContent = st;
      head.appendChild(pill);
      card.appendChild(head);

      var flags = item.flags || [];
      if (flags.length) {
        var ul = document.createElement("ul");
        ul.className = "flag-list";
        flags.forEach(function (f) {
          var li = document.createElement("li");
          li.textContent = f.severity + " (" + f.code + "): " + f.message;
          ul.appendChild(li);
        });
        card.appendChild(ul);
      }

      var pre = document.createElement("pre");
      pre.className = "flyer-pre";
      pre.textContent = item.proposed_markdown || "(no proposed markdown)";
      card.appendChild(pre);

      var actions = document.createElement("div");
      actions.className = "btn-row";

      var approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "btn btn-primary";
      approveBtn.textContent = "Approve & Apply Live";
      approveBtn.addEventListener("click", function () { submitReview(item.item_id, "APPROVED", "Approved in Admin UI"); });

      var rejectBtn = document.createElement("button");
      rejectBtn.type = "button";
      rejectBtn.className = "btn btn-danger-outline";
      rejectBtn.textContent = "Reject";
      rejectBtn.addEventListener("click", function () { submitReview(item.item_id, "REJECTED", "Rejected in Admin UI"); });

      var draftBtn = document.createElement("button");
      draftBtn.type = "button";
      draftBtn.className = "btn btn-soft";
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
      })
      .catch(function () { setFeedback("Failed to fetch staging queue.", true); });
  }

  document.getElementById("btn-unlock-all").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.loadOpsSummary(getToken, setFeedback);
    window.LinkcodeDataManager.loadIntegrations(getToken, setFeedback);
    window.LinkcodeDataManager.loadCourses(getToken, setFeedback);
    loadQueue();
  });
  document.getElementById("btn-refresh-integrations").addEventListener("click", function () {
    window.LinkcodeDataManager.loadIntegrations(getToken, setFeedback);
  });
  document.getElementById("btn-reload-rag").addEventListener("click", function () {
    window.LinkcodeDataManager.reloadLocalRag(getToken, setFeedback);
  });
  document.getElementById("btn-sync-supabase").addEventListener("click", function () {
    window.LinkcodeDataManager.syncSupabaseRag(getToken, setFeedback);
  });
  document.getElementById("btn-load-courses").addEventListener("click", function () {
    window.LinkcodeDataManager.loadCourses(getToken, setFeedback);
  });
  document.getElementById("btn-save-ann").addEventListener("click", function () {
    window.LinkcodeDataManager.saveAnnouncement(getToken, setFeedback);
  });
  document.getElementById("btn-clear-ann").addEventListener("click", function () {
    window.LinkcodeDataManager.clearAnnouncement(getToken, setFeedback);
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
  document.getElementById("btn-rollback").addEventListener("click", function () {
    window.LinkcodeOpsDashboard.rollbackHandbook(setFeedback);
  });
})();
