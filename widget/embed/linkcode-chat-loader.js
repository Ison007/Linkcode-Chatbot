/**
 * 1-line drop-in loader for www.linkcode.in
 * Usage: <script src="https://chat.linkcode.in/embed/linkcode-chat-loader.js" data-widget-url="https://chat.linkcode.in/widget/" defer></script>
 * Creates a floating launcher button + isolated sandboxed <iframe> (zero CSS/JS collision with host site).
 */
(function () {
  "use strict";
  if (document.getElementById("linkcode-chat-launcher")) return;

  var scriptEl = document.currentScript;
  var widgetUrl = (scriptEl && scriptEl.getAttribute("data-widget-url")) || "/widget/";
  if (!/^(\/|https:\/\/)/.test(widgetUrl)) {
    widgetUrl = "/widget/";
  }

  var launcher = document.createElement("button");
  launcher.id = "linkcode-chat-launcher";
  launcher.type = "button";
  launcher.setAttribute("aria-label", "Open LinkCode AI Admissions Assistant");
  launcher.textContent = "Ask LinkCode AI";
  Object.assign(launcher.style, {
    position: "fixed",
    right: "20px",
    bottom: "20px",
    zIndex: "2147483000",
    border: "none",
    borderRadius: "999px",
    padding: "12px 18px",
    backgroundColor: "#0f2744",
    color: "#ffffff",
    fontFamily: "system-ui, -apple-system, sans-serif",
    fontSize: "14px",
    fontWeight: "600",
    cursor: "pointer",
    boxShadow: "0 8px 24px rgba(15, 39, 68, 0.28)",
  });

  var panel = document.createElement("div");
  panel.id = "linkcode-chat-panel";
  Object.assign(panel.style, {
    position: "fixed",
    right: "20px",
    bottom: "76px",
    width: "min(400px, calc(100vw - 24px))",
    height: "min(640px, calc(100dvh - 96px))",
    zIndex: "2147483000",
    borderRadius: "16px",
    overflow: "hidden",
    boxShadow: "0 16px 40px rgba(15, 39, 68, 0.30)",
    display: "none",
    backgroundColor: "#ffffff",
  });

  var iframe = document.createElement("iframe");
  iframe.title = "LinkCode AI Admissions Assistant";
  iframe.src = widgetUrl;
  iframe.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups");
  iframe.setAttribute("loading", "lazy");
  Object.assign(iframe.style, {
    width: "100%",
    height: "100%",
    border: "0",
  });

  panel.appendChild(iframe);
  document.body.appendChild(panel);
  document.body.appendChild(launcher);

  var open = false;
  launcher.addEventListener("click", function () {
    open = !open;
    panel.style.display = open ? "block" : "none";
    launcher.textContent = open ? "Close Chat" : "Ask LinkCode AI";
  });
})();
