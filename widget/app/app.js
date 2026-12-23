/**
 * LinkCode Chatbot Widget main client.
 * Security rules:
 *   • Strictly textContent / createElement — ZERO innerHTML / HTML interpolation!
 *   • Validates every URL starts with https:// before rendering <a href>.
 *   • 8.5s AbortController timeout automatically activates Zero-AI fallback-catalog.json.
 *   • Integrates live Cal.com v2 demo slot preview (/api/slots + /api/booking-info).
 */
(function () {
  "use strict";

  var API_BASE = "";
  var CHAT_TIMEOUT_MS = 14000;
  var sessionId = "lc_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  var history = [];
  var fallbackCatalog = null;

  var messagesEl = document.getElementById("messages");
  var typingRow = document.getElementById("typing-row");
  var chatForm = document.getElementById("chat-form");
  var chatInput = document.getElementById("chat-input");
  var sendBtn = document.getElementById("send-btn");
  var statusPill = document.getElementById("status-pill");
  var fallbackBanner = document.getElementById("fallback-banner");
  var fallbackCoursesEl = document.getElementById("fallback-courses");
  var fallbackContactsEl = document.getElementById("fallback-contacts");
  var slotsDrawer = document.getElementById("slots-drawer");
  var slotsContent = document.getElementById("slots-content");
  var openSlotsBtn = document.getElementById("open-slots-btn");
  var closeSlotsBtn = document.getElementById("close-slots-btn");

  var leadApi = window.LinkcodeLeadForm.init({
    apiBase: API_BASE,
    getSessionId: function () { return sessionId; },
    onOpen: function () {
      if (slotsDrawer) slotsDrawer.classList.add("hidden");
    },
  });

  function safeHttpsUrl(url) {
    if (typeof url !== "string") return null;
    try {
      var u = new URL(url);
      return u.protocol === "https:" ? u.href : null;
    } catch (_err) {
      return null;
    }
  }

  function friendlySourceLabel(cid) {
    var clean = String(cid || "").replace(/^course_/, "").replace(/^policy_/, "").replace(/^flyer_admin_/, "Update: ").replace(/^flyer_/, "Flyer: ");
    return clean.replace(/_/g, " ");
  }

  function appendMessage(role, text, pills, actionHint) {
    var row = document.createElement("div");
    row.className = "msg-row " + (role === "user" ? "msg-row-user" : "msg-row-bot");

    var bubble = document.createElement("div");
    bubble.className = "msg " + (role === "user" ? "msg-user" : "msg-bot");
    bubble.textContent = text;
    row.appendChild(bubble);

    if (Array.isArray(pills) && pills.length) {
      var meta = document.createElement("div");
      meta.className = "msg-meta";
      pills.forEach(function (label) {
        var span = document.createElement("span");
        span.className = "meta-pill";
        span.textContent = label;
        meta.appendChild(span);
      });
      row.appendChild(meta);
    }

    if (actionHint === "book_demo" || actionHint === "contact_counselor") {
      var actions = document.createElement("div");
      actions.className = "msg-actions";

      var demoBtn = document.createElement("button");
      demoBtn.type = "button";
      demoBtn.className = "chip chip-soft";
      demoBtn.textContent = "Check Free Demo Slots";
      demoBtn.addEventListener("click", openSlotsDrawer);

      var cbBtn = document.createElement("button");
      cbBtn.type = "button";
      cbBtn.className = "chip chip-primary";
      cbBtn.textContent = "Request Callback";
      cbBtn.addEventListener("click", function () { leadApi.open(); });

      actions.appendChild(demoBtn);
      actions.appendChild(cbBtn);
      row.appendChild(actions);
    }

    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function renderFallbackCatalog(catalog) {
    if (!catalog) return;
    fallbackBanner.classList.remove("hidden");
    statusPill.textContent = "Catalog Mode";
    statusPill.classList.add("offline");

    fallbackCoursesEl.textContent = "";
    (catalog.courses || []).forEach(function (course) {
      var safeHref = safeHttpsUrl(course.url);
      if (safeHref) {
        var a = document.createElement("a");
        a.href = safeHref;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = course.title || course.card_id;
        fallbackCoursesEl.appendChild(a);
      } else {
        var div = document.createElement("div");
        div.textContent = course.title || course.card_id;
        fallbackCoursesEl.appendChild(div);
      }
    });

    fallbackContactsEl.textContent = "";
    var phoneLine = document.createElement("span");
    phoneLine.textContent = "Call: " + (catalog.phones || ["+91 9604430489", "+91 7057336919"]).join(" / ");
    fallbackContactsEl.appendChild(phoneLine);

    var waHref = safeHttpsUrl(catalog.whatsapp_primary);
    if (waHref) {
      var waLink = document.createElement("a");
      waLink.href = waHref;
      waLink.target = "_blank";
      waLink.rel = "noopener noreferrer";
      waLink.textContent = "WhatsApp Admissions";
      fallbackContactsEl.appendChild(waLink);
    }
  }

  function loadFallbackCatalog() {
    fetch("fallback-catalog.json")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        fallbackCatalog = data;
        leadApi.populateCourses(data.courses || []);
      })
      .catch(function () {});
  }

  function openSlotsDrawer() {
    leadApi.close();
    if (!slotsDrawer || !slotsContent) return;
    slotsDrawer.classList.remove("hidden");
    slotsContent.textContent = "Loading available demo slots...";

    fetch(API_BASE + "/api/slots?days_ahead=7")
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("slots_err")); })
      .then(function (data) {
        slotsContent.textContent = "";
        var slots = data.slots || [];
        var safeBook = safeHttpsUrl(data.booking_url);

        if (slots.length) {
          var grid = document.createElement("div");
          grid.className = "slots-grid";
          slots.slice(0, 8).forEach(function (s) {
            var target = safeHttpsUrl(s.booking_url) || safeBook;
            if (target) {
              var a = document.createElement("a");
              a.className = "slot-link";
              a.href = target;
              a.target = "_blank";
              a.rel = "noopener noreferrer";
              a.textContent = s.label || s.start_utc;
              grid.appendChild(a);
            } else {
              var d = document.createElement("div");
              d.className = "slot-link";
              d.textContent = s.label || s.start_utc;
              grid.appendChild(d);
            }
          });
          slotsContent.appendChild(grid);
        } else {
          var msg = document.createElement("p");
          msg.className = "drawer-sub";
          msg.textContent = "Live calendar slots aren't connected yet — book directly on Cal.com or request a quick callback below.";
          slotsContent.appendChild(msg);
        }

        if (safeBook) {
          var cta = document.createElement("a");
          cta.className = "cta-link";
          cta.href = safeBook;
          cta.target = "_blank";
          cta.rel = "noopener noreferrer";
          cta.textContent = "Open Official Cal.com Booking Page";
          slotsContent.appendChild(cta);
        }

        var alt = document.createElement("button");
        alt.type = "button";
        alt.className = "chip";
        alt.textContent = "Prefer a phone callback instead?";
        alt.addEventListener("click", function () { leadApi.open(); });
        slotsContent.appendChild(alt);
      })
      .catch(function () {
        slotsContent.textContent = "Unable to load slots right now. Please call +91 9604430489 / +91 7057336919 or request a callback.";
      });
  }

  function sendQuery(rawText) {
    var text = rawText.trim();
    if (!text) return;

    appendMessage("user", text);
    chatInput.value = "";
    sendBtn.disabled = true;
    typingRow.classList.remove("hidden");
    statusPill.textContent = "Thinking...";

    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, CHAT_TIMEOUT_MS);

    fetch(API_BASE + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        message: text,
        session_id: sessionId,
        history: history.slice(-6),
        turnstile_token: window.LinkcodeTurnstile ? window.LinkcodeTurnstile.getToken() : null,
      }),
    })
      .then(function (resp) {
        if (!resp.ok) throw new Error("http_" + resp.status);
        return resp.json();
      })
      .then(function (data) {
        if (data.session_id) sessionId = data.session_id;
        var pills = [];
        if (data.cited_ids && data.cited_ids.length) {
          data.cited_ids.forEach(function (cid) { pills.push(friendlySourceLabel(cid)); });
        } else if (data.degraded) {
          pills.push("Offline backup");
        } else if (data.abstain) {
          pills.push("Talk to our team");
        }

        if (data.degraded) {
          renderFallbackCatalog(fallbackCatalog);
        } else {
          fallbackBanner.classList.add("hidden");
          statusPill.textContent = "Ready";
          statusPill.classList.remove("offline");
        }
        appendMessage("bot", data.reply, pills, data.action_hint);
        history.push({ role: "user", content: text });
        history.push({ role: "assistant", content: data.reply.slice(0, 400) });
      })
      .catch(function () {
        renderFallbackCatalog(fallbackCatalog);
        appendMessage(
          "bot",
          "Our AI assistant is taking a quick break right now. Browse the official LinkCode courses below, check Free Demo Slots, or call +91 9604430489 / +91 7057336919.",
          ["Offline backup"],
          "book_demo"
        );
      })
      .finally(function () {
        clearTimeout(timer);
        typingRow.classList.add("hidden");
        sendBtn.disabled = false;
      });
  }

  chatForm.addEventListener("submit", function (ev) {
    ev.preventDefault();
    sendQuery(chatInput.value);
  });

  if (openSlotsBtn) openSlotsBtn.addEventListener("click", openSlotsDrawer);
  if (closeSlotsBtn) {
    closeSlotsBtn.addEventListener("click", function () {
      slotsDrawer.classList.add("hidden");
    });
  }

  document.querySelectorAll(".chip[data-query]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      sendQuery(btn.getAttribute("data-query") || "");
    });
  });

  appendMessage(
    "bot",
    "Hi! I'm LinkCode's AI admissions assistant. Ask me about our IT courses, syllabus PDFs, Pune campus location, or free demo slots. For exact fees and upcoming batch dates, our counselors are happy to help!",
    ["AI Assistant", "linkcode.in"]
  );
  loadFallbackCatalog();
})();
