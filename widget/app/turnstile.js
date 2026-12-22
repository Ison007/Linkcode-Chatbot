/**
 * Optional Cloudflare Turnstile helper (no-op cleanly when disabled in local dev).
 */
(function (global) {
  "use strict";
  var currentToken = null;

  global.LinkcodeTurnstile = {
    getToken: function () {
      return currentToken;
    },
    setToken: function (token) {
      currentToken = typeof token === "string" ? token : null;
    },
    reset: function () {
      currentToken = null;
      if (global.turnstile && typeof global.turnstile.reset === "function") {
        try {
          global.turnstile.reset();
        } catch (_err) {
          // Ignore if Turnstile widget not mounted
        }
      }
    },
  };
})(window);
