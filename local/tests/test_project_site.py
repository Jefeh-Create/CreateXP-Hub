"""A project's own site, managed from Create XP Hub (director, 2026-12-09 21:25): MycoQuest's site is
MycoHub. The Hub links to it, checks it is running, and builds its friends' copy on request. Nothing
is put online from here."""
import copy
import http.client
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import server as hub_server
from manifest import ManifestError, validate_manifest
from server import load_configs, make_server
from store import Conflict, Store

ROOT = Path(__file__).resolve().parents[2]


def undergrowth():
    return json.loads((ROOT / "local/hub-projects/mycoquest-undergrowth.json").read_text(encoding="utf-8"))


class SiteManifest(unittest.TestCase):
    def test_mycoquest_names_mycohub_as_its_site(self):
        manifest = validate_manifest(undergrowth(), "mycoquest-undergrowth.json")
        site = manifest["site"]
        self.assertEqual((site["name"], site["url"]), ("MycoHub", "http://127.0.0.1:8792/"))
        self.assertTrue(site["checkout"].startswith(os.path.expanduser("~")))
        self.assertEqual(manifest["tracker"]["label"], "MycoHub")

    def test_the_hub_project_is_the_platform_and_mycoquest_comes_first(self):
        projects = {c["id"]: c for c in load_configs("createxp-hub")}
        self.assertEqual(projects["mycohub"]["name"], "Create XP Hub")
        self.assertLess(projects["mycoquest-undergrowth"]["projectOrder"], projects["mycohub"]["projectOrder"])

    def test_invalid_sites_are_refused(self):
        for site in ({"name": "MycoHub", "url": "https://example.com/", "checkout": "~/x"},
                     {"url": "http://127.0.0.1:8792/", "checkout": "~/x"},
                     {"name": "MycoHub", "url": "http://127.0.0.1:8792/"}, "MycoHub"):
            manifest = dict(copy.deepcopy(undergrowth()), site=site)
            with self.assertRaises(ManifestError, msg=site):
                validate_manifest(manifest, "broken.json")


class SiteBuild(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.checkout = self.folder / "mycohub"
        (self.checkout / "tools").mkdir(parents=True)
        configs = load_configs("createxp-hub")
        for config in configs:
            if config["id"] == "mycoquest-undergrowth":
                config["site"] = dict(config["site"], checkout=str(self.checkout))
        self.store = Store(self.folder / "hub.sqlite3", configs, assignments_on_dispatch=True)

    def builder(self, code):
        (self.checkout / "tools" / "build_public.py").write_text(code, encoding="utf-8")

    def test_builds_with_the_sites_own_builder_and_publishes_nothing(self):
        self.builder("import sys, pathlib\nout = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n"
                     "out.mkdir(parents=True, exist_ok=True)\n(out / 'index.html').write_text('ok')\n")
        result = hub_server.build_project_site(self.store, "mycoquest-undergrowth", {"confirm": True})
        self.assertEqual((result["site"], result["published"]), ("MycoHub", False))
        self.assertTrue((self.checkout / "public-build" / "index.html").is_file())

    def test_needs_confirmation_and_reports_a_refused_build(self):
        with self.assertRaises(ValueError):
            hub_server.build_project_site(self.store, "mycoquest-undergrowth", {})
        self.builder("import sys\nprint('refusing: data/x.json still contains C:/')\nsys.exit(1)\n")
        with self.assertRaisesRegex(Conflict, "refusing"):
            hub_server.build_project_site(self.store, "mycoquest-undergrowth", {"confirm": True})

    def test_projects_without_a_site_and_unknown_projects(self):
        with self.assertRaises(Conflict):
            hub_server.build_project_site(self.store, "mycohub", {"confirm": True})
        with self.assertRaises(KeyError):
            hub_server.build_project_site(self.store, "nope", {"confirm": True})

    def test_route_needs_the_session_and_is_hub_only(self):
        hub = make_server(0, self.store, "createxp-hub")
        Thread(target=hub.serve_forever, daemon=True).start()
        self.addCleanup(hub.server_close)
        self.addCleanup(hub.shutdown)
        client = http.client.HTTPConnection(hub.host, timeout=5)
        self.addCleanup(client.close)
        client.request("POST", "/api/projects/mycoquest-undergrowth/site/build", body=json.dumps({"confirm": True}),
                       headers={"Content-Type": "application/json"})
        self.assertEqual(client.getresponse().status, 403)


if __name__ == "__main__":
    unittest.main()
