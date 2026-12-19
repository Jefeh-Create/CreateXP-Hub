"""Create XP platform Phase 1: needs-you queue, activity timeline, connector manifest v1,
and proof that the MycoHub profile is unchanged."""
import copy
import http.client
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from manifest import ManifestError, validate_manifest, validate_manifests
from server import PROFILES, ROOT, load_configs, make_server
from store import Store


def hub_configs():
    return load_configs("createxp-hub")


class PlatformBase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.store = Store(self.folder / "hub.sqlite3", hub_configs(), assignments_on_dispatch=True)

    def directive(self, workspace="mycohub", agent="copilot", title="TEST"):
        return self.store.correspond(workspace, {
            "kind": "directive", "agent": agent, "title": title, "scope": "s", "body": "b"})

    def dispatched(self, workspace="mycohub", agent="copilot"):
        directive = self.directive(workspace, agent)
        self.store.approve_directive(workspace, directive, {"revision": 1})
        return self.store.record_manual_dispatch(workspace, directive, {
            "revision": 1, "method": "Pasted into the agent's session"})["assignment"]

    def checkpoint(self, task_id, limit=False, workspace="mycohub", owner="copilot"):
        return self.store.create_checkpoint(workspace, {
            "taskId": task_id, "owner": owner, "branch": "test/b", "revision": "r1",
            "completed": "c", "outstanding": "o", "nextAction": "n", "evidence": ["e"],
            "limitReached": limit})

    def serve(self, profile):
        server = make_server(0, self.store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(client.close)

        def get(path):
            client.request("GET", path)
            response = client.getresponse()
            return response.status, response.read()
        get.server = server
        return get


class NeedsYou(PlatformBase):
    def test_queue_collects_director_decisions_oldest_first(self):
        self.assertEqual(self.store.needs_you(), [])
        draft = self.directive("mycoquest-undergrowth", "gemini", "Draft first")
        approved = self.directive("mycohub", "codex", "Approved second")
        self.store.approve_directive("mycohub", approved, {"revision": 1})
        task_id = self.dispatched()
        self.checkpoint(task_id, limit=True)
        queue = self.store.needs_you()
        self.assertEqual([item["kind"] for item in queue],
                         ["approve-directive", "dispatch-directive", "handoff-ready"])
        self.assertEqual([item["since"] for item in queue], sorted(item["since"] for item in queue))
        self.assertEqual(queue[0]["href"], f"?project=mycoquest-undergrowth&directive={draft}#hub-directives")
        self.assertEqual(queue[2]["href"], f"?project=mycohub&work={task_id}#hub-tasks")
        self.assertEqual(queue[2]["agent"], "copilot")

    def test_handled_items_leave_the_queue(self):
        directive = self.directive()
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Typed"})
        self.assertEqual(self.store.needs_you(), [])
        task_id = self.store.assignments()[0]["id"]
        self.checkpoint(task_id, limit=True)
        self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Copilot limit"})
        self.assertEqual(self.store.needs_you(), [])

    def test_studio_counts_crew_and_portfolio(self):
        self.directive("mycoquest-undergrowth", "gemini")
        task_id = self.dispatched()
        self.checkpoint(task_id, limit=True)
        studio = self.store.studio()
        self.assertEqual((studio["attention"], len(studio["needsYou"])), (2, 2))
        crew = {member["agent"]: member for member in studio["crew"]}
        self.assertEqual(list(crew), ["claude", "copilot", "codex", "gemini", "hydrogen"])
        self.assertEqual(crew["copilot"]["availability"], "unavailable")
        self.assertEqual(crew["copilot"]["currentAssignment"]["id"], task_id)
        self.assertIsNotNone(crew["copilot"]["lastCheckpoint"])
        self.assertFalse(crew["hydrogen"]["connected"])
        self.assertIsNone(crew["claude"]["currentAssignment"])
        portfolio = {item["project"]: item for item in studio["portfolio"]}
        self.assertEqual((portfolio["mycohub"]["activeAssignments"], portfolio["mycohub"]["handoffReady"]), (1, 1))
        self.assertEqual(portfolio["mycoquest-undergrowth"]["openDirectives"], 1)
        self.assertEqual([card["id"] for card in portfolio["mycohub"]["board"]["checkpointed"]], [task_id])

    def test_dashboard_distinguishes_open_checkpoint_from_director_completion(self):
        task_id = self.dispatched()
        directive_id = self.store.assignments()[0]["sourceDirectiveId"]
        self.store.acknowledge_directive("mycohub", directive_id,
                                         {"revision": 1, "agent": "copilot"})
        checkpoint = self.checkpoint(task_id)
        current = next(item for item in self.store.studio()["assignments"] if item["id"] == task_id)
        self.assertFalse(current["finalized"])
        self.assertEqual(current["checkpoint"]["next_action"], "n")
        self.store.studio_write("mycohub", "complete", {
            "taskId": task_id, "owner": "copilot", "checkpointId": checkpoint["id"],
            "recordedBy": "director", "confirmed": True, "noDeliverable": True,
            "outcome": "Planning work complete", "evidence": "Reviewed checkpoint",
        })
        closed = next(item for item in self.store.studio()["assignments"] if item["id"] == task_id)
        self.assertTrue(closed["finalized"])
        self.assertEqual(closed["completion"]["actor"], "director")
        self.assertEqual(closed["completion"]["outcome"], "Planning work complete")

    def test_platform_views_write_nothing(self):
        self.dispatched()
        before = self.path_bytes()
        self.store.studio()
        self.store.activity()
        self.assertEqual(before, self.path_bytes())

    def path_bytes(self):
        with self.store.transaction() as db:
            return [tuple(row) for table in ("directive_events", "hub_checkpoints", "agent_project_status",
                                             "task_authorizations", "hub_work_items")
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]


class ActivityTimeline(PlatformBase):
    def test_stream_is_newest_first_and_covers_the_workflow(self):
        task_id = self.dispatched()
        self.checkpoint(task_id, limit=True)
        self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Copilot limit"})
        stream = self.store.activity()
        self.assertEqual([entry["at"] for entry in stream], sorted((e["at"] for e in stream), reverse=True))
        categories = {entry["category"] for entry in stream}
        self.assertTrue({"directive", "approval", "dispatch", "checkpoint", "handoff", "availability"} <= categories)
        self.assertEqual(len({entry["id"] for entry in stream}), len(stream))
        for entry in stream:
            self.assertTrue(entry["href"].startswith("?project=mycohub"))

    def test_filters_by_project_and_agent(self):
        self.dispatched("mycohub", "copilot")
        self.directive("mycoquest-undergrowth", "gemini")
        self.assertEqual({e["project"] for e in self.store.activity(project="mycoquest-undergrowth")},
                         {"mycoquest-undergrowth"})
        gemini = self.store.activity(agent="gemini")
        self.assertEqual(len(gemini), 1)
        self.assertEqual(gemini[0]["category"], "directive")
        self.assertEqual(self.store.activity(agent="codex"), [])
        self.assertEqual(len(self.store.activity(limit=2)), 2)
        with self.assertRaises(KeyError):
            self.store.activity(project="unknown")
        for bad in ({"agent": "hydrogen"}, {"limit": 0}, {"limit": 1001}):
            with self.assertRaises(ValueError):
                self.store.activity(**bad)

    def test_http_endpoint_is_read_only_and_hub_only(self):
        self.dispatched()
        get = self.serve("createxp-hub")
        status, body = get("/api/activity?project=mycohub&agent=copilot&limit=50")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body))
        self.assertEqual(get("/api/activity?limit=abc")[0], 400)
        self.assertEqual(get("/api/activity?agent=nobody")[0], 400)
        self.assertEqual(get("/api/activity?project=nope")[0], 404)
        self.assertEqual(json.loads(get("/api/studio")[1])["attention"], 0)
        get.server.shutdown()
        get.server.server_close()
        mycohub = self.serve("mycohub")
        self.assertEqual(mycohub("/api/activity")[0], 404)
        self.assertEqual(mycohub("/api/studio")[0], 404)


