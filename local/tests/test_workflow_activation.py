from datetime import datetime, timedelta, timezone
from test_platform_phase1 import PlatformBase, hub_configs
from store import Conflict, Store


class WorkflowActivation(PlatformBase):
    def test_held_revision_needs_revision_and_execution_requires_receipt(self):
        work = "mycohub"
        did = self.directive(agent="codex")
        self.store.approve_directive(work,did,{"revision":1})
        self.store.studio_write(work,"hold",dict(directiveId=did, revision=1,state="deferred",reason="Wait for scope"))
        with self.assertRaises(Conflict):
            self.store.record_manual_dispatch(work,did,dict(revision=1,method="fixture"))
        self.store.edit_directive(work,did,dict(revision=1,agent="codex",title="Fixture 2",body="Scope",scope="Scope",evidence=[]))
        self.store.approve_directive(work,did,{"revision":2})
        assignment = self.store.record_manual_dispatch(work,did,dict(revision=2,method="fixture"))["assignment"]
        report = dict(taskId=assignment,owner="codex",runRef="fixture-1",branch="test/integration",state="running",evidence="fixture")
        with self.assertRaises(Conflict):
            self.store.studio_write(work,"runs",report)
        self.store.acknowledge_directive(work,did,dict(revision=2,agent="codex"))
        self.store.studio_write(work,"runs",report)
        other = self.dispatched(agent="copilot")
        oid = int(other.split("-")[1])
        self.store.acknowledge_directive(work,oid,dict(revision=1,agent="copilot"))
        with self.assertRaises(Conflict):
            self.store.studio_write(work,"runs",dict(report,taskId=other,owner="copilot"))
        office = self.store.agent_office("codex")
        start = office["assignments"][0]["reportedRun"]
        self.store.studio_write(work,"runs",dict(report,state="interrupted",expectedRun=start["id"]))
        with self.assertRaises(Conflict):
            self.store.studio_write(work,"runs",dict(report,state="finished",expectedRun=start["id"]))
        self.store.studio_write(work,"runs",dict(report,taskId=other,owner="copilot"))
        data = Store(self.store.path, hub_configs(), True).workspace(work)
        self.assertEqual(next(i for i in data["hubWorkItems"] if i["id"]==assignment)["runs"][0]["state"],"interrupted")
        self.assertEqual(len(data["decisions"]),2)

    def test_conditional_acceptance_requires_evidence_and_records_history(self):
        candidate = dict(id="condition",title="Fixture",candidate="c"*40,baseline="b"*40,author="codex",
                         reviewer="buffy",source="fixture",evidence=["fixture"])
        self.store.register_candidate("mycohub",candidate)
        def save(kind,outcome,rev,**extra):
            self.store.record("mycohub","condition",dict(kind=kind,outcome=outcome,revision=rev,
                candidate=candidate["candidate"],note="fixture only",**extra))
        save("handoff","sent",0)
        save("qa","conditional-pass",1,severity="low",scope="fixture",results="pass",actions="close condition")
        with self.assertRaises(ValueError):
            save("disposition","accepted",2)
        save("disposition","accepted",2,conditionsEvidence="fixture verification")
        task = self.store.workspace("mycohub")["tasks"][0]
        self.assertEqual(task["history"][-1]["conditionsEvidence"],"fixture verification")
        self.assertEqual(self.store.agent_office("buffy")["submissions"][0]["state"],"accepted")

    def test_shared_reserve_holds_dispatch_and_separates_estimates(self):
        now = datetime.now(timezone.utc)
        obs = dict(provider="fixture",account="Pool A",usageConsumed=92,usageUnit="%",window="weekly",
                   observedAt=now.isoformat(), resetsAt=(now+timedelta(days=1)).isoformat(),source="fixture",model="test")
        self.store.record_capacity_observation(dict(obs,agent="gpt",kind="verified"))
        self.store.record_capacity_observation(dict(obs,agent="codex",kind="estimate",window="short",usageConsumed=0))
        did = self.directive(agent="codex")
        self.store.approve_directive("mycohub",did,{"revision":1})
        body = dict(revision=1,method="fixture")
        with self.assertRaises(ValueError):
            self.store.record_manual_dispatch("mycohub",did,body)
        self.store.record_manual_dispatch("mycohub",did,dict(body,directorOverride="Fixture decision"))
        self.store.studio_write("mycohub","threshold",dict(percent="94",source="fixture decision"))
        r = self.store.workspace("mycohub")["resources"]
        self.assertEqual(r["heldAgents"],[])
        self.assertEqual(r["modelOptions"],[])
