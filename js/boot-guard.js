// Create XP Hub boot guard (classic script, injected by the createxp-hub profile only).
// If the app's modules cannot load (for example the Hub is restarting behind Tailscale Serve),
// show a friendly reconnect panel that retries by itself instead of leaving a blank page.
(function () {
  var shown = false;
  function panel() {
    if (shown || window.__cxpBooted) return;
    shown = true;
    var main = document.getElementById('main');
    if (!main) return;
    main.innerHTML = '<div class="cxp-offline-panel" role="status"><b>Connecting to CreateXP Hub…</b>' +
      '<p>The Hub may be restarting. This page reloads by itself as soon as it answers.</p>' +
      '<button class="btn pri" type="button" onclick="location.reload()">Try again now</button></div>';
    var tries = 0;
    (function check() {
      if (window.__cxpBooted) return; // the app came up after all
      tries += 1;
      fetch('/api/health', { cache: 'no-store' }).then(function (r) {
        if (r.ok) location.reload(); else setTimeout(check, Math.min(2000 + tries * 1000, 8000));
      }).catch(function () { setTimeout(check, Math.min(2000 + tries * 1000, 8000)); });
    })();
  }
  // A module (or one of its imports) failed to download.
  window.addEventListener('error', function (event) {
    var target = event.target;
    if (target && target.tagName === 'SCRIPT' && !window.__cxpBooted) panel();
  }, true);
  // Nothing rendered after a while: treat it the same way.
  setTimeout(panel, 12000);
  if ('serviceWorker' in navigator && window.isSecureContext) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/sw.js').catch(function () { /* optional */ });
    });
  }
})();