class ConnectorManifest(unittest.TestCase):
    def manifests(self):
        return [(path.name, json.loads(path.read_text(encoding="utf-8")))
                for path in sorted((ROOT / "local/hub-projects").glob("*.json"))]

    def test_shipped_manifests_are_version_1_and_valid(self):
        for where, manifest in self.manifests():
            self.assertEqual(manifest["manifestVersion"], 1, where)
            self.assertIs(validate_manifest(manifest, where), manifest)
        self.assertEqual([config["id"] for config in hub_configs()], ["mycohub", "mycoquest-undergrowth"])

    def test_invalid_manifests_name_the_file_and_field(self):
        _, good = self.manifests()[0]
        cases = [
            ({"manifestVersion": 2}, "'manifestVersion' must be 1"),
            ({"id": "Bad Id"}, "'id'"),
            ({"colour": "green"}, "'colour'"),
            ({"repository": "github.com/x"}, "'repository'"),
            ({"allowedAgents": ["copilot", "hydrogen"]}, "'allowedAgents'"),
            ({"allowedAgents": ["copilot"]}, "backup agent 'claude' must also be in 'allowedAgents'"),
            ({"tracker": {"url": "ftp://x", "label": "X"}}, "'tracker.url'"),
            ({"workRules": ["ok", ""]}, "'workRules'"),
            ({"workspaceLink": {"path": "C:/x", "service": "http://example.com/"}}, "workspaceLink.service"),
        ]
        for change, message in cases:
            manifest = dict(copy.deepcopy(good), **change)
            with self.assertRaisesRegex(ManifestError, rf"^broken\.json: .*{message}"):
                validate_manifest(manifest, "broken.json")
        missing = copy.deepcopy(good)
        del missing["owner"]
        with self.assertRaisesRegex(ManifestError, "'owner'"):
            validate_manifest(missing, "broken.json")

    def test_home_relative_workspace_paths_expand(self):
        for where, manifest in self.manifests():
            link = manifest["workspaceLink"]
            self.assertTrue(link["path"].startswith("~/"), where)
            validate_manifest(manifest, where)
            for path in [link["path"]] + [item["path"] for item in link.get("activeWorkspaces", [])]:
                self.assertFalse(path.startswith("~"), path)
                self.assertTrue(path.startswith(os.path.expanduser("~")), path)

    def test_duplicate_project_ids_are_rejected(self):
        (_, first), _ = self.manifests()
        with self.assertRaisesRegex(ManifestError, "already used by a.json"):
            validate_manifests([("a.json", first), ("b.json", copy.deepcopy(first))])

    def test_hub_refuses_to_start_with_an_invalid_manifest(self):
        with TemporaryDirectory() as folder:
            Path(folder, "bad.json").write_text('{"manifestVersion": 1, "id": "x"', encoding="utf-8")
            with patch.dict(PROFILES["createxp-hub"], {"configs": folder}), \
                    patch("server.ROOT", Path("/")):
                with self.assertRaisesRegex(ManifestError, "not valid JSON"):
                    load_configs("createxp-hub")

    def test_projects_expose_manifest_fields(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "h.sqlite3", hub_configs(), assignments_on_dispatch=True)
            project = store.projects()[0]
        self.assertIsNone(project["manifest"].get("tracker"))
        self.assertIn("claude", project["manifest"]["allowedAgents"])
        self.assertTrue(project["manifest"]["workRules"])


