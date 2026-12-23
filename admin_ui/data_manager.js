/**
 * Admin 1-Click Course, Batch Timing, Announcement, Cal.com & Supabase RAG Manager.
 * Strictly textContent / createElement — ZERO innerHTML.
 */
(function (global) {
  "use strict";

  function makePill(text, variant) {
    var span = document.createElement("span");
    span.className = "pill " + (variant === "ok" ? "pill-ok" : variant === "red" ? "pill-red" : "pill-warn");
    span.textContent = text;
    return span;
  }

  function makeField(labelText, inputEl) {
    var wrap = document.createElement("label");
    wrap.className = "field";
    var span = document.createElement("span");
    span.textContent = labelText;
    wrap.appendChild(span);
    wrap.appendChild(inputEl);
    return wrap;
  }

  function makeInput(type, value, placeholder) {
    var el = document.createElement("input");
    el.type = type;
    el.value = value == null ? "" : String(value);
    if (placeholder) el.placeholder = placeholder;
    return el;
  }

  function renderIntegrations(data) {
    var grid = document.getElementById("integration-cards");
    grid.textContent = "";

    function card(title, pillText, pillVar, lines) {
      var box = document.createElement("div");
      box.className = "card";
      var head = document.createElement("div");
      head.className = "course-header";
      var h = document.createElement("h3");
      h.textContent = title;
      head.appendChild(h);
      head.appendChild(makePill(pillText, pillVar));
      box.appendChild(head);
      lines.forEach(function (txt) {
        var p = document.createElement("p");
        p.className = "muted";
        p.textContent = txt;
        box.appendChild(p);
      });
      grid.appendChild(box);
    }

    var sb = data.supabase || {};
    card(
      "Supabase RAG",
      sb.enabled ? "Connected" : "Local Dev",
      sb.enabled ? "ok" : "warn",
      [
        "Feature Flag: " + (sb.flag_on ? "ON" : "OFF"),
        "URL set: " + (sb.url_set ? "Yes" : "No"),
        "Service Key set: " + (sb.service_key_set ? "Yes" : "No"),
        "Mode: " + ((data.rag && data.rag.retrieval_mode) || "bm25_local"),
      ]
    );

    var cal = data.calcom || {};
    card(
      "Cal.com Scheduling",
      cal.slots_source === "calcom_live" || cal.slots_source === "calcom_cache" ? "Live Slots" : "Link Only",
      cal.slots_source === "calcom_live" || cal.slots_source === "calcom_cache" ? "ok" : "warn",
      [
        "API Key set: " + (cal.api_key_set ? "Yes" : "No"),
        "Event Type ID set: " + (cal.event_type_id_set ? "Yes" : "No"),
        "Webhook Secret set: " + (cal.webhook_secret_set ? "Yes" : "No"),
        "Live slots loaded: " + (cal.slots_count || 0),
      ]
    );

    var rag = data.rag || {};
    card(
      "Active Knowledge Base",
      "Ready",
      "ok",
      [
        "Version: " + (rag.handbook_version || "v1.0.0"),
        "Core Cards: " + (rag.kb_card_count || 0),
        "Indexed Chunks: " + (rag.kb_chunk_count || 0),
      ]
    );

    var rs = data.resend || {};
    card(
      "Resend Email Alerts",
      rs.configured ? "Active" : "Not Set",
      rs.configured ? "ok" : "warn",
      [
        "Counselor Email: " + (rs.counselor_alert_email || "info@linkcode.in"),
        "Zero SMS OTP (no DLT fees)",
      ]
    );
  }

  function loadIntegrations(getToken, setFeedback) {
    var tok = getToken();
    if (!tok) {
      setFeedback("Enter ADMIN_API_TOKEN first.", true);
      return;
    }
    fetch("/api/admin/data/integrations-status", { headers: { "X-Admin-Token": tok } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Failed loading integrations.", true);
          return;
        }
        renderIntegrations(res.data);
      })
      .catch(function () { setFeedback("Network error loading integrations.", true); });
  }

  function loadCourses(getToken, setFeedback) {
    var tok = getToken();
    var container = document.getElementById("courses-editor-list");
    if (!tok) {
      setFeedback("Enter ADMIN_API_TOKEN first.", true);
      return;
    }
    fetch("/api/admin/data/courses", { headers: { "X-Admin-Token": tok } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Unable to load courses.", true);
          return;
        }

        var ann = res.data.announcement;
        document.getElementById("ann-title").value = ann ? ann.title : "";
        document.getElementById("ann-date").value = ann ? ann.effective_from : "";
        document.getElementById("ann-body").value = ann ? ann.body : "";

        container.textContent = "";
        (res.data.courses || []).forEach(function (c) {
          var ov = c.override || {};
          var card = document.createElement("article");
          card.className = "card";

          var head = document.createElement("div");
          head.className = "course-header";
          var title = document.createElement("h3");
          title.textContent = c.title + " (" + c.card_id + ")";
          head.appendChild(title);
          head.appendChild(makePill(c.has_override ? "Custom Override Active" : "Website Default", c.has_override ? "ok" : "warn"));
          card.appendChild(head);

          var grid = document.createElement("div");
          grid.className = "form-grid";

          var durIn = makeInput("text", ov.duration_text != null ? ov.duration_text : (c.base_duration || ""), "e.g. 4-6 Months");
          var modeIn = makeInput("text", ov.learning_modes != null ? ov.learning_modes : (c.base_learning_modes || ""), "Online / In-person Pune");
          var timingIn = makeInput("text", ov.batch_timings || "", "e.g. Mon–Fri 7:00 PM – 9:00 PM IST");
          var dateIn = makeInput("text", ov.next_batch_date || "", "YYYY-MM-DD");
          var feeIn = makeInput("number", ov.approved_fee_inr != null ? ov.approved_fee_inr : "", "INR (leave blank if unpublished)");
          var pdfIn = makeInput("text", ov.syllabus_pdf_url != null ? ov.syllabus_pdf_url : (c.base_syllabus_pdf_url || ""), "https://...");

          grid.appendChild(makeField("Duration", durIn));
          grid.appendChild(makeField("Learning Modes", modeIn));
          grid.appendChild(makeField("Batch Timings", timingIn));
          grid.appendChild(makeField("Next Batch Start Date (YYYY-MM-DD)", dateIn));
          grid.appendChild(makeField("Approved Fee (INR)", feeIn));
          grid.appendChild(makeField("Syllabus PDF URL (https://)", pdfIn));
          card.appendChild(grid);

          var notesIn = document.createElement("textarea");
          notesIn.rows = 2;
          notesIn.maxLength = 800;
          notesIn.placeholder = "Extra verified notes (e.g. weekend lab batch, free demo info)...";
          notesIn.value = ov.admin_notes || "";
          card.appendChild(makeField("Additional Verified Notes", notesIn));

          var btnRow = document.createElement("div");
          btnRow.className = "btn-row";

          var saveBtn = document.createElement("button");
          saveBtn.type = "button";
          saveBtn.className = "btn btn-primary";
          saveBtn.textContent = "Save & Apply Live";
          saveBtn.addEventListener("click", function () {
            var feeVal = feeIn.value.trim();
            var payload = {
              duration_text: durIn.value.trim() || null,
              learning_modes: modeIn.value.trim() || null,
              batch_timings: timingIn.value.trim() || null,
              next_batch_date: dateIn.value.trim() || null,
              approved_fee_inr: feeVal === "" ? null : parseInt(feeVal, 10),
              syllabus_pdf_url: pdfIn.value.trim() || null,
              admin_notes: notesIn.value.trim() || null,
            };
            fetch("/api/admin/data/courses/" + encodeURIComponent(c.card_id), {
              method: "POST",
              headers: { "Content-Type": "application/json", "X-Admin-Token": getToken() },
              body: JSON.stringify(payload),
            })
              .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
              .then(function (saveRes) {
                if (!saveRes.ok) {
                  setFeedback(saveRes.data.detail || "Save failed.", true);
                  return;
                }
                setFeedback(c.title + " updated live! Chunks indexed: " + saveRes.data.rag_reload.chunk_count, false);
                loadCourses(getToken, setFeedback);
                loadIntegrations(getToken, setFeedback);
              })
              .catch(function () { setFeedback("Network error saving course.", true); });
          });

          var resetBtn = document.createElement("button");
          resetBtn.type = "button";
          resetBtn.className = "btn btn-danger-outline";
          resetBtn.textContent = "Reset to Website Default";
          resetBtn.addEventListener("click", function () {
            fetch("/api/admin/data/courses/" + encodeURIComponent(c.card_id) + "/reset", {
              method: "POST",
              headers: { "X-Admin-Token": getToken() },
            })
              .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
              .then(function (rstRes) {
                if (!rstRes.ok) {
                  setFeedback(rstRes.data.detail || "Reset failed.", true);
                  return;
                }
                setFeedback(c.title + " reset to verbatim website default.", false);
                loadCourses(getToken, setFeedback);
                loadIntegrations(getToken, setFeedback);
              })
              .catch(function () { setFeedback("Network error resetting course.", true); });
          });

          btnRow.appendChild(saveBtn);
          btnRow.appendChild(resetBtn);
          card.appendChild(btnRow);
          container.appendChild(card);
        });
        setFeedback("Loaded " + (res.data.courses || []).length + " courses.", false);
      })
      .catch(function () { setFeedback("Network error loading courses.", true); });
  }

  function saveAnnouncement(getToken, setFeedback) {
    var payload = {
      title: document.getElementById("ann-title").value.trim(),
      effective_from: document.getElementById("ann-date").value.trim() || null,
      body: document.getElementById("ann-body").value.trim(),
    };
    fetch("/api/admin/data/announcement", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Admin-Token": getToken() },
      body: JSON.stringify(payload),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Failed publishing announcement.", true);
          return;
        }
        setFeedback("Announcement published live! Chunks: " + res.data.rag_reload.chunk_count, false);
        loadIntegrations(getToken, setFeedback);
      })
      .catch(function () { setFeedback("Network error publishing announcement.", true); });
  }

  function clearAnnouncement(getToken, setFeedback) {
    fetch("/api/admin/data/announcement/clear", {
      method: "POST",
      headers: { "X-Admin-Token": getToken() },
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Failed clearing announcement.", true);
          return;
        }
        document.getElementById("ann-title").value = "";
        document.getElementById("ann-date").value = "";
        document.getElementById("ann-body").value = "";
        setFeedback("Announcement cleared from live RAG.", false);
        loadIntegrations(getToken, setFeedback);
      })
      .catch(function () { setFeedback("Network error clearing announcement.", true); });
  }

  function reloadLocalRag(getToken, setFeedback) {
    fetch("/api/admin/data/reload-rag", {
      method: "POST",
      headers: { "X-Admin-Token": getToken() },
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok) {
          setFeedback(res.data.detail || "Reload failed.", true);
          return;
        }
        setFeedback("Local RAG reloaded live (" + res.data.rag_reload.chunk_count + " chunks).", false);
        loadIntegrations(getToken, setFeedback);
      })
      .catch(function () { setFeedback("Network error reloading RAG.", true); });
  }

  function syncSupabaseRag(getToken, setFeedback) {
    var out = document.getElementById("sync-output");
    var label = document.getElementById("sync-label-input").value.trim() || "admin";
    var embed = document.getElementById("sync-embed-checkbox").checked;
    out.classList.remove("hidden");
    out.textContent = "Syncing knowledge base to Supabase...";

    fetch("/api/admin/data/sync-supabase-rag", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Admin-Token": getToken() },
      body: JSON.stringify({ compute_embeddings: embed, version_label: label }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        out.textContent = JSON.stringify(res.data, null, 2);
        if (!res.ok) {
          setFeedback(res.data.detail || "Supabase RAG sync failed.", true);
          return;
        }
        setFeedback("RAG sync complete: " + ((res.data.sync && res.data.sync.mode) || "done"), false);
      })
      .catch(function () {
        out.textContent = "Network error during sync.";
        setFeedback("Network error syncing Supabase RAG.", true);
      });
  }

  global.LinkcodeDataManager = {
    loadIntegrations: loadIntegrations,
    loadCourses: loadCourses,
    saveAnnouncement: saveAnnouncement,
    clearAnnouncement: clearAnnouncement,
    reloadLocalRag: reloadLocalRag,
    syncSupabaseRag: syncSupabaseRag,
  };
})(window);
