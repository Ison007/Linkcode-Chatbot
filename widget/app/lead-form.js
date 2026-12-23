/**
 * DPDP Act 2023 compliant lead capture drawer (separate unbundled 18+ & Privacy Notice consent).
 * Strictly textContent-only — ZERO innerHTML.
 */
(function (global) {
  "use strict";

  function initLeadForm(options) {
    var apiBase = (options && options.apiBase) || "";
    var getSessionId = (options && options.getSessionId) || function () { return ""; };
    var onOpen = (options && options.onOpen) || function () {};

    var drawer = document.getElementById("lead-drawer");
    var openBtn = document.getElementById("open-lead-btn");
    var closeBtn = document.getElementById("close-lead-btn");
    var form = document.getElementById("lead-form");
    var feedback = document.getElementById("lead-feedback");
    var submitBtn = document.getElementById("lead-submit-btn");
    var courseSelect = document.getElementById("lead-course");

    function populateCourses(courses) {
      if (!courseSelect || !Array.isArray(courses)) return;
      while (courseSelect.options.length > 1) {
        courseSelect.remove(1);
      }
      courses.forEach(function (c) {
        var opt = document.createElement("option");
        opt.value = c.title || c.card_id || "";
        opt.textContent = c.title || c.card_id || "";
        courseSelect.appendChild(opt);
      });
    }

    function openDrawer() {
      onOpen();
      if (drawer) drawer.classList.remove("hidden");
    }

    function closeDrawer() {
      if (drawer) drawer.classList.add("hidden");
    }

    if (openBtn) openBtn.addEventListener("click", openDrawer);
    if (closeBtn) closeBtn.addEventListener("click", closeDrawer);

    if (form) {
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        feedback.textContent = "";
        feedback.className = "lead-feedback";

        var consent18 = document.getElementById("lead-consent-18").checked;
        var consentPrivacy = document.getElementById("lead-consent-privacy").checked;
        if (!consent18 || !consentPrivacy) {
          feedback.textContent = "Please tick both the 18+ confirmation and the Privacy Notice checkbox.";
          feedback.classList.add("err");
          return;
        }

        var payload = {
          full_name: document.getElementById("lead-name").value.trim(),
          phone_e164: document.getElementById("lead-phone").value.trim(),
          email: document.getElementById("lead-email").value.trim() || null,
          interested_course: courseSelect.value || null,
          preferred_mode: document.getElementById("lead-mode").value || "undecided",
          session_id: getSessionId() || null,
          consent_privacy: true,
          confirmed_18_plus: true,
          consent_version: "dpdp-v1.0",
          turnstile_token: global.LinkcodeTurnstile ? global.LinkcodeTurnstile.getToken() : null,
        };

        submitBtn.disabled = true;
        fetch(apiBase + "/api/leads", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        })
          .then(function (resp) {
            return resp.json().then(function (data) { return { ok: resp.ok, data: data }; });
          })
          .then(function (res) {
            if (!res.ok) {
              var detail = (res.data && res.data.detail) || "Please check your name and Indian mobile number (+91XXXXXXXXXX).";
              feedback.textContent = typeof detail === "string" ? detail : JSON.stringify(detail);
              feedback.classList.add("err");
              return;
            }
            feedback.textContent = (res.data && res.data.message) || "Callback request received!";
            feedback.classList.add("ok");
            form.reset();
            if (global.LinkcodeTurnstile) global.LinkcodeTurnstile.reset();
          })
          .catch(function () {
            feedback.textContent = "Network error. Please call +91 9604430489 / +91 7057336919 directly.";
            feedback.classList.add("err");
          })
          .finally(function () {
            submitBtn.disabled = false;
          });
      });
    }

    return {
      open: openDrawer,
      close: closeDrawer,
      populateCourses: populateCourses,
    };
  }

  global.LinkcodeLeadForm = { init: initLeadForm };
})(window);
