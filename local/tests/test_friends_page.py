"""The friends' MycoQuest progress page (director, 2026-12-09 21:14): an allowlisted, sanitized,
self-contained snapshot. Private data seeded into the sources must never reach the page."""
import http.client
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import friends_page as fp

SECRETS = ["C:/Users/someone/game", "C:\\Users\\someone\\x", "desktop-abc.tail123.ts.net", "someone@example.com",
           "ghp_ABCDEF1234567890abcd", "~/MycoHub-Studio", "PlayCreator.cmd", "user://lab/creatures",
           "100.71.40.30", "127.0.0.1:8810"]


def seed(folder):
    data = Path(folder) / "data"
    data.mkdir()
    write = lambda name, obj: (data / f"{name}.json").write_text(json.dumps(obj), encoding="utf-8")
    write("meta", {"tagline": "Discover life", "premise": "A living fungal organism.",
                   "roles": [{"id": "director", "lane": "Authority"}, {"id": "claude", "lane": "Builder"}],
                   "secretNote": SECRETS[0]})
    write("builds", {"current": "b2", "builds": [
        {"id": "b1", "name": "Old build", "date": "2026-12-01", "summary": "Old."},
        {"id": "b2", "name": "G9 · Living", "date": "2026-12-06", "summary": "Limbs move the body.",
         "tests": "747 passed, 0 failed (local check log, " + SECRETS[1] + ")", "branch": "lab/secret-branch",
         "sha": "04f51c6", "launch": SECRETS[6], "director": {"text": "Director verdict: 3 pass, 1 fail"},
         "notDone": ["Not pushed"]}]})
    write("roadmap", {"tracks": [{"id": "genesis", "name": "Genesis", "milestones": [
        {"id": "G0", "name": "Start", "status": "done"}, {"id": "G1", "name": "Creator", "status": "active"},
        {"id": "G2", "name": "Actions", "status": "next"}, {"id": "GX", "name": "Hidden", "status": "secret"}]}]})
    write("timeline", {"events": [
        {"d": "2026-12-06", "kind": "build", "t": "Living organism", "b": "Walking limbs.", "now": True},
        {"d": "2026-12-05", "kind": "playtest", "t": "You: \u201cthe fixes are good\u201d", "b": "quote"},
        {"d": "2026-12-05", "kind": "build", "t": "Growth axis", "b": "Awaiting your playtest."},
        {"d": "2026-12-04", "kind": "build", "t": "Path leak " + SECRETS[2], "b": "x"},
        {"d": "2026-12-03", "kind": "build", "t": "Mail", "b": "Write to " + SECRETS[3]},
        {"d": "2026-12-02", "kind": "note", "t": "Internal note", "b": "not a public kind"}]})
    write("decisions", {"items": [
        {"col": "confirmed", "date": "2026-12-05", "t": "Tendril accepted (playtest 4 pass, 3 refine)"},
        {"col": "confirmed", "date": "2026-12-04", "t": "One organ contract."},
        {"col": "confirmed", "date": "2026-12-03", "t": "Token " + SECRETS[4]},
        {"col": "awaiting", "date": "2026-12-02", "t": "Not decided yet"}]})


