"""CXP-FINAL-01. Disposable Studio stores and mock launchers only."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
import json
from pathlib import Path
import subprocess

from server import launch_backup_session
from store import Conflict
from test_stabilization import HttpBase


class Conservation(HttpBase):
    def setUp(self):
        super().setUp()
        self.now = datetime.now(timezone.utc)
        self.reset = (self.now + timedelta(hours=2)).isoformat()

    def sample(self, minutes=-2, **changes):
        obs = dict(provider="TEST", account="shared", agent="codex", kind="verified",
                   usageConsumed=95, usageUnit="%", window="weekly", model="fixture",
                   observedAt=(self.now + timedelta(minutes=minutes)).isoformat(),
                   resetsAt=self.reset, source="Synthetic fixture")
        return self.store.record_capacity_observation(dict(obs, **changes))

    def policy(self):
        return self.store.workspace("mycohub")["resources"]

    def test_95_verified_then_1_estimate_preserves_shared_reserve_and_dispatch(self):
        self.sample()
        self.assertEqual(self.policy()["heldAgents"], ["codex"])
        self.sample(-1, agent="gpt", kind="estimate", usageConsumed=1)
        policy = self.policy()
        self.assertEqual(policy["heldAgents"], ["codex", "gpt"])
        row = policy["windows"][0]
        self.assertEqual((row["kind"], row["usage_consumed"], row["policy"]), ("estimate", 1, "reserve"))
        evidence, = row["reserveEvidence"]
        self.assertEqual((evidence["kind"], evidence["usage_consumed"]), ("verified", 95))
        did = self.directive(agent="codex")
        self.store.approve_directive("mycohub", did, {"revision": 1})
        body = dict(revision=1, method="SYNTHETIC only")
        with self.assertRaisesRegex(ValueError, "directorOverride"):
            self.store.record_manual_dispatch("mycohub", did, body)
        self.store.record_manual_dispatch("mycohub", did, dict(body, directorOverride="Test exception"))
        self.assertEqual(self.policy()["heldAgents"], ["codex", "gpt"])

    def test_render_distinguishes_report_and_retained_evidence(self):
        self.sample()
        self.sample(-1, agent="gpt", kind="estimate", usageConsumed=1)
        url = (Path(__file__).resolve().parents[2] / "js/views/studio.js").as_uri()
        script = """
import {resourcePolicy} from 'MODULE';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const html = resourcePolicy(JSON.parse(fs.readFileSync(0,'utf8')));
assert.match(html,/estimate .*1 % consumed/);
assert.match(html,/Reserve retained from verified .*95 % consumed/);
"""
        subprocess.run(["node", "--input-type=module", "-e", script.replace("MODULE", url)],
                       input=json.dumps(self.policy()), text=True, check=True)

    def test_lower_quality_equal_time_expired_and_future_cannot_release(self):
        self.sample()
        for changes in (dict(kind="unknown"), dict(kind="manual"), dict(usageUnit="tokens"),
                        dict(usageConsumed=None), dict(resetsAt=None), dict(minutes=3),
                        dict(minutes=-2), dict(resetsAt=self.now.isoformat())):
            with self.subTest(changes=changes):
                self.sample(**{"minutes": -1, "usageConsumed": 1, **changes})
                self.assertIn("codex", self.policy()["heldAgents"])

    def test_verified_reduction_is_window_specific_and_compares_real_instants(self):
        self.sample()
        self.sample(window="short", usageConsumed=85)
        offset = timezone(timedelta(hours=-6))
        newer = (self.now - timedelta(minutes=1)).astimezone(offset).isoformat()
        self.sample(observedAt=newer, usageConsumed=7)
        self.assertIn("codex", self.policy()["heldAgents"])
        self.sample(-1, window="short", usageConsumed=8)
        self.assertEqual(self.policy()["heldAgents"], [])
        self.assertTrue(self.policy()["modelOptions"])

    def test_aged_breach_survives_until_own_reset_without_implying_headroom(self):
        self.sample(-8*1440, resetsAt=(self.now+timedelta(minutes=5)).isoformat())
        self.sample(-1, kind="estimate", usageConsumed=1)
        self.assertIn("codex", self.policy()["heldAgents"])
        with patch("studio_ops.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.now + timedelta(minutes=5)
            self.assertEqual(self.policy()["heldAgents"], [])
            self.assertFalse(self.policy()["modelOptions"])

    def test_unverified_or_noncurrent_window_never_proves_headroom(self):
        for changes in (dict(kind="unknown"), dict(kind="manual"), dict(kind="estimate"),
                        dict(resetsAt=self.now.isoformat()), dict(resetsAt=None),
                        dict(minutes=-8*1440), dict(minutes=2)):
            with self.subTest(changes=changes):
                account = str(changes)
                self.sample(account=account, window="short", usageConsumed=1)
                self.sample(account=account, usageConsumed=1, **changes)
                self.assertFalse(self.policy()["modelOptions"])

    def hold_backup(self):
        self.sample(agent="claude")
        self.sample(-1, kind="estimate", usageConsumed=1, agent="gpt")

    def test_transfer_and_handoff_blocked_before_ownership_change(self):
        task = self.dispatched()
        checkpoint = self.checkpoint(task, limit=True)
        self.hold_backup()
        with self.assertRaisesRegex(Conflict, "conservation"):
            self.store.transfer_checkpoint("mycohub", checkpoint["id"], dict(successor="claude", reason="Test"))
        server, call = self.client()
        server.session_launcher = Mock()
        status, reply = call("POST", f"/api/workspaces/mycohub/assignments/{task}/handoff",
                             dict(reason="Test"), key="fixture-reserve-handoff")
        self.assertEqual(status, 409, reply)
        self.assertIn("conservation", reply["error"])
        server.session_launcher.assert_not_called()
        self.assertEqual(self.store.workspace("mycohub")["hubWorkItems"][0]["owner"], "copilot")

    def test_relaunch_and_deferred_effects_recheck_after_transfer(self):
        task = self.dispatched()
        self.checkpoint(task, limit=True)
        transfer = self.store.hand_off_to_backup("mycohub", task, dict(reason="Test"))
        self.hold_backup()
        server, call = self.client()
        server.session_launcher = Mock()
        status, reply = call("POST", f"/api/workspaces/mycohub/assignments/{task}/launch-session",
                             {}, key="fixture-reserve-relaunch")
        self.assertEqual(status, 409, reply)
        self.assertIn("conservation", reply["error"])
        with patch("server.shutil.which", return_value="fixture.exe"):
            for trigger in ("handoff", "relaunch"):
                result = launch_backup_session(server, "mycohub", task, transfer["id"], trigger)
                self.assertEqual(result["status"], "failed")
                self.assertIn("Conservation", result["detail"])
        server.session_launcher.assert_not_called()
