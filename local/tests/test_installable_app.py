"""Create XP Hub as an installable app (director, 2026-12-09 20:57): the web app manifest, its icons,
the existing cache-free service worker, and every asset the page references
answering 200. Also the top-bar mark's fallback and the build tile's wording."""
import http.client
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from server import load_configs, make_server
from store import Store

ROOT = Path(__file__).resolve().parents[2]


class HubServer(unittest.TestCase):
    profile = "createxp-hub"

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "s.sqlite3", load_configs(self.profile))
        self.server = make_server(0, store, self.profile)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path):
        client = http.client.HTTPConnection(self.server.host, timeout=5)
        try:
            client.request("GET", path)
            response = client.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            client.close()


class TheHubIsInstallable(HubServer):
    def test_page_links_the_manifest(self):
        status, _, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b'<link rel="manifest" href="/manifest.webmanifest">', body)

    def test_manifest_names_the_app_and_its_icons_are_served(self):
        status, kind, body = self.get("/manifest.webmanifest")
        self.assertEqual((status, kind), (200, "application/manifest+json"))
        manifest = json.loads(body)
        self.assertEqual((manifest["name"], manifest["short_name"], manifest["display"]),
                         ("Create XP Hub", "CXP Hub", "standalone"))
        self.assertEqual(manifest["start_url"], "/#hub-home")
        sizes = {(icon["sizes"], icon["purpose"]) for icon in manifest["icons"]}
        self.assertTrue({("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes)
        for icon in manifest["icons"]:
            status, kind, data = self.get(icon["src"])
            self.assertEqual((status, kind), (200, "image/png"), icon["src"])
            width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
            self.assertEqual(f"{width}x{height}", icon["sizes"], icon["src"])

    def test_the_existing_worker_still_never_caches(self):
        # Installing needs a manifest and a service worker; js/sw.js (the "restarting" page) is it.
        # It stays cache-free, so an installed app can never run stale code or show old data.
        status, kind, body = self.get("/sw.js")
        self.assertEqual((status, kind), (200, "text/javascript; charset=utf-8"))
        self.assertIn(b"addEventListener('fetch'", body)
        self.assertNotIn(b"caches.", body)
        self.assertIn(b"navigator.serviceWorker.register('/sw.js')",
                      (ROOT / "js" / "boot-guard.js").read_bytes())

    def test_every_asset_the_page_references_answers(self):
        _, _, page = self.get("/")
        html = page.decode("utf-8")
        refs = set(re.findall(r'(?:href|src)="(/[^"#?]+)"', html))
        css = "".join((ROOT / "styles" / name).read_text(encoding="utf-8")
                      for name in ("workspace.css", "createxp.css"))
        refs |= set(re.findall(r"url\(['\"]?(/[^'\")?#]+)", css))
        logo = (ROOT / "js" / "core" / "logo.js").read_text(encoding="utf-8")
        refs |= set(re.findall(r"'(/assets/brand/[a-z0-9-]+\.(?:png|webp))'", logo))
        self.assertIn("/assets/brand/cxp-mark-sm.webp", refs)
        for ref in sorted(refs):
            self.assertEqual(self.get(ref)[0], 200, ref)
            if ref.startswith("/assets/brand/"):
                self.assertEqual(self.get(ref + "?retry=1")[0], 200, ref)


class MycoHubIsUnchanged(HubServer):
    profile = "mycohub"

    def test_no_app_files_and_no_manifest_link(self):
        self.assertEqual(self.get("/manifest.webmanifest")[0], 404)
        self.assertEqual(self.get("/sw.js")[0], 404)
        self.assertNotIn(b"manifest", self.get("/")[2])


class PageWiring(unittest.TestCase):
    def test_top_bar_mark_has_a_fallback_and_the_worker_is_registered(self):
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        logo = (ROOT / "js" / "core" / "logo.js").read_text(encoding="utf-8")
        self.assertIn("logo.guardImage(brand.querySelector('.xp-mark-img'))", app)
        for step in ("?retry=1", "entry?.png", "xp-mark-fallback"):
            self.assertIn(step, logo)

    def test_build_tile_says_what_to_do(self):
        platform = (ROOT / "js" / "views" / "platform.js").read_text(encoding="utf-8")
        self.assertIn("stale: 'restart to update'", platform)
        self.assertIn("clean: 'exact build'", platform)


if __name__ == "__main__":
    unittest.main()
