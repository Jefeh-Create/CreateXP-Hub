"""Gemini launch receipts must agree with recorded directive dispatch."""

import json
import http.client
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from gemini_launch import launch
from server import make_server
from store import Conflict, Store


class GeminiLaunchTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.store = Store(root / "studio.sqlite3", [{
            "id": "mycohub", "name": "Test Studio", "repository": "https://example.test/hub",
            "allowedAgents": ["gemini"], "workspaceLink": {"path": str(root)},
        }], assignments_on_dispatch=True)
        self.directive_id = self.store.correspond("mycohub", {
            "kind": "directive", "agent": "gemini", "title": "Research R3",
            "scope": "Planning only", "body": "Produce an R3 plan.", "source": "Director",
        })
        self.store.approve_directive("mycohub", self.directive_id, {"revision": 1})

    def run_with(self, response):
        completed = subprocess.CompletedProcess(["agy"], 0, json.dumps(response), "")
        with patch("gemini_launch.shutil.which", return_value="agy"), patch(
            "gemini_launch.subprocess.run", return_value=completed
        ):
            return launch(self.store, "mycohub", self.directive_id, 1)

    def test_success_dispatches_once(self):
        receipt = self.run_with({
            "status": "SUCCESS", "response": "R3 plan", "conversation_id": "session-1",
            "usage": {"total_tokens": 12}, "denied_actions": [],
        })
        self.assertEqual(receipt["conversationId"], "session-1")
        self.assertEqual(self.store.workspace("mycohub")["directiveWorkflows"][0]["status"],
                         "manually-dispatched")
        with self.assertRaises(Conflict):
            self.run_with({"status": "SUCCESS", "response": "duplicate"})

    def test_denied_tool_does_not_dispatch(self):
        with self.assertRaisesRegex(Conflict, "did not complete"):
            self.run_with({
                "status": "SUCCESS", "response": "", "denied_actions": [{"action": "command"}],
            })
        self.assertEqual(self.store.workspace("mycohub")["directiveWorkflows"][0]["status"],
                         "approved-awaiting-dispatch")

    def test_authenticated_route_requires_retry_key(self):
        server = make_server(0, self.store, "createxp-hub")
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/session")
        token = json.loads(connection.getresponse().read())["token"]
        path = f"/api/workspaces/mycohub/directives/{self.directive_id}/launch-gemini"
        headers = {"Content-Type": "application/json", "X-MycoHub-Session": token,
                   "Origin": f"http://127.0.0.1:{server.server_port}"}
        body = json.dumps({"revision": 1})
        connection.request("POST", path, body, headers)
        rejected = connection.getresponse()
        self.assertEqual(rejected.status, 400)
        rejected.read()
        with patch("server.launch_gemini", return_value={"runId": "test-run"}) as runner:
            connection.request("POST", path, body, dict(headers, **{"Idempotency-Key": "gemini-test-run"}))
            response = connection.getresponse()
            self.assertEqual(response.status, 201)
            self.assertEqual(json.loads(response.read())["result"]["runId"], "test-run")
            runner.assert_called_once()


if __name__ == "__main__":
    unittest.main()
