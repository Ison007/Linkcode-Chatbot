/**
 * LinkCode Chatbot Widget main client.
 * Security rules:
 *   • Strictly textContent / createElement — ZERO innerHTML / HTML interpolation!
 *   • Validates every URL starts with https:// before rendering <a href>.
 *   • 5.5s AbortController timeout automatically activates Zero-AI fallback-catalog.json.
 */
(function () {
  "use strict";

  var API_BASE = "";
  var CHAT_TIMEOUT_MS = 5500;
  var sessionId = "lc_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  var history = [];
  var fallbackCatalog = null;

  var messagesEl = document.getElementById("messages");
  var chatForm = document.getElementById("chat-form");
  var chatInput = document.getElementById("chat-input");
  var sendBtn = document.getElementById("send-btn");
  var statusPill = document.getElementById("status-pill");
  var fallbackBanner = document.getElementById("fallback-banner");
  var fallbackCoursesEl = document.getElementById("fallback-courses");
  var fallbackContactsEl = document.getElementById("fallback-contacts");

  var leadApi = window.LinkcodeLeadForm.init({
    apiBase: API_BASE,
    getSessionId: function () { return sessionId; },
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

  function appendMessage(role, text, meta, actionHint) {
    var bubble = document.createElement("div");
    bubble.className = "msg " + (role === "user" ? "msg-user" : "msg-bot");
    bubble.textContent = text;

    if (meta) {
      var metaEl = document.createElement("span");
      metaEl.className = "msg-meta";
      metaEl.textContent = meta;
      bubble.appendChild(metaEl);
    }

    if (actionHint === "book_demo" || actionHint === "contact_counselor") {
      var actions = document.createElement("div");
      actions.className = "msg-actions";
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip chip-primary";
      btn.textContent = "Book A Demo / Callback";
      btn.addEventListener("click", function () { leadApi.open(); });
      actions.appendChild(btn);
      bubble.appendChild(actions);
    }

    messagesEl.appendChild(bubble);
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
      var line = document.createElement("div");
      if (safeHref) {
        var a = document.createElement("a");
        a.href = safeHref;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = course.title || course.card_id;
        line.appendChild(a);
      } else {
        line.textContent = course.title || course.card_id;
      }
      fallbackCoursesEl.appendChild(line);
    });

    fallbackContactsEl.textContent = "";
    var phoneLine = document.createElement("div");
    phoneLine.textContent = "Call: " + (catalog.phones || ["+91 9604430489", "+91 7057336919"]).join(" / ");
    fallbackContactsEl.appendChild(phoneLine);

    var waHref = safeHttpsUrl(catalog.whatsapp_primary);
    if (waHref) {
      var waLink = document.createElement("a");
      waLink.href = waHref;
      waLink.target = "_blank";
      waLink.rel = "noopener noreferrer";
      waLink.textContent = "Chat on official WhatsApp";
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
      .catch(function () {
        // Silently ignore if catalog not yet generated
      });
  }

  function sendQuery(rawText) {
    var text = rawText.trim();
    if (!text) return;

    appendMessage("user", text);
    chatInput.value = "";
    sendBtn.disabled = true;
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
        if (!resp.ok) {
          throw new Error("http_" + resp.status);
        }
        return resp.json();
      })
      .then(function (data) {
        if (data.session_id) sessionId = data.session_id;
        var metaParts = [];
        if (data.cited_ids && data.cited_ids.length) {
          metaParts.push("Sources: " + data.cited_ids.join(", "));
        } else if (data.degraded) {
          metaParts.push("Offline backup");
        } else if (data.abstain) {
          metaParts.push("Talk to our team");
        }
        if (data.degraded) {
          renderFallbackCatalog(fallbackCatalog);
        } else {
          fallbackBanner.classList.add("hidden");
          statusPill.textContent = "Ready";
          statusPill.classList.remove("offline");
        }
        appendMessage("bot", data.reply, metaParts.join(" · "), data.action_hint);
        history.push({ role: "user", content: text });
        history.push({ role: "assistant", content: data.reply.slice(0, 400) });
      })
      .catch(function () {
        renderFallbackCatalog(fallbackCatalog);
        appendMessage(
          "bot",
          "Our live AI assistant is taking longer than expected right now. Please browse the verified LinkCode course links below, Book A Demo, or contact +91 9604430489 / +91 7057336919 / info@linkcode.in.",
          "Zero-AI Fallback",
          "book_demo"
        );
      })
      .finally(function () {
        clearTimeout(timer);
        sendBtn.disabled = false;
      });
  }

  chatForm.addEventListener("submit", function (ev) {
    ev.preventDefault();
    sendQuery(chatInput.value);
  });

  document.querySelectorAll(".chip[data-query]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      sendQuery(btn.getAttribute("data-query") || "");
    });
  });

  appendMessage(
    "bot",
    "Hi! I'm LinkCode's AI admissions assistant. Ask me about our IT courses, syllabus PDFs, Pune campus location, or free demo bookings. For tuition fees and upcoming batch dates, our counselors can share the latest details!",
    "AI Assistant · linkcode.in"
  );
  loadFallbackCatalog();
})();
