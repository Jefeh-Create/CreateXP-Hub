"""Director playtest regressions. All records and quota samples are synthetic."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess

from store import Conflict, Store
from test_platform_phase1 import hub_configs
from test_stabilization import HttpBase


class DirectorPlaytest(HttpBase):
    project = "mycohub"

    def restricted(self):
        did = self.directive(agent="gpt")
        self.store.approve_directive(self.project, did, {"revision": 1})
        return dict(directiveId=did, revision=1, agent="gpt", confirmed=True,
                    recordedBy="director", qualification="Fixture design review qualification")

    def dispatch(self, body, **extra):
        return self.store.record_manual_dispatch(self.project, body["directiveId"],
            dict(revision=body["revision"], method="synthetic delivery", **extra))

    def test_permission_exact_revision_session_and_retry(self):
        body = self.restricted()
        _, call = self.client()
        url = "/api/workspaces/mycohub/studio/permission"
        self.assertEqual(call("POST", url, body, token="wrong")[0], 403)
        with self.assertRaises(Conflict):
            self.dispatch(body)
        for changes in (dict(agent="claude"), dict(agent="unregistered"), dict(revision=2),
                        dict(qualification=""), dict(confirmed=False), dict(recordedBy="gpt")):
            with self.assertRaises(ValueError):
                self.store.studio_write(self.project, "permission", dict(body, **changes))
        self.assertEqual(call("POST", url, body, key="permission-0001")[0], 201)
        self.assertTrue(call("POST", url, body, key="permission-0001")[1]["replayed"])
        view = Store(self.store.path, hub_configs(), True).workspace(self.project)
        self.assertNotIn("gpt", view["allowedAgents"])
        self.assertEqual(len(view["directiveWorkflows"][0]["permissions"]), 1)
        with self.assertRaises(Conflict):
            self.dispatch(body, recipient="codex")
        self.dispatch(body, recipient="gpt")
        self.dispatch(body, recipient="gpt")
        self.assertEqual([x["owner"] for x in self.store.workspace(self.project)["hubWorkItems"]], ["gpt"])
        with self.assertRaises(Conflict):
            self.dispatch(self.restricted())

    def test_revision_and_hold_do_not_inherit_permission(self):
        body = self.restricted()
        self.store.studio_write(self.project, "permission", body)
        did = body["directiveId"]
        self.store.edit_directive(self.project, did, dict(agent="gpt", title="New", revision=1,
                                  scope="Synthetic", body="Synthetic", evidence=[]))
        self.store.approve_directive(self.project, did, {"revision": 2})
        with self.assertRaises(Conflict):
            self.dispatch(dict(body, revision=2))
        self.store.studio_write(self.project, "hold", dict(body, revision=2, state="deferred", reason="fixture"))
        with self.assertRaises(Conflict):
            self.store.studio_write(self.project, "permission", dict(body, revision=2))

    def test_conservation_and_qualification_still_gate_authorized_recipient(self):
        body = self.restricted()
        now = datetime.now(timezone.utc)
        self.store.studio_write(self.project, "permission", body)
        self.store.record_capacity_observation(dict(provider="fixture", account="pool", agent="gpt",
            usageConsumed=90, usageUnit="%", window="weekly", observedAt=now.isoformat(),
            resetsAt=(now+timedelta(hours=1)).isoformat(), source="fixture"))
        with self.assertRaisesRegex(ValueError, "directorOverride"):
            self.dispatch(body)
        self.store.record_project_status(self.project, dict(agent="gpt", assignment="Synthetic",
            availability="available", eligibility="ineligible", observedAt=now.isoformat(), source="test"))
        with self.assertRaisesRegex(Conflict, "ineligible"):
            self.dispatch(body, directorOverride="fixture")

    def test_availability_consistent_across_views(self):
        self.store.set_availability("copilot", dict(state="offline", note="fixture"))
        self.store.set_availability("codex", dict(state="available", note="fixture"))
        crew = {i["agent"]: i for i in self.store.studio()["crew"]}
        for agent in ("copilot", "codex"):
            now = crew[agent]["availabilityNow"]
            self.assertEqual(now, self.store.agent_office(agent)["availabilityNow"])
            self.assertEqual(now, self.store.workspace(self.project)["availability"][agent])

    def test_render_blocker_milestone_and_resource_states(self):
        task = self.dispatched()
        self.store.create_checkpoint(self.project, dict(taskId=task, owner="copilot", branch="fixture",
            revision="r1", completed="fixture", outstanding="fixture", blocker="Missing fixture approval",
            nextAction="Review synthetic scope", evidence=["fixture"]))
        view = self.store.workspace(self.project)
        blocker = next(x for x in self.store.needs_you() if x["kind"] == "blocker")
        self.assertEqual((blocker["project"], blocker["agent"]), ("mycohub", "copilot"))
        self.assertIn("hub-desk", blocker["href"])
        now = datetime.now(timezone.utc)
        for agent in ("codex", "gpt"):
            self.store.record_capacity_observation(dict(provider="Synthetic", account="pool", agent=agent,
                usageConsumed=4.32, usageUnit="%", window="weekly", observedAt=(now-timedelta(days=1)).isoformat(),
                resetsAt=(now-timedelta(hours=1)).isoformat(), source="fixture", model="sample", kind="manual"))
        resources = self.store.workspace(self.project)["resources"]
        window = next(w for w in resources["windows"] if w["provider"] == "Synthetic")
        self.assertEqual(window["members"], ["codex", "gpt"])
        self.assertEqual((window["freshness"], window["policy"]), ("expired", "unknown"))
        module = (Path(__file__).resolve().parents[2]/"js/views/studio.js").as_uri()
        script = """
import {deskBlockers, decisionPanel, presence, resourcePolicy} from 'MODULE';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const [v, r] = JSON.parse(fs.readFileSync(0,'utf8'));
for (const text of ['Missing fixture approval','Review synthetic scope','copilot',v.name,'Director decision'])
  assert.ok(deskBlockers(v).includes(text));
v.hubWorkItems[0].status='accepted';
assert.equal(deskBlockers(v),'');
for (const [state,mode] of Object.entries({available:'ready',busy:'working',limit:'blocked',offline:'offline',unknown:'idle'}))
  assert.equal(presence({state})[0],mode);
for(const flag of ['expired','stale']) assert.equal(presence({state:'available',[flag]:true})[0],'idle');
assert.match(resourcePolicy(r), /95.68% remaining at observation/);
assert.match(resourcePolicy(r), /expired/);
const task={id:'fixture',title:'Synthetic',candidate:'a'.repeat(40),history:[{kind:'qa',outcome:'pass'}]};
v.tasks=[task];
const link=t=>'?candidate='+t.id+'#hub-desk';
assert.ok(!decisionPanel(v,link).includes(link(task)));
task.history.push({kind:'disposition',outcome:'accepted',recorded:new Date().toISOString()});
assert.ok(decisionPanel(v,link).includes(link(task)));
""".replace("MODULE", module)
        result = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps([view, resources]),
                                capture_output=True, encoding="utf8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
