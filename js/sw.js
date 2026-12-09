// Create XP Hub service worker (served at /sw.js by the createxp-hub profile only).
// It caches nothing. Its one job: when the Hub is restarting and a page load fails
// (no answer, or a proxy error such as Tailscale Serve's 502), show a friendly
// "restarting" page that retries by itself, instead of the browser's error page.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

const RESTARTING = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Create XP Hub is restarting</title>
<style>
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #0d0f13; color: #e7eaf0;
    font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
  main { max-width: 26rem; padding: 2rem; text-align: center; }
  .mark { width: 56px; height: 56px; margin: 0 auto 1rem; }
  h1 { font-size: 1.35rem; margin: 0 0 .5rem; }
  p { color: #a3abba; margin: 0 0 1.25rem; }
  button { font: inherit; font-weight: 700; padding: .7rem 1.4rem; border-radius: 10px; border: 0; background: #c4f04d; color: #11140a; min-height: 44px; }
  small { display: block; margin-top: 1rem; color: #8a93a6; }
  @media (prefers-reduced-motion: no-preference) { .mark { animation: b 1.6s ease-in-out infinite; } @keyframes b { 50% { opacity: .55; } } }
</style></head><body><main>
<svg class="mark" viewBox="0 0 40 40" aria-hidden="true"><rect x="3" y="3" width="34" height="34" rx="9" fill="#14171d" stroke="#c4f04d" stroke-width="2"/><path d="M12 13l7 7-7 7M21 27h8" stroke="#c4f04d" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>
<h1>CreateXP Hub is restarting</h1>
<p role="status" id="s">It will be back in a moment. This page reconnects by itself.</p>
<button type="button" onclick="location.reload()">Try again now</button>
<small>Nothing you saved is lost.</small>
</main><script>
  let tries = 0;
  async function check() {
    tries += 1;
    try {
      const r = await fetch('/api/health', { cache: 'no-store' });
      if (r.ok) { await r.json(); location.reload(); return; }
    } catch (e) { /* still restarting */ }
    document.getElementById('s').textContent = 'Still restarting… checking again (' + tries + ').';
    setTimeout(check, Math.min(2000 + tries * 1000, 8000));
  }
  setTimeout(check, 1500);
</script></body></html>`;

function restarting() {
  return new Response(RESTARTING, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
}

self.addEventListener('fetch', (event) => {
  if (event.request.mode !== 'navigate') return; // data and scripts are handled by the page itself
  event.respondWith(fetch(event.request)
    .then((response) => (response.status >= 502 && response.status <= 504 ? restarting() : response))
    .catch(() => restarting()));
});