class RemoteReviewAccess(PlatformBase):
    """Opt-in private access through Tailscale Serve: exact host, HTTPS origin, token still required."""
    REMOTE = "desktop-test.tailnet-x.ts.net:8444"

    def test_running_server_blocks_receipt_maintenance(self):
        from maintenance_lock import DatabaseBusy
        from reconcile_receipt import reconcile
        server, _ = self.client()
        with self.assertRaises(DatabaseBusy):
            reconcile(self.store.path, "fixture-key", "no-effect-confirmed",
                      "Checked process and runner logs in fixture.", Path(self.store.path).parent)

    def client(self, remote_hosts=()):
        server = make_server(0, self.store, "createxp-hub", remote_hosts, "x" * 32)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(connection.close)

        def call(method, path, host, body=None, origin=None, token=None, authenticated=True):
            headers = {"Host": host}
            if remote_hosts and authenticated:
                import base64
                headers["Authorization"] = "Basic " + base64.b64encode(("director:" + "x" * 32).encode()).decode()
            if body is not None:
                headers["Content-Type"] = "application/json"
            if origin:
                headers["Origin"] = origin
            if token:
                headers["X-MycoHub-Session"] = token
            connection.putrequest(method, path, skip_host=True)
            for key, value in headers.items():
                connection.putheader(key, value)
            data = json.dumps(body).encode() if body is not None else b""
            if body is not None:
                connection.putheader("Content-Length", str(len(data)))
            connection.endheaders(data)
            response = connection.getresponse()
            return response.status, json.loads(response.read() or b"null")
        return server, call

    def test_remote_requests_require_credentials_and_secret_configuration(self):
        with self.assertRaises(ValueError):
            make_server(0, self.store, "createxp-hub", [self.REMOTE])
        server, call = self.client([self.REMOTE])
        for path in ("/api/session", "/api/studio", "/api/health"):
            self.assertEqual(call("GET", path, self.REMOTE, authenticated=False)[0], 401)
        # A proxy forwarding a spoofed local Host must not bypass authentication.
        self.assertEqual(call("GET", "/api/session", server.host, authenticated=False)[0], 401)
        server.remote_secret = "different-secret-which-is-long-enough"
        self.assertEqual(call("GET", "/api/session", self.REMOTE)[0], 401)
        server.remote_secret = "x" * 32
        self.assertEqual(call("POST", "/api/workspaces/mycohub/correspondence", self.REMOTE,
                              self.directive_body(), f"https://{self.REMOTE}", server.token,
                              authenticated=False)[0], 401)

    def directive_body(self):
        return {"kind": "directive", "agent": "codex", "title": "TEST remote", "scope": "s", "body": "b"}

    def test_revision_authorization_is_disabled_even_with_forwarded_local_host(self):
        server, call = self.client([self.REMOTE])
        for host, scheme in ((server.host, "http"), (self.REMOTE, "https")):
            token = call("GET", "/api/session", host)[1]["token"]
            self.assertFalse(call("GET", "/api/workspaces/mycohub", host)[1]["localPermissions"])
            self.assertEqual(call("POST", "/api/workspaces/mycohub/studio/permission", host, {},
                                  origin=f"{scheme}://{host}", token=token)[0], 403)

    def test_wrong_credentials_cannot_lock_out_valid_credential(self):
        from unittest.mock import patch
        server, call = self.client([self.REMOTE])
        server.remote_secret = "different-secret-which-is-long-enough"
        with patch("server.time.monotonic", return_value=1000):
            for _ in range(5):
                self.assertEqual(call("GET", "/api/session", self.REMOTE)[0], 401)
            server.remote_secret = "x" * 32
            self.assertEqual(call("GET", "/api/session", self.REMOTE)[0], 200)
            self.assertEqual(call("GET", "/api/health", server.host)[0], 200)
        with patch("server.time.monotonic", return_value=1061):
            self.assertEqual(call("GET", "/api/session", self.REMOTE)[0], 200)

    def test_concurrent_wrong_credentials_share_atomic_limit(self):
        import base64
        from concurrent.futures import ThreadPoolExecutor
        server, _ = self.client([self.REMOTE])
        wrong = base64.b64encode(("director:" + "wrong" * 8).encode()).decode()
        def attempt(_):
            connection = http.client.HTTPConnection(server.host, timeout=10)
            try:
                connection.request("GET", "/api/session", headers={"Host": self.REMOTE,
                                   "Authorization": "Basic " + wrong})
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()
        with ThreadPoolExecutor(max_workers=12) as pool:
            statuses = list(pool.map(attempt, range(12)))
        self.assertEqual(statuses.count(401), 5)
        self.assertEqual(statuses.count(429), 7)

    def test_default_service_refuses_any_other_host(self):
        server, call = self.client()
        self.assertEqual(call("GET", "/api/health", self.REMOTE)[0], 403)
        self.assertEqual(call("GET", "/api/health", server.host)[0], 200)

    def test_allowed_tailscale_host_can_read_and_write_with_https_origin_and_token(self):
        server, call = self.client([self.REMOTE])
        status, session = call("GET", "/api/session", self.REMOTE)
        self.assertEqual(status, 200)
        token = session["token"]
        self.assertEqual(call("GET", "/api/studio", self.REMOTE)[0], 200)
        route = "/api/workspaces/mycohub/correspondence"
        self.assertEqual(call("POST", route, self.REMOTE, self.directive_body(),
                              f"https://{self.REMOTE}", token)[0], 201)
        # Every protection still applies to the remote address.
        for origin, used_token in ((f"http://{self.REMOTE}", token), (None, token),
                                   (f"https://{self.REMOTE}", None), (f"https://{self.REMOTE}", "wrong"),
                                   ("https://evil.example", token), (f"http://{server.host}", token)):
            self.assertEqual(call("POST", route, self.REMOTE, self.directive_body(), origin, used_token)[0],
                             403, (origin, used_token))
        # Other hosts, including the same name on another port, stay refused.
        for host in ("desktop-test.tailnet-x.ts.net:443", "100.71.40.30:8444", "evil.example"):
            self.assertEqual(call("GET", "/api/health", host)[0], 403, host)
        # The local address keeps its own http origin rule.
        self.assertEqual(call("POST", route, server.host, self.directive_body(),
                              f"https://{self.REMOTE}", token)[0], 403)
        local_token = call("GET", "/api/session", server.host)[1]["token"]
        self.assertEqual(call("POST", route, server.host, self.directive_body(),
                              f"http://{server.host}", local_token)[0], 201)

    def test_remote_write_tokens_expire_and_are_not_local_tokens(self):
        from unittest.mock import patch
        server, call = self.client([self.REMOTE])
        route = "/api/workspaces/mycohub/correspondence"
        with patch("server.time.monotonic", return_value=1000):
            token = call("GET", "/api/session", self.REMOTE)[1]["token"]
            self.assertNotEqual(token, server.token)
            self.assertEqual(call("POST", route, self.REMOTE, self.directive_body(),
                                  f"https://{self.REMOTE}", token)[0], 201)
        with patch("server.time.monotonic", return_value=2801):
            self.assertEqual(call("POST", route, self.REMOTE, self.directive_body(),
                                  f"https://{self.REMOTE}", token)[0], 403)
            refreshed = call("GET", "/api/session", self.REMOTE)[1]["token"]
            self.assertNotEqual(token, refreshed)
            self.assertEqual(call("POST", route, self.REMOTE, self.directive_body(),
                                  f"https://{self.REMOTE}", refreshed)[0], 201)

    def test_local_tokens_expire_and_can_be_refreshed(self):
        from unittest.mock import patch
        server, call = self.client()
        route = "/api/workspaces/mycohub/correspondence"
        with patch("server.time.monotonic", return_value=1000):
            token = call("GET", "/api/session", server.host)[1]["token"]
            self.assertEqual(call("POST", route, server.host, self.directive_body(),
                                  f"http://{server.host}", token)[0], 201)
        with patch("server.time.monotonic", return_value=2801):
            self.assertEqual(call("POST", route, server.host, self.directive_body(),
                                  f"http://{server.host}", token)[0], 403)
            fresh = call("GET", "/api/session", server.host)[1]["token"]
            self.assertNotEqual(token, fresh)
            self.assertEqual(call("POST", route, server.host, self.directive_body(),
                                  f"http://{server.host}", fresh)[0], 201)

    def test_only_exact_tailscale_addresses_are_accepted_as_options(self):
        from argparse import ArgumentTypeError
        from server import remote_host
        self.assertEqual(remote_host("Desktop-Test.tailnet-x.ts.net:8444"), self.REMOTE)
        for bad in ("desktop-test.tailnet-x.ts.net", "example.com:8444", "100.71.40.30:8444",
                    "*.ts.net:8444", "evil.ts.net.example.com:8444"):
            with self.assertRaises(ArgumentTypeError, msg=bad):
                remote_host(bad)


