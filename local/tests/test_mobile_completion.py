"""Studio-only operational closeout, using disposable records."""
from store import Store, Conflict
from test_stabilization import HttpBase
from test_platform_phase1 import hub_configs


class MobileCompletion(HttpBase):
    project = "mycohub"
    route = "/api/workspaces/mycohub/studio/complete"

    def setUp(self):
        super().setUp()
        self.task = self.dispatched()
        self.did = self.store.workspace(self.project)["hubWorkItems"][0]["source_directive_id"]
        self.body = dict(taskId=self.task, owner="copilot", recordedBy="director", confirmed=True,
                         noDeliverable=True, outcome="Phone test complete", evidence="test fixture")
        self.candidate = dict(id="example-candidate", title="Candidate", candidate="a"*40,
                              baseline="b"*40, source="fixture", evidence=["test"],
                              directiveId=self.did, directiveRevision=1)

    def ack(self):
        self.store.acknowledge_directive(self.project, self.did, dict(revision=1, agent="copilot"))

    def record(self, blocker=""):
        cp = self.store.create_checkpoint(self.project, dict(taskId=self.task, owner="copilot",
            branch="test", revision="r1", completed="tested", outstanding="review",
            blocker=blocker, nextAction="review", evidence=["test"]))
        self.body["checkpointId"] = cp["id"]
        return cp

    def close(self, **changes):
        return self.store.studio_write(self.project, "complete", dict(self.body, **changes))

    def test_confirmed_completion_persists_and_cannot_accept_or_resume(self):
        self.ack()
        self.record(" None. ")
        _, call = self.client()
        self.assertEqual(call("POST", self.route, self.body, token="wrong")[0], 403)
        for replay in (False, True):
            status, reply = call("POST", self.route, self.body, key="mobile-complete-01")
            self.assertEqual(status, 201, reply)
            self.assertEqual(bool(reply.get("replayed")), replay)
        db = Store(self.store.path, hub_configs(), True)
        item = db.workspace(self.project)["hubWorkItems"][0]
        self.assertEqual(item["status"], "completed")
        self.assertEqual(item["completion"]["outcome"], self.body["outcome"])
        self.assertNotIn("candidateId", item)
        self.assertEqual(sum(p["activeAssignments"] for p in db.studio()["portfolio"]), 0)
        self.assertEqual(len([r for r in db.activity() if r["category"] == "completion"]), 1)
        with self.assertRaises(Conflict):
            self.close()
        with self.assertRaises(Conflict):
            self.record()
        with self.assertRaises(Conflict):
            db.register_candidate(self.project, self.candidate)

    def test_requires_current_clear_checkpoint_and_confirmation(self):
        old = self.record()["id"]
        with self.assertRaises(Conflict):
            self.close()
        self.ack()
        self.record("None of the checks passed")
        self.assertTrue(any(n["kind"] == "blocker" for n in self.store.studio()["needsYou"]))
        with self.assertRaises(Conflict):
            self.close()
        for value in ("NONE", "n/a", "No blockers.", ""):
            self.assertEqual(self.record(value)["blocker"], "")
        self.assertFalse(any(n["kind"] == "blocker" for n in self.store.studio()["needsYou"]))
        for changes in (dict(checkpointId=old), dict(owner="codex")):
            with self.assertRaises(Conflict):
                self.close(**changes)
        for changes in (dict(confirmed=False), dict(recordedBy="copilot"), dict(noDeliverable=False),
                        dict(evidence=" "), dict(outcome="")):
            with self.assertRaises(ValueError):
                self.close(**changes)
        self.store.register_candidate(self.project, self.candidate)
        with self.assertRaisesRegex(Conflict, "candidate QA"):
            self.close()

    def test_incomplete_restore_warns_without_reopening_or_inventing_receipt(self):
        self.ack()
        self.record()
        with self.store.transaction() as db:
            db.execute("UPDATE hub_work_items SET status='completed' WHERE workspace=? AND id=?",
                       (self.project, self.task))
        view = self.store.studio()
        self.assertTrue(any("receipt missing" in n["detail"] for n in view["needsYou"]))
        self.assertEqual(self.store.assignments()[0]["status"], "completed")
        self.assertNotIn("completion", self.store.workspace(self.project)["hubWorkItems"][0])
        self.assertFalse(any(e["category"] == "completion" for e in self.store.activity()))
        self.store.agent_office("copilot")
        with self.assertRaises(Conflict):
            self.record()

    def test_ack_source_and_dispatch_history(self):
        self.assertTrue(any("Acknowledgement is pending." in e["detail"] for e in self.store.activity()))
        self.store.acknowledge_directive(self.project, self.did, dict(revision=1, agent="copilot",
            recordedBy="copilot", note="Entered by the director."))
        ack = self.store.workspace(self.project)["hubWorkItems"][0]["acknowledgement"]
        self.assertEqual(ack["recordedBy"], "copilot")
        self.assertFalse(any("Acknowledgement is pending." in e["detail"] for e in self.store.activity()))

    def test_director_reporter_and_execution_hold(self):
        self.ack()
        self.assertEqual(self.store.workspace(self.project)["hubWorkItems"][0]["acknowledgement"]["recordedBy"], "director")
        self.record()
        self.store.studio_write(self.project, "runs", dict(taskId=self.task, owner="copilot",
            state="running", branch="fixture", runRef="fixture", evidence="fixture"))
        with self.assertRaises(Conflict):
            self.close()

    def test_closed_assignment_rejects_followup_and_changed_retry(self):
        self.ack()
        self.record()
        _, call = self.client()
        self.assertEqual(call("POST", self.route, self.body, key="same-mobile-key")[0], 201)
        self.assertEqual(call("POST", self.route, dict(self.body,outcome="changed"), key="same-mobile-key")[0], 409)
        with self.assertRaises(Conflict):
            self.store.authorize_successor(self.project, dict(taskId=self.task, agent="codex", source="fixture"))
        with self.assertRaises(Conflict):
            self.store.resume_packet(self.project, self.task, "http://localhost")
        with self.assertRaises(Conflict):
            self.store.hand_off_to_backup(self.project, self.task, dict(reason="fixture"))
        with self.assertRaises(Conflict):
            self.store.transfer_checkpoint(self.project, self.body["checkpointId"], dict(successor="codex", reason="fixture"))
        with self.assertRaises(Conflict):
            self.store.studio_write(self.project, "runs", dict(taskId=self.task, owner="copilot",
                state="running", branch="fixture", runRef="fixture", evidence="fixture"))

    def test_concurrent_close_and_checkpoint_have_one_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        self.ack()
        self.record()
        payload = self.body.copy()
        gate = Barrier(2)
        def race(action):
            gate.wait(timeout=10)
            try:
                action()
                return "saved"
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(race, [lambda: self.store.studio_write(self.project, "complete", payload), self.record]))
        self.assertCountEqual(results, ["saved", "conflict"])
        with self.store.transaction() as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchone()[0], "ok")
            self.assertFalse(db.execute("pragma foreign_key_check").fetchall())