class FriendsPage(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "source"
        self.source.mkdir()
        seed(self.source)
        self.out = Path(folder.name) / "out"
        self.db = Path(folder.name) / "hub.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE role_routes (role TEXT, label TEXT, lead TEXT, backups TEXT, auto INT,"
                       " position INT, updated_at TEXT)")
            db.executemany("INSERT INTO role_routes VALUES (?,?,?,'[]',1,?,'x')",
                           [("engineering", "Engineering", "claude", 0), ("qa", "QA & architecture", "codex", 1)])
            db.commit()

    def test_only_allowlisted_public_fields_are_kept(self):
        snap = fp.build_snapshot(self.source, self.db)
        self.assertEqual(snap["build"], {"name": "G9 · Living", "date": "2026-12-06",
                                         "summary": "Limbs move the body.", "tests": None})
        self.assertEqual(snap["milestone"]["id"], "G1")
        self.assertEqual([m["id"] for m in snap["milestones"]], ["G0", "G1", "G2"])
        self.assertEqual([e["title"] for e in snap["timeline"]], ["Living organism", "Growth axis", "Mail"])
        growth = snap["timeline"][1]
        self.assertIsNone(growth["body"])  # a note addressed to the director is left out
        self.assertEqual([d["title"] for d in snap["decisions"]], ["One organ contract."])
        self.assertEqual(snap["crew"], [{"name": "Jefeh", "role": "Director"},
                                        {"name": "Claudius", "role": "Engineering"},
                                        {"name": "Codex / Dot", "role": "QA & architecture"}])
        self.assertEqual(snap["progressAsOf"], "2026-12-06")

    def test_written_site_holds_no_private_data_and_is_self_contained(self):
        index = fp.write_site(fp.build_snapshot(self.source, self.db), self.out)
        everything = "".join(p.read_text(encoding="utf-8") for p in self.out.rglob("*")
                             if p.suffix in (".html", ".webmanifest"))
        for secret in SECRETS + ["lab/secret-branch", "04f51c6", "verdict", "the fixes are good", "Not decided"]:
            self.assertNotIn(secret, everything, secret)
        page = index.read_text(encoding="utf-8")
        self.assertIn("RESTORE THE FUNGAL REALM.", page)
        self.assertNotIn("fetch(", page)
        self.assertNotIn("/api/", page)
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', page)
        manifest = json.loads((self.out / "manifest.webmanifest").read_text(encoding="utf-8"))
        for icon in manifest["icons"]:
            self.assertTrue((self.out / icon["src"]).is_file(), icon["src"])
        self.assertTrue((self.out / "mark.webp").is_file())

    def test_leak_check_refuses_private_text(self):
        for secret in SECRETS:
            with self.assertRaises(ValueError, msg=secret):
                fp.leak_check(f"<p>{secret}</p>")
        fp.leak_check("<p>Walking limbs change movement · 747 checks pass.</p>")

    def test_without_a_hub_database_the_project_roles_are_used(self):
        crew = fp.build_snapshot(self.source)["crew"]
        self.assertEqual(crew, [{"name": "Jefeh", "role": "Director"}, {"name": "Claudius", "role": "Builder"}])


class PreviewRoute(unittest.TestCase):
    def serve(self, preview):
        from server import load_configs, make_server
        from store import Store
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        server = make_server(0, Store(Path(folder.name) / "s.sqlite3", load_configs("createxp-hub")), "createxp-hub")
        server.friends_preview = preview
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def get(self, server, path):
        client = http.client.HTTPConnection(server.host, timeout=5)
        try:
            client.request("GET", path)
            response = client.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            client.close()

    def test_preview_is_off_unless_named(self):
        self.assertEqual(self.get(self.serve(None), "/friends-preview/")[0], 404)

    def test_preview_serves_the_built_page_and_nothing_outside_it(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            source.mkdir()
            seed(source)
            out = (Path(folder) / "site").resolve()
            fp.write_site(fp.build_snapshot(source), out)
            server = self.serve(out)
            status, kind, body = self.get(server, "/friends-preview/")
            self.assertEqual((status, kind), (200, "text/html"))
            self.assertIn(b"MycoQuest: UnderGrowth", body)
            self.assertEqual(self.get(server, "/friends-preview/manifest.webmanifest")[:2],
                             (200, "application/manifest+json"))
            self.assertEqual(self.get(server, "/friends-preview/icons/cxp-app-192.png")[0], 200)
            self.assertEqual(self.get(server, "/friends-preview/../source/data/meta.json")[0], 404)
            self.assertEqual(self.get(server, "/friends-preview/%2e%2e/source/data/meta.json")[0], 404)
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