class MycoHubProfileUnchanged(unittest.TestCase):
    """The MycoHub profile (port 8792's build) must serve exactly what it served before Phase 1."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        configs = load_configs("mycohub")
        self.store = Store(Path(temporary.name) / "m.sqlite3", configs)

    def get(self, profile, path):
        server = make_server(0, self.store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(client.close)
        client.request("GET", path)
        response = client.getresponse()
        result = response.status, response.read()
        client.close()
        server.shutdown()
        server.server_close()
        return result

    def test_index_page_is_byte_identical_to_the_previous_injection(self):
        original = (ROOT / "index.html").read_bytes()
        expected = original.replace(b"</head>", b'<meta name="mycohub-local" content="1">\n'
                                    b'<link rel="stylesheet" href="/styles/workspace.css"></head>', 1)
        self.assertEqual(self.get("mycohub", "/")[1], expected)
        hub_page = self.get("createxp-hub", "/")[1]
        self.assertIn(b'href="/styles/createxp.css"', hub_page)

    def test_project_list_has_exactly_the_previous_fields(self):
        projects = json.loads(self.get("mycohub", "/api/projects")[1])
        for project in projects:
            self.assertEqual(set(project), {"id", "name", "description", "repository", "defaultBranch",
                                            "projectOrder", "workspaceLink"})

    def test_mycohub_seeds_are_not_validated_as_manifests(self):
        for config in load_configs("mycohub"):
            self.assertNotIn("manifestVersion", config)


if __name__ == "__main__":
    unittest.main()
