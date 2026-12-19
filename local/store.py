"""SQLite workflow and append-only evidence for the local Phase 1 pilot."""
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
import json
import re
import sqlite3
import threading
import uuid

import studio_ops
import operations
from operations import OperationsMixin


class Conflict(ValueError):
    pass


AGENTS = {
    "claude": "Claude Code", "codex": "Codex", "gemini": "Gemini",
    "copilot": "GitHub Copilot", "gpt": "GPT",
}
# The Create XP crew shown on the Operations Dashboard. Hydrogen has no Hub records yet (the record
# tables only accept AGENTS), so its card says so instead of inventing a state.
CREW = (("claude", "Claudius"), ("copilot", "Copilot"), ("codex", "Codex / Dot"),
        ("gemini", "Gemini"), ("hydrogen", "Hydrogen"))
MANIFEST_FIELDS = ("manifestVersion", "owner", "colour", "allowedAgents", "backup",
                   "tracker", "workRules", "site")
OPEN_DIRECTIVE_STATES = ("draft", "needs-approval", "approved-awaiting-dispatch", "dispatch-failed")


class Store(OperationsMixin):
    def __init__(self, path, configs, assignments_on_dispatch=False):
        self.path = path
        self._transaction_local = threading.local()
        # Create XP Hub opens a cross-project assignment when a directive is dispatched.
        # The original MycoHub service keeps its existing dispatch semantics.
        self.assignments_on_dispatch = assignments_on_dispatch
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2, 3, 4, 5, 6):
                raise ValueError("Unsupported database version")
            if version == 6 and not self.assignments_on_dispatch:
                raise ValueError("Create XP Hub database cannot be opened as MycoHub")
            db.execute("""CREATE TABLE IF NOT EXISTS workspaces (
                id TEXT PRIMARY KEY, config TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                workspace TEXT REFERENCES workspaces(id), id TEXT, config TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'draft', revision INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                workspace TEXT, task TEXT, revision INTEGER, recorded TEXT NOT NULL,
                prior TEXT NOT NULL, state TEXT NOT NULL, record TEXT NOT NULL,
                PRIMARY KEY (workspace, task, revision),
                FOREIGN KEY (workspace, task) REFERENCES tasks(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS correspondence (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
                parent INTEGER REFERENCES correspondence(id), agent TEXT NOT NULL,
                kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
                source TEXT NOT NULL, recorded TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS directive_revisions (
                workspace TEXT NOT NULL REFERENCES workspaces(id),
                directive_id INTEGER NOT NULL REFERENCES correspondence(id),
                revision INTEGER NOT NULL CHECK (revision > 0),
                agent TEXT NOT NULL, title TEXT NOT NULL, scope TEXT NOT NULL,
                body TEXT NOT NULL, source TEXT NOT NULL, candidate_sha TEXT,
                evidence TEXT NOT NULL, actor TEXT NOT NULL, recorded TEXT NOT NULL,
                PRIMARY KEY (workspace, directive_id, revision))""")
            db.execute("""CREATE TABLE IF NOT EXISTS directive_events (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
                directive_id INTEGER NOT NULL REFERENCES correspondence(id), revision INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN
                    ('approved','manual-dispatch','acknowledged','engineering-handoff','dispatch-failed')),
                actor TEXT NOT NULL, recorded TEXT NOT NULL, dispatch_id TEXT UNIQUE,
                detail TEXT NOT NULL, candidate_id TEXT,
                FOREIGN KEY (workspace, directive_id, revision)
                    REFERENCES directive_revisions(workspace, directive_id, revision),
                FOREIGN KEY (workspace, candidate_id) REFERENCES tasks(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS github_sync_checks (
                workspace TEXT NOT NULL REFERENCES workspaces(id),
                repository TEXT NOT NULL, branch TEXT NOT NULL, checked_at TEXT NOT NULL,
                tip_sha TEXT,
                PRIMARY KEY (workspace, repository, branch))""")
            db.execute("""CREATE TABLE IF NOT EXISTS github_sync_previews (
                workspace TEXT NOT NULL REFERENCES workspaces(id),
                repository TEXT NOT NULL, branch TEXT NOT NULL, snapshot_id TEXT NOT NULL,
                checked_at TEXT NOT NULL, tip_sha TEXT, items TEXT NOT NULL,
                PRIMARY KEY (workspace, repository, branch), UNIQUE (snapshot_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS github_sync_applied (
                workspace TEXT NOT NULL REFERENCES workspaces(id),
                repository TEXT NOT NULL, sha TEXT NOT NULL, branch TEXT NOT NULL,
                title TEXT NOT NULL, parent_sha TEXT, author TEXT NOT NULL,
                committed_at TEXT NOT NULL, commit_url TEXT NOT NULL, applied_at TEXT NOT NULL,
                task_id TEXT,
                PRIMARY KEY (workspace, repository, sha),
                FOREIGN KEY (workspace, task_id) REFERENCES tasks(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS capacity_observations (
                id INTEGER PRIMARY KEY,
                seed_key TEXT UNIQUE,
                agent TEXT NOT NULL CHECK (agent IN ('claude','codex','gemini','copilot','gpt')),
                provider TEXT NOT NULL, account TEXT NOT NULL, usage_consumed REAL,
                usage_unit TEXT, window_label TEXT, resets_at TEXT, source TEXT NOT NULL,
                observed_at TEXT NOT NULL, recorded_at TEXT NOT NULL,
                CHECK (usage_consumed IS NULL OR usage_consumed >= 0),
                CHECK (usage_consumed IS NULL OR (usage_unit IS NOT NULL AND usage_unit != '')))""")
            db.execute("""CREATE TABLE IF NOT EXISTS hub_work_items (
                workspace TEXT NOT NULL REFERENCES workspaces(id), id TEXT NOT NULL,
                title TEXT NOT NULL, source_workspace TEXT NOT NULL,
                source_directive_id INTEGER, source_revision INTEGER,
                owner TEXT NOT NULL CHECK (owner IN ('claude','codex','gemini','copilot','gpt')),
                branch TEXT, revision TEXT, status TEXT NOT NULL,
                PRIMARY KEY (workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS agent_project_status (
                id INTEGER PRIMARY KEY, seed_key TEXT UNIQUE,
                workspace TEXT NOT NULL REFERENCES workspaces(id), task_id TEXT,
                agent TEXT NOT NULL CHECK (agent IN ('claude','codex','gemini','copilot','gpt')),
                assignment TEXT NOT NULL, availability TEXT NOT NULL CHECK
                    (availability IN ('available','busy','unavailable','unknown')),
                eligibility TEXT NOT NULL CHECK
                    (eligibility IN ('eligible','ineligible','unknown')),
                source TEXT NOT NULL, observed_at TEXT NOT NULL, recorded_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS task_authorizations (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
                task_id TEXT NOT NULL, agent TEXT NOT NULL
                    CHECK (agent IN ('claude','codex','gemini','copilot','gpt')),
                role TEXT NOT NULL CHECK (role IN ('owner','successor','reviewer')),
                source TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL,
                UNIQUE (workspace, task_id, agent, role),
                FOREIGN KEY (workspace, task_id) REFERENCES hub_work_items(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS hub_checkpoints (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, task_id TEXT NOT NULL,
                owner TEXT NOT NULL CHECK (owner IN ('claude','codex','gemini','copilot','gpt')),
                branch TEXT NOT NULL, revision TEXT NOT NULL, completed TEXT NOT NULL,
                outstanding TEXT NOT NULL, blocker TEXT NOT NULL, next_action TEXT NOT NULL,
                evidence TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL,
                FOREIGN KEY (workspace, task_id) REFERENCES hub_work_items(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS checkpoint_transfers (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, task_id TEXT NOT NULL,
                checkpoint_id INTEGER NOT NULL UNIQUE REFERENCES hub_checkpoints(id),
                previous_owner TEXT NOT NULL, successor TEXT NOT NULL,
                authorization_id INTEGER NOT NULL REFERENCES task_authorizations(id),
                availability_id INTEGER NOT NULL REFERENCES agent_project_status(id),
                reason TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL,
                FOREIGN KEY (workspace, task_id) REFERENCES hub_work_items(workspace, id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS session_launches (
                id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, task_id TEXT NOT NULL,
                transfer_id INTEGER REFERENCES checkpoint_transfers(id),
                agent TEXT NOT NULL CHECK (agent IN ('claude','codex','gemini','copilot','gpt')),
                session_id TEXT, session_name TEXT NOT NULL, packet_path TEXT NOT NULL,
                working_directory TEXT, trigger TEXT NOT NULL CHECK (trigger IN ('handoff','relaunch')),
                status TEXT NOT NULL CHECK (status IN ('launched','failed')), detail TEXT NOT NULL,
                launched_at TEXT NOT NULL,
                FOREIGN KEY (workspace, task_id) REFERENCES hub_work_items(workspace, id))""")
            for table in ("capacity_observations", "agent_project_status",
                          "task_authorizations", "hub_checkpoints", "checkpoint_transfers",
                          "session_launches"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_update
                    BEFORE UPDATE ON {table} BEGIN
                        SELECT RAISE(ABORT, 'Hub history is append-only');
                    END""")
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete
                    BEFORE DELETE ON {table} BEGIN
                        SELECT RAISE(ABORT, 'Hub history is append-only');
                    END""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS directive_approval_once
                ON directive_events(workspace, directive_id, revision) WHERE kind='approved'""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS directive_manual_dispatch_once
                ON directive_events(workspace, directive_id, revision) WHERE kind='manual-dispatch'""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS directive_candidate_handoff_once
                ON directive_events(workspace, directive_id, revision, candidate_id)
                WHERE kind='engineering-handoff' AND candidate_id IS NOT NULL""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS directive_revisions_no_update
                BEFORE UPDATE ON directive_revisions BEGIN
                    SELECT RAISE(ABORT, 'Directive revisions are append-only');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS directive_revisions_no_delete
                BEFORE DELETE ON directive_revisions BEGIN
                    SELECT RAISE(ABORT, 'Directive revisions are append-only');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS directive_events_no_update
                BEFORE UPDATE ON directive_events BEGIN
                    SELECT RAISE(ABORT, 'Directive events are append-only');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS directive_events_no_delete
                BEFORE DELETE ON directive_events BEGIN
                    SELECT RAISE(ABORT, 'Directive events are append-only');
                END""")
            for row in db.execute("SELECT * FROM correspondence WHERE kind='directive'"):
                db.execute("""INSERT OR IGNORE INTO directive_revisions
                    (workspace,directive_id,revision,agent,title,scope,body,source,candidate_sha,
                     evidence,actor,recorded) VALUES (?,?,1,?,?,?,?,?,NULL,'[]','director',?)""",
                    (row["workspace"], row["id"], row["agent"], row["title"], row["body"],
                     row["body"], row["source"], row["recorded"]))
            if self.assignments_on_dispatch:
                # Create XP Hub only (the MycoHub profile's schema is unchanged):
                # one acknowledgement per dispatched revision, and replay receipts that make a
                # retried write (same Idempotency-Key) return its first result instead of a copy.
                db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS directive_acknowledged_once
                    ON directive_events(workspace, directive_id, revision) WHERE kind='acknowledged'""")
                db.execute("""CREATE TABLE IF NOT EXISTS request_receipts (
                    key TEXT PRIMARY KEY, route TEXT NOT NULL, response TEXT NOT NULL,
                    recorded TEXT NOT NULL, body_hash TEXT)""")
                if "body_hash" not in {row[1] for row in db.execute("PRAGMA table_info(request_receipts)")}:
                    db.execute("ALTER TABLE request_receipts ADD COLUMN body_hash TEXT")
                # Agent availability events, role routing and acknowledgement starts (operations.py).
                operations.create_tables(db)
                studio_ops.create_tables(db)
            db.execute(f"PRAGMA user_version = {6 if self.assignments_on_dispatch else 5}")
            for config in configs:
                # Create XP Hub's project registry files are authoritative for project settings
                # (workspace links, standing backup), so they refresh on start. MycoHub keeps
                # its original insert-once behaviour.
                db.execute("INSERT INTO workspaces VALUES (?, ?) ON CONFLICT(id) DO "
                           + ("UPDATE SET config=excluded.config" if self.assignments_on_dispatch
                              else "NOTHING"),
                           (config["id"], json.dumps({k:v for k,v in config.items()
                               if k not in ("tasks", "workItems", "authorizations",
                                            "projectStatuses", "capacityObservations")})))
                if self.assignments_on_dispatch:
                    studio_ops.seed_decisions(db, config["id"])
                for task in config.get("tasks", []):
                    self.validate_task(task)
                    db.execute("INSERT OR IGNORE INTO tasks (workspace,id,config) VALUES (?,?,?)",
                               (config["id"], task["id"], json.dumps(task)))
                for item in config.get("workItems", []):
                    db.execute("""INSERT OR IGNORE INTO hub_work_items
                        (workspace,id,title,source_workspace,source_directive_id,source_revision,
                         owner,branch,revision,status) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (config["id"], item["id"], item["title"], item["sourceWorkspace"],
                         item.get("sourceDirectiveId"), item.get("sourceRevision"), item["owner"],
                         item.get("branch"), item.get("revision"), item.get("status", "active")))
                for authorization in config.get("authorizations", []):
                    db.execute("""INSERT OR IGNORE INTO task_authorizations
                        (workspace,task_id,agent,role,source,actor,recorded_at)
                        VALUES (?,?,?,?,?,'director',?)""",
                        (config["id"], authorization["taskId"], authorization["agent"],
                         authorization["role"], authorization["source"],
                         datetime.now(timezone.utc).isoformat()))
                for status in config.get("projectStatuses", []):
                    db.execute("""INSERT OR IGNORE INTO agent_project_status
                        (seed_key,workspace,task_id,agent,assignment,availability,eligibility,
                         source,observed_at,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (status["seedKey"], config["id"], status.get("taskId"), status["agent"],
                         status["assignment"], status["availability"], status["eligibility"],
                         status["source"], status["observedAt"],
                         datetime.now(timezone.utc).isoformat()))
                for observation in config.get("capacityObservations", []):
                    db.execute("""INSERT OR IGNORE INTO capacity_observations
                        (seed_key,agent,provider,account,usage_consumed,usage_unit,window_label,
                         resets_at,source,observed_at,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (observation["seedKey"], observation["agent"], observation["provider"],
                         observation.get("account", "Not recorded"), observation.get("usageConsumed"),
                         observation.get("usageUnit"), observation.get("window"),
                         observation.get("resetsAt"), observation["source"],
                         observation["observedAt"], datetime.now(timezone.utc).isoformat()))

    @staticmethod
    def validate_task(task):
        if not isinstance(task.get("id"), str) or not re.fullmatch("[a-z0-9-]{1,80}", task["id"]):
            raise ValueError("A task id must use lowercase letters, numbers, and hyphens")
        for field in ("candidate", "baseline"):
            value = task.get(field)
            if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
                raise ValueError("A full commit SHA is required")
        if (not isinstance(task.get("author"), str) or not task["author"].strip() or len(task["author"]) > 80
                or not isinstance(task.get("reviewer"), str) or not task["reviewer"].strip() or len(task["reviewer"]) > 80
                or task["author"].strip().casefold() == task["reviewer"].strip().casefold()):
            raise ValueError("The reviewer must be independent of the author")
        evidence = task.get("evidence")
        if evidence is not None and (not isinstance(evidence, list) or not evidence
                or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in evidence)):
            raise ValueError("At least one evidence reference of 1 to 500 characters is required")

    @contextmanager
    def transaction(self):
        active = getattr(self._transaction_local, "db", None)
        if active is not None:
            yield active
            return
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            self._transaction_local.db = db
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()
            finally:
                self._transaction_local.db = None

    def workspace(self, workspace):
        with self.transaction() as db:
            row = db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()
            if not row:
                raise KeyError("Workspace not found")
            data = json.loads(row["config"])
            correspondence = [dict(item) for item in db.execute(
                "SELECT * FROM correspondence WHERE workspace=? ORDER BY id DESC", (workspace,))]
            data["correspondence"] = correspondence
            data["tasks"] = []
            for item in db.execute("SELECT * FROM tasks WHERE workspace=? ORDER BY id", (workspace,)):
                history = db.execute("SELECT * FROM events WHERE workspace=? AND task=? ORDER BY revision",
                                     (workspace, item["id"]))
                data["tasks"].append(dict(json.loads(item["config"]), state=item["state"],
                    revision=item["revision"], history=[dict(json.loads(event["record"]),
                    revision=event["revision"], recorded=event["recorded"], prior=event["prior"],
                    state=event["state"]) for event in history]))
            data["directiveWorkflows"] = []
            for directive in (item for item in correspondence if item["kind"] == "directive"):
                revisions = []
                for revision in db.execute("""SELECT * FROM directive_revisions
                    WHERE workspace=? AND directive_id=? ORDER BY revision""",
                    (workspace, directive["id"])):
                    record = dict(revision)
                    record["evidence"] = json.loads(record["evidence"])
                    revisions.append(record)
                events = [dict(event) for event in db.execute("""SELECT * FROM directive_events
                    WHERE workspace=? AND directive_id=? ORDER BY id""",
                    (workspace, directive["id"]))]
                current = revisions[-1]
                current_events = [event for event in events if event["revision"] == current["revision"]]
                if any(event["kind"] == "dispatch-failed" for event in current_events):
                    status = "dispatch-failed"
                elif any(event["kind"] in ("acknowledged", "engineering-handoff") for event in current_events):
                    status = "acknowledged"
                elif any(event["kind"] == "manual-dispatch" for event in current_events):
                    status = "manually-dispatched"
                elif any(event["kind"] == "approved" for event in current_events):
                    status = "approved-awaiting-dispatch"
                elif any(event["kind"] == "approved" for event in events):
                    status = "needs-approval"
                else:
                    status = "draft"
                legacy_dispatches = [item for item in correspondence
                    if item["kind"] == "dispatch" and item["parent"] == directive["id"]]
                workflow = {
                    "id": directive["id"], "agent": current["agent"], "status": status,
                    "currentRevision": current["revision"], "revisions": revisions,
                    "events": events, "legacyDispatches": legacy_dispatches,
                }
                if self.assignments_on_dispatch:
                    hold = db.execute("SELECT state,reason FROM studio_holds WHERE workspace=? AND directive_id=? AND revision=?", (workspace,directive["id"],current["revision"])).fetchone()
                    workflow["decisions"] = [dict(row) for row in db.execute(
                        "SELECT revision,state,reason FROM studio_holds WHERE workspace=? AND directive_id=? ORDER BY revision",
                        (workspace,directive["id"]))]
                    if hold:
                        workflow.update(status=hold["state"], holdReason=hold["reason"])
                    workflow["routes"] = [dict(row) for row in db.execute("""SELECT * FROM directive_routes
                        WHERE workspace=? AND directive_id=? ORDER BY id""", (workspace, directive["id"]))]
                    recipient, route = self._recipient(db, workspace, directive["id"], current["revision"], current["agent"])
                    workflow["recipient"], workflow["routing"] = recipient, route
                    workflow["permissions"] = [dict(r) for r in db.execute(
                        "SELECT * FROM studio_permissions WHERE workspace=? AND directive_id=? ORDER BY revision,recorded",
                        (workspace, directive["id"]))]
                    workflow["restricted"] = bool(data.get("allowedAgents") and recipient not in data["allowedAgents"]
                        and not self._permission(db, workspace, directive["id"], current["revision"], recipient))
                data["directiveWorkflows"].append(workflow)
            data["githubSync"] = self._github_sync_view(db, workspace, data)
            data["teamCapacity"] = self._team_capacity_view(db)
            data["projectStatuses"] = self._project_status_view(db, workspace)
            data["hubWorkItems"] = self._hub_work_items_view(db, workspace)
            if self.assignments_on_dispatch:
                data["decisions"] = [dict(row) for row in db.execute(
                    "SELECT * FROM studio_decisions WHERE workspace=? ORDER BY id DESC",(workspace,))]
                data["resources"] = studio_ops.resources(db)
                data["availability"] = {agent: self._availability(db, agent) for agent in AGENTS}
                for entry in data["teamCapacity"]:
                    observation = entry["observation"]
                    if observation:
                        source = db.execute("SELECT kind,model FROM studio_capacity_sources WHERE observation=?",
                                            (observation["id"],)).fetchone()
                        observation.update(dict(source) if source else {"kind": "manual", "model": ""})
                for item in data["hubWorkItems"]:
                    item["runs"] = studio_ops.runs(db, workspace, item["id"])
            return data

    @staticmethod
    def _permission(db, workspace, did, rev, agent):
        return db.execute("""SELECT 1 FROM studio_permissions
            WHERE workspace=? AND directive_id=? AND revision=? AND agent=?""",
            (workspace, did, rev, agent)).fetchone()

    @staticmethod
    def _check_qualification(db, workspace, did, rev, agent):
        for task in (None, f"directive-{did}-r{rev}"):
            status = db.execute("""SELECT eligibility FROM agent_project_status
                WHERE workspace=? AND task_id IS ? AND agent=?
                ORDER BY observed_at DESC,id DESC LIMIT 1""", (workspace, task, agent)).fetchone()
            if status and status["eligibility"] == "ineligible":
                raise Conflict("Recipient marked ineligible. Review the project qualification record in Agents first.")

    def _authorize_recipient(self, db, workspace, request):
        did, rev = request.get("directiveId"), request.get("revision")
        agent = request.get("agent")
        if type(did) is not int or type(rev) is not int or not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Select a registered agent and an exact directive revision")
        if request.get("confirmed") is not True or request.get("recordedBy") != "director":
            raise ValueError("Director confirmation and qualification evidence are required")
        reason = studio_ops.field(request, "qualification")
        workflow = next((w for w in self.workspace(workspace)["directiveWorkflows"] if w["id"] == did), None)
        if not workflow or workflow["currentRevision"] != rev or workflow["recipient"] != agent:
            raise Conflict("Recipient or revision changed. Review the current directive.")
        if workflow["status"] != "approved-awaiting-dispatch" or not workflow["restricted"]:
            raise Conflict("Only an approved, restricted and unsent revision can be authorized")
        self._check_qualification(db, workspace, did, rev, agent)
        db.execute("INSERT INTO studio_permissions VALUES(?,?,?,?,?,?,?)",
                   (workspace, did, rev, agent, reason, "director", studio_ops.now()))
        return {"directiveId": did, "revision": rev, "agent": agent}

    def studio_write(self, workspace, action, request):
        if not self.assignments_on_dispatch or not isinstance(request, dict):
            raise ValueError("Expected a Studio record")
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id=?", (workspace,)).fetchone():
                raise KeyError("Workspace not found")
            if action == "permission":
                return self._authorize_recipient(db, workspace, request)
            if action == "complete":
                return self._complete_operations(db, workspace, request)
            if action == "runs":
                return studio_ops.record_run(self, db, workspace, request)
            if action == "decisions":
                return studio_ops.record_decision(db, workspace, request)
            if action == "threshold":
                return studio_ops.set_threshold(db, request)
            if action == "hold":
                return studio_ops.hold(db, workspace, request)
            raise KeyError("Unknown Studio action")

    def _complete_operations(self, db, workspace, request):
        task_id = studio_ops.field(request, "taskId", 160)
        outcome = studio_ops.field(request, "outcome", 2000)
        evidence = studio_ops.field(request, "evidence", 1000)
        checkpoint = request.get("checkpointId")
        if (type(checkpoint) is not int or request.get("confirmed") is not True
                or request.get("recordedBy") != "director" or request.get("noDeliverable") is not True):
            raise ValueError("Director confirmation of operational work with no software deliverable is required")
        item = next((i for i in self._hub_work_items_view(db, workspace) if i["id"] == task_id), None)
        if not item:
            raise KeyError("Assignment not found")
        latest = item["latestCheckpoint"]
        if item.get("candidateId"):
            raise Conflict("Use the candidate QA and Director review workflow")
        if (item["status"] != "checkpointed" or not latest or latest["id"] != checkpoint
                or latest["owner"] != item["owner"] or item["owner"] != request.get("owner")):
            raise Conflict("Reload and review the latest checkpoint and owner")
        if not item["acknowledgement"] or latest["blocker"] or item["handoffReady"]:
            raise Conflict("Resolve pending acknowledgment, blocker or handoff first")
        if studio_ops.active_run(db, workspace, task_id):
            raise Conflict("Record the execution outcome first")
        recorded = studio_ops.now()
        db.execute("""INSERT INTO studio_completions
            (workspace,task_id,checkpoint_id,outcome,evidence,actor,recorded)
            VALUES (?,?,?,?,?,'director',?)""", (workspace, task_id, checkpoint, outcome, evidence, recorded))
        db.execute("UPDATE hub_work_items SET status='completed' WHERE workspace=? AND id=?", (workspace, task_id))
        return {"taskId": task_id, "status": "completed", "recorded": recorded}

    def projects(self):
        with self.transaction() as db:
            projects = []
            for row in db.execute("SELECT id,config FROM workspaces"):
                config = json.loads(row["config"])
                project = {
                    "id": row["id"], "name": config.get("name", row["id"]),
                    "description": config.get("description", ""),
                    "repository": config.get("repository", ""),
                    "defaultBranch": config.get("defaultBranch", "main"),
                    "projectOrder": config.get("projectOrder", 0 if row["id"] == "undergrowth" else 100),
                    "workspaceLink": config.get("workspaceLink"),
                }
                # Connector manifest v1 fields (Create XP Hub projects only). MycoHub's own
                # workspace seeds have no manifest, so its project list is unchanged.
                if config.get("manifestVersion"):
                    project["manifest"] = {key: config.get(key) for key in MANIFEST_FIELDS}
                projects.append(project)
            return sorted(projects, key=lambda project: (project["projectOrder"], project["name"]))

    def assignments(self):
        """Every project's assignments, for the cross-project Create XP Hub overview."""
        with self.transaction() as db:
            names = {row["id"]: json.loads(row["config"]).get("name", row["id"])
                     for row in db.execute("SELECT id,config FROM workspaces")}
            result = []
            for workspace in sorted(names):
                for item in self._hub_work_items_view(db, workspace):
                    latest = item["latestCheckpoint"]
                    result.append({
                        "project": workspace, "projectName": names[workspace], "id": item["id"],
                        "title": item["title"], "owner": item["owner"], "status": item["status"],
                        "branch": item["branch"], "revision": item["revision"],
                        "sourceWorkspace": item["source_workspace"],
                        "sourceDirectiveId": item["source_directive_id"],
                        "sourceRevision": item["source_revision"],
                        "checkpointCount": len(item["checkpoints"]),
                        "latestCheckpoint": latest, "transfers": item["transfers"],
                        "handoffReady": item["handoffReady"], "backup": item["backup"],
                        "dispatch": item.get("dispatch"),
                    })
            return result

    # ---------------------------------------------------------------- Create XP platform views
    # Read-only aggregations over the records above. They never write, so every rule enforced
    # by the record methods (exact-revision approval, append-only history, director-confirmed
    # handoff) is untouched.

    def _all_workspaces(self, project=None):
        ids = [item["id"] for item in self.projects()]
        if project is not None:
            if project not in ids:
                raise KeyError("Project not found")
            ids = [project]
        return [self.workspace(workspace_id) for workspace_id in ids]

    @staticmethod
    def _href(project, view, **params):
        query = "&".join([f"project={project}"] + [f"{key}={value}" for key, value in params.items()])
        return f"?{query}#{view}"

    def needs_you(self, workspaces=None):
        """Everything waiting on the director, across all projects, oldest first."""
        items = []
        for data in workspaces if workspaces is not None else self._all_workspaces():
            project, name = data["id"], data.get("name", data["id"])
            for workflow in data["directiveWorkflows"]:
                if workflow["status"] not in OPEN_DIRECTIVE_STATES:
                    continue
                revision = workflow["revisions"][-1]
                events = [event for event in workflow["events"] if event["revision"] == revision["revision"]]
                routing = workflow.get("routing")
                recipient = workflow.get("recipient", revision["agent"])
                if workflow["status"] == "approved-awaiting-dispatch":
                    kind, action = "dispatch-directive", "Send it and record the dispatch"
                    since = next(event["recorded"] for event in events if event["kind"] == "approved")
                    if routing and routing["kind"] in ("auto", "director") and recipient != revision["agent"]:
                        action = f"Ready to send to {AGENTS.get(recipient, recipient)}"
                    elif routing and routing["kind"] == "none":
                        kind = "no-one-available"
                        action = f"No one available for {routing['role'].replace('-', ' ')}"
                elif workflow["status"] == "dispatch-failed":
                    kind, action = "dispatch-failed", "Dispatch failed: decide how to resend"
                    since = next(event["recorded"] for event in events if event["kind"] == "dispatch-failed")
                else:
                    kind, action = "approve-directive", ("Approve revision" if workflow["status"] == "draft"
                                                         else "Approve the new revision")
                    since = revision["recorded"]
                detail = f"Directive #{workflow['id']}, revision {revision['revision']} for {AGENTS.get(recipient, recipient)}"
                if kind == "dispatch-directive" and workflow.get("restricted"):
                    kind, action = "permission", "Check qualifications and authorize this recipient"
                elif kind == "dispatch-directive" and recipient in data.get("resources", {}).get("heldAgents", []):
                    kind, action = "permission", "Review conservation hold before sending"
                if routing and recipient != revision["agent"]:
                    detail += f" (addressed to {AGENTS.get(revision['agent'], revision['agent'])})"
                items.append({
                    "kind": kind, "project": project, "projectName": name, "agent": recipient,
                    "addressedTo": revision["agent"], "routing": routing if workflow["status"] == "approved-awaiting-dispatch" else None,
                    "title": revision["title"], "action": action,
                    "detail": detail,
                    "since": since, "href": self._href(project, "hub-directives", directive=workflow["id"]),
                    # For inline actions on the Operations Dashboard (approve / record dispatch).
                    "directive": workflow["id"], "revision": revision["revision"],
                })
            for item in data["hubWorkItems"]:
                cp = item["latestCheckpoint"]
                if item.get("completionIssue"):
                    items.append(dict(kind="blocker", project=project, projectName=name, agent=item["owner"],
                                      title=item["title"], detail=item["completionIssue"],
                                      since=cp["recorded_at"] if cp else None, action="Review completion history",
                                      href=self._href(project, "hub-tasks", work=item["id"])))
                    continue
                if (self.assignments_on_dispatch and item["status"] not in ("accepted", "completed") and cp and cp["blocker"]
                        and cp["owner"] == item["owner"] and not item["handoffReady"]
                        and not any(t["checkpoint_id"] == cp["id"] for t in item["transfers"])):
                    items.append(dict(kind="blocker", project=project, projectName=name, agent=item["owner"],
                                      title=item["title"], detail=cp["blocker"], since=cp["recorded_at"],
                                      action="Review next step: " + cp["next_action"],
                                      href=self._href(project, "hub-desk", work=item["id"])))
                if not item["handoffReady"]:
                    continue
                backup = item["backup"] or {}
                items.append({
                    "kind": "handoff-ready", "project": project, "projectName": name, "agent": item["owner"],
                    "title": item["title"], "action": f"Hand off to {'Claudius' if backup.get('agent') == 'claude' else backup.get('agent')}",
                    "detail": f"{AGENTS.get(item['owner'], item['owner'])} reached its limit at checkpoint {item['latestCheckpoint']['revision']}",
                    "since": item["ownerStatus"]["recorded_at"],
                    "href": self._href(project, "hub-tasks", work=item["id"]),
                })
            for task in data["tasks"]:
                if task["state"] not in ("needs-disposition", "awaiting-approval"):
                    continue
                disposition = task["state"] == "needs-disposition"
                items.append({
                    "kind": "disposition" if disposition else "permission", "project": project,
                    "projectName": name, "agent": task.get("author"), "title": task.get("title", task["id"]),
                    "action": "Record your disposition" if disposition else "Human permission required",
                    "detail": f"Candidate {task['candidate'][:12]}",
                    "since": task["history"][-1]["recorded"] if task["history"] else "",
                    "href": self._href(project, "hub-desk" if disposition else "hub-tasks", candidate=task["id"]),
                })
        return sorted(items, key=lambda entry: entry["since"] or "")

    def studio(self):
        """Operations Dashboard: the director's queue, the crew and the project portfolio."""
        workspaces = self._all_workspaces()
        needs = self.needs_you(workspaces)
        statuses = [status for data in workspaces for status in data["projectStatuses"]]
        capacity = {entry["agent"]: entry for entry in (workspaces[0]["teamCapacity"] if workspaces else [])}
        work = [dict(item, project=data["id"], projectName=data.get("name", data["id"]))
                for data in workspaces for item in data["hubWorkItems"]]

        def last_touched(item):
            moments = [item["dispatch"]["recorded"] if item.get("dispatch") else ""]
            moments += [entry["recorded_at"] for entry in item["checkpoints"] + item["transfers"]]
            if item.get("completion"):
                moments.append(item["completion"]["recorded"])
            return max(moments)

        assignments = []
        for item in work:
            checkpoint = item["latestCheckpoint"]
            completion = item.get("completion")
            finalized = (item["status"] == "completed" and bool(completion)
                         or item["status"] == "accepted" and bool(item.get("candidateId")))
            assignments.append({
                "project": item["project"], "projectName": item["projectName"],
                "id": item["id"], "title": item["title"], "owner": item["owner"],
                "status": item["status"], "finalized": finalized,
                "recordIssue": item.get("completionIssue"),
                "branch": item["branch"], "revision": item["revision"],
                "candidateId": item.get("candidateId"),
                "awaitingAcknowledgement": bool(item["dispatch"] and not item["acknowledgement"]),
                "checkpoint": ({key: checkpoint[key] for key in
                               ("completed", "outstanding", "blocker", "next_action", "recorded_at")}
                               if checkpoint else None),
                "completion": ({"outcome": completion["outcome"], "recorded": completion["recorded"],
                                "actor": completion["actor"]} if completion else None),
                "updatedAt": last_touched(item),
                "href": self._href(item["project"], "hub-tasks", work=item["id"]),
            })

        crew = []
        for agent, name in CREW:
            owned = sorted((item for item in work if item["owner"] == agent and item["status"] not in ("accepted", "completed")), key=last_touched, reverse=True)
            checkpoints = [checkpoint["recorded_at"] for item in work for checkpoint in item["checkpoints"]
                           if checkpoint["owner"] == agent]
            status = max((entry for entry in statuses if entry["agent"] == agent),
                         key=lambda entry: (entry["observed_at"], entry["recorded_at"]), default=None)
            current = owned[0] if owned else None
            now = self.availability(agent) if self.assignments_on_dispatch else None
            legacy = {"available": "available", "busy": "busy", "limit": "unavailable", "offline": "unavailable"}
            crew.append({
                "agent": agent, "name": name, "connected": agent in AGENTS,
                "availability": ("unknown" if now["expired"] or now["stale"] else legacy.get(now["state"], "unknown")) if now else (status["availability"] if status else "unknown"),
                "availabilitySource": now["note"] if now else (status["source"] if status else None),
                "availabilityObserved": now["at"] if now else (status["observed_at"] if status else None),
                "availabilityStale": now["stale"] if now else (status["stale"] if status else None),
                "availabilityNow": now,
                "currentAssignment": {
                    "project": current["project"], "projectName": current["projectName"],
                    "id": current["id"], "title": current["title"], "status": current["status"],
                    "awaitingAcknowledgement": bool(current["dispatch"] and not current["acknowledgement"]),
                    "acknowledgedAt": (current["acknowledgement"] or {}).get("recorded"),
                    "start": (current["acknowledgement"] or {}).get("start"),
                    "branch": current["branch"], "revision": current["revision"],
                    "href": self._href(current["project"], "hub-tasks", work=current["id"]),
                } if current else None,
                "assignmentCount": len(owned),
                "lastCheckpoint": max(checkpoints) if checkpoints else None,
                "usage": capacity.get(agent),
            })
        portfolio = []
        for data in workspaces:
            items = data["hubWorkItems"]
            portfolio.append({
                "project": data["id"], "activeAssignments": sum(item["status"] not in ("accepted", "completed") for item in items),
                "handoffReady": sum(1 for item in items if item["handoffReady"]),
                "openDirectives": sum(1 for workflow in data["directiveWorkflows"]
                                      if workflow["status"] in OPEN_DIRECTIVE_STATES),
                "needsYou": sum(1 for entry in needs if entry["project"] == data["id"]),
                "board": {status: [{"id": item["id"], "title": item["title"], "owner": item["owner"],
                                    "branch": item["branch"], "revision": item["revision"],
                                    "handoffReady": item["handoffReady"],
                                    "awaitingAcknowledgement": bool(item["dispatch"] and not item["acknowledgement"]),
                                    "latestCheckpoint": (item["latestCheckpoint"] or {}).get("recorded_at"),
                                    "href": self._href(data["id"], "hub-tasks", work=item["id"])}
                                   for item in items if item["status"] == status]
                          for status in sorted({item["status"] for item in items})},
            })
        return {"needsYou": needs, "attention": len(needs), "crew": crew,
                "portfolio": portfolio, "assignments": assignments}

    ACTIVITY_CATEGORIES = ("directive", "approval", "dispatch", "checkpoint", "completion", "handoff", "session",
                           "availability", "qa", "return")

    def activity(self, project=None, agent=None, limit=200):
        """One newest-first stream of everything recorded across projects."""
        if agent is not None and agent not in AGENTS and agent != "director":
            raise ValueError("Choose a known agent or director")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Limit must be between 1 and 1000")
        stream = []

        def add(data, key, category, at, title, detail, agents, actor, href):
            stream.append({
                "id": f"{data['id']}:{key}", "project": data["id"],
                "projectName": data.get("name", data["id"]), "category": category, "at": at or "",
                "title": title, "detail": detail, "agents": [a for a in agents if a],
                "actor": actor, "href": href,
            })

        for data in self._all_workspaces(project):
            pid = data["id"]
            for workflow in data["directiveWorkflows"]:
                did = workflow["id"]
                href = self._href(pid, "hub-directives", directive=did)
                by_revision = {revision["revision"]: revision for revision in workflow["revisions"]}
                for revision in workflow["revisions"]:
                    add(data, f"directive:{did}:r{revision['revision']}", "directive", revision["recorded"],
                        f"Directive #{did} {'filed' if revision['revision'] == 1 else 'revised'}: {revision['title']}",
                        f"Revision {revision['revision']} for {AGENTS.get(revision['agent'], revision['agent'])}",
                        [revision["agent"]], revision["actor"], href)
                for route in workflow.get("routes", []):
                    title = {"auto": f"Directive #{did} routed automatically to {AGENTS.get(route['to_agent'], route['to_agent'])}",
                             "director": f"Directive #{did} assigned to {AGENTS.get(route['to_agent'], route['to_agent'])}",
                             "undo": f"Directive #{did} routing undone",
                             "none": f"Directive #{did}: no one available"}[route["kind"]]
                    add(data, f"route:{route['id']}", "dispatch", route["recorded"], title, route["reason"],
                        [route["from_agent"], route["to_agent"]], route["actor"] if route["actor"] != "hub" else "hub", href)
                acknowledged = {e["revision"] for e in workflow["events"] if e["kind"] == "acknowledged"}
                for event in workflow["events"]:
                    detail = event["detail"]
                    if event["kind"] == "manual-dispatch" and event["revision"] in acknowledged:
                        detail = detail.removesuffix(" Acknowledgement is pending.")
                    recipient = by_revision.get(event["revision"], {}).get("agent")
                    category, title = {
                        "approved": ("approval", "Directive approved"),
                        "manual-dispatch": ("dispatch", "Directive dispatched"),
                        "acknowledged": ("dispatch", "Dispatch acknowledged"),
                        "engineering-handoff": ("handoff", "Engineering handoff returned"),
                        "dispatch-failed": ("dispatch", "Dispatch failed"),
                    }[event["kind"]]
                    add(data, f"directive-event:{event['id']}", category, event["recorded"],
                        f"{title}: #{did}, revision {event['revision']}", detail,
                        [recipient, event["actor"]], event["actor"], href)
            for entry in data["correspondence"]:
                if entry["kind"] in ("research", "review", "implementation", "dispatch"):
                    add(data, f"correspondence:{entry['id']}",
                        "dispatch" if entry["kind"] == "dispatch" else "return", entry["recorded"],
                        f"{entry['kind'].capitalize()} filed: {entry['title']}", entry["source"] or "",
                        [entry["agent"]], entry["agent"],
                        self._href(pid, f"office-{entry['agent']}"))
            for task in data["tasks"]:
                for event in task["history"]:
                    category = {"qa": "qa", "handoff": "handoff", "disposition": "approval"}.get(event.get("kind"), "qa")
                    add(data, f"task:{task['id']}:r{event['revision']}", category, event["recorded"],
                        f"{task.get('title', task['id'])}: {event.get('outcome', '').replace('-', ' ')}",
                        event.get("note", ""), [event.get("attributedTo"), event.get("actor")],
                        event.get("actor"), self._href(pid, "hub-desk", candidate=task["id"]))
            for item in data["hubWorkItems"]:
                href = self._href(pid, "hub-tasks", work=item["id"])
                if item.get("completion"):
                    receipt = item["completion"]
                    add(data, f"completion:{item['id']}", "completion", receipt["recorded"],
                        f"Operational work completed: {item['title']}",
                        f"{receipt['outcome']} · {receipt['evidence']}", [item["owner"], "director"], "director", href)
                for checkpoint in item["checkpoints"]:
                    add(data, f"checkpoint:{checkpoint['id']}", "checkpoint", checkpoint["recorded_at"],
                        f"Checkpoint: {item['title']}",
                        f"{checkpoint['branch']} @ {checkpoint['revision']} · Next: {checkpoint['next_action']}",
                        [checkpoint["owner"], checkpoint["actor"]], checkpoint["actor"], href)
                for transfer in item["transfers"]:
                    add(data, f"transfer:{transfer['id']}", "handoff", transfer["recorded_at"],
                        f"Handoff confirmed: {item['title']}",
                        f"{AGENTS.get(transfer['previous_owner'])} → {AGENTS.get(transfer['successor'])} · {transfer['reason']}",
                        [transfer["previous_owner"], transfer["successor"], transfer["actor"]],
                        transfer["actor"], href)
                for launch in item["sessionLaunches"]:
                    add(data, f"session:{launch['id']}", "session", launch["launched_at"],
                        f"Session {'opened' if launch['status'] == 'launched' else 'not opened'}: {item['title']}",
                        launch["detail"], [launch["agent"]], "director", href)
                for status in item["statusHistory"]:
                    add(data, f"status:{status['id']}", "availability", status["recorded_at"],
                        f"{AGENTS.get(status['agent'])} {status['availability']}: {item['title']}",
                        status["source"], [status["agent"]], "director", href)
        if agent is not None:
            stream = [entry for entry in stream if agent in entry["agents"]]
        stream.sort(key=lambda entry: entry["at"], reverse=True)
        return stream[:limit]

    @staticmethod
    def _is_stale(observed_at):
        try:
            observed = date.fromisoformat(observed_at[:10])
        except (TypeError, ValueError):
            return True
        return (datetime.now(timezone.utc).date() - observed).days > 7

    @classmethod
    def _team_capacity_view(cls, db):
        observations = {}
        for row in db.execute("""SELECT * FROM capacity_observations
                ORDER BY observed_at DESC,id DESC"""):
            observations.setdefault(row["agent"], dict(row))
        result = []
        for agent in AGENTS:
            observation = observations.get(agent)
            stale = bool(observation and cls._is_stale(observation["observed_at"]))
            status = ("stale" if stale else "unknown"
                      if not observation or observation["usage_consumed"] is None else "current")
            result.append({"agent": agent, "observation": observation, "status": status})
        return result

    @staticmethod
    def _project_status_view(db, workspace):
        latest = {}
        for row in db.execute("""SELECT * FROM agent_project_status
                WHERE workspace=? ORDER BY observed_at DESC,id DESC""", (workspace,)):
            item = dict(row)
            item["stale"] = Store._is_stale(item["observed_at"])
            latest.setdefault((row["task_id"], row["agent"]), item)
        return list(latest.values())

    @staticmethod
    def _latest_assignment_candidate(db, item):
        return db.execute("""SELECT t.id,t.state FROM directive_events e
            JOIN tasks t ON t.workspace=e.workspace AND t.id=e.candidate_id
            WHERE e.workspace=? AND e.directive_id=? AND e.revision=?
            AND e.kind='engineering-handoff' ORDER BY e.id DESC LIMIT 1""",
            (item["source_workspace"], item["source_directive_id"], item["source_revision"])).fetchone()

    @classmethod
    def _require_open_assignment(cls, db, item):
        if item["status"] == "completed":
            raise Conflict("Operational work is complete. File a new directive to resume.")
        candidate = cls._latest_assignment_candidate(db, item)
        if candidate and candidate["state"] == "accepted":
            raise Conflict("This assignment is accepted; register a new candidate before resuming work")

    @staticmethod
    def _ack_reporter(event):
        # The immutable event stores the reporter in the server-generated prefix.
        # Never infer attribution from a free-text note.
        agent = event["actor"]
        name = AGENTS.get(agent)
        if name:
            prefix = f"{name} confirmed it received revision {event['revision']}. Entered by "
            for who, label in (("director", "the director"), (agent, name)):
                if event["detail"].startswith(prefix + label + "."):
                    return who
        return None

    @classmethod
    def _hub_work_items_view(cls, db, workspace):
        items = []
        for row in db.execute("SELECT * FROM hub_work_items WHERE workspace=? ORDER BY id", (workspace,)):
            item = dict(row)
            # Use the newest linked candidate, retaining all historical records.
            linked = cls._latest_assignment_candidate(db, item)
            if linked:
                item["candidateId"] = linked["id"]
                item["status"] = {"awaiting-response": "awaiting-qa",
                                  "needs-disposition": "awaiting-director",
                                  "accepted": "accepted", "revision-requested": "revision-requested",
                                  "rejected": "rejected"}.get(linked["state"], item["status"])
            if item["status"] == "completed":
                receipt = db.execute("""SELECT c.* FROM studio_completions c
                    JOIN hub_checkpoints p ON p.id=c.checkpoint_id
                      AND p.workspace=c.workspace AND p.task_id=c.task_id
                    WHERE c.workspace=? AND c.task_id=?""", (workspace, item["id"])).fetchone()
                # Never fabricate evidence or reopen a closed item on a partial restore.
                if receipt is None:
                    item["completionIssue"] = "Completion receipt missing or inconsistent. Review the backup before trusting this assignment."
                else:
                    item["completion"] = dict(receipt)
            item["checkpoints"] = []
            for checkpoint in db.execute("""SELECT * FROM hub_checkpoints
                    WHERE workspace=? AND task_id=? ORDER BY id""", (workspace, item["id"])):
                record = dict(checkpoint)
                record["evidence"] = json.loads(record["evidence"])
                record["blocker"] = cls._normalize_blocker(record["blocker"])
                item["checkpoints"].append(record)
            item["latestCheckpoint"] = item["checkpoints"][-1] if item["checkpoints"] else None
            dispatch = db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='manual-dispatch'""",
                (item["source_workspace"], item["source_directive_id"],
                 item["source_revision"])).fetchone() if item["source_directive_id"] else None
            item["dispatch"] = dict(dispatch) if dispatch else None
            # A dispatch only means the packet was sent; delivery needs the recipient's acknowledgement.
            acknowledgement = db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='acknowledged'""",
                (item["source_workspace"], item["source_directive_id"],
                 item["source_revision"])).fetchone() if item["source_directive_id"] else None
            item["acknowledgement"] = dict(acknowledgement) if acknowledgement else None
            if acknowledgement:
                item["acknowledgement"]["recordedBy"] = cls._ack_reporter(acknowledgement)
            if acknowledgement and db.execute("""SELECT name FROM sqlite_master
                    WHERE type='table' AND name='acknowledgement_starts'""").fetchone():
                item["acknowledgement"]["start"] = OperationsMixin._start(None, db, item["source_workspace"],
                    item["source_directive_id"], item["source_revision"])
            item["transfers"] = [dict(transfer) for transfer in db.execute("""SELECT *
                FROM checkpoint_transfers WHERE workspace=? AND task_id=? ORDER BY id""",
                (workspace, item["id"]))]
            item["authorizations"] = [dict(authorization) for authorization in db.execute("""
                SELECT * FROM task_authorizations WHERE workspace=? AND task_id=? ORDER BY id""",
                (workspace, item["id"]))]
            backup = cls._project_backup(db, workspace)
            item["backup"] = backup
            owner_status = db.execute("""SELECT * FROM agent_project_status WHERE workspace=?
                AND task_id=? AND agent=? ORDER BY observed_at DESC,id DESC LIMIT 1""",
                (workspace, item["id"], item["owner"])).fetchone()
            item["ownerStatus"] = dict(owner_status) if owner_status else None
            item["sessionLaunches"] = [dict(row) for row in db.execute("""SELECT * FROM
                session_launches WHERE workspace=? AND task_id=? ORDER BY id""", (workspace, item["id"]))]
            item["statusHistory"] = [dict(row) for row in db.execute("""SELECT * FROM
                agent_project_status WHERE workspace=? AND task_id=? ORDER BY id""",
                (workspace, item["id"]))]
            latest = item["latestCheckpoint"]
            item["handoffReady"] = bool(
                item["status"] not in ("accepted", "completed") and backup and latest and backup["agent"] != item["owner"] and latest["owner"] == item["owner"]
                and not any(t["checkpoint_id"] == latest["id"] for t in item["transfers"])
                and owner_status and owner_status["availability"] == "unavailable")
            item["eligibleSuccessors"] = []
            for authorization in item["authorizations"]:
                if authorization["role"] != "successor":
                    continue
                status = db.execute("""SELECT * FROM agent_project_status
                    WHERE workspace=? AND task_id=? AND agent=? ORDER BY observed_at DESC,id DESC LIMIT 1""",
                    (workspace, item["id"], authorization["agent"])).fetchone()
                if (status and not cls._is_stale(status["observed_at"])
                        and status["availability"] == "available" and status["eligibility"] == "eligible"):
                    item["eligibleSuccessors"].append({
                        "agent": authorization["agent"],
                        "authorizationId": authorization["id"],
                        "authorizationSource": authorization["source"],
                        "availabilityId": status["id"],
                        "assignment": status["assignment"],
                        "source": status["source"],
                        "observedAt": status["observed_at"],
                        "reason": (f"Authorized as successor by {authorization['source']}; "
                                   f"available and eligible for this task as of {status['observed_at']}."),
                    })
            items.append(item)
        return items

    @staticmethod
    def _github_sync_view(db, workspace, data):
        repository = data.get("repository", "")
        default_branch = data.get("defaultBranch", "main")
        check = db.execute("""SELECT repository,branch,checked_at,tip_sha
            FROM github_sync_checks WHERE workspace=? ORDER BY checked_at DESC LIMIT 1""",
            (workspace,)).fetchone()
        applied = []
        tasks_by_sha = {
            json.loads(row["config"])["candidate"]: json.loads(row["config"])["id"]
            for row in db.execute("SELECT config FROM tasks WHERE workspace=?", (workspace,))
        }
        for row in db.execute("""SELECT * FROM github_sync_applied
            WHERE workspace=? ORDER BY applied_at DESC, sha""", (workspace,)):
            item = dict(row)
            item["task_id"] = item["task_id"] or tasks_by_sha.get(item["sha"])
            applied.append(item)
        latest_applied = applied[0] if applied else None
        preview = db.execute("""SELECT * FROM github_sync_previews
            WHERE workspace=? ORDER BY checked_at DESC LIMIT 1""", (workspace,)).fetchone()
        latest_preview = None
        if preview:
            items = json.loads(preview["items"])
            tracked_shas = {item["sha"] for item in applied}
            for item in items:
                task_id = tasks_by_sha.get(item["sha"])
                item["status"] = "already-tracked" if item["sha"] in tracked_shas or task_id else "new"
                item["task_id"] = task_id
            latest_preview = dict(snapshotId=preview["snapshot_id"], repository=preview["repository"],
                branch=preview["branch"], checkedAt=preview["checked_at"],
                tipSha=preview["tip_sha"], items=items)
        return {
            "repository": repository,
            "defaultBranch": default_branch,
            "lastCheck": dict(check) if check else None,
            "lastApplied": latest_applied,
            "applied": applied,
            "latestPreview": latest_preview,
        }

    @staticmethod
    def validate_github_branch(branch):
        if (not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,254}", branch)
                or ".." in branch or "//" in branch or branch.endswith(("/", "."))):
            raise ValueError("Choose a valid GitHub branch name")
        return branch

    @staticmethod
    def _validate_github_items(items):
        if not isinstance(items, list) or len(items) > 50:
            raise ValueError("GitHub preview must contain at most 50 commits")
        validated = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Invalid GitHub commit in preview")
            sha, title, parent_sha = item.get("sha"), item.get("title"), item.get("parentSha")
            author, committed_at, commit_url = (
                item.get("author"), item.get("committedAt"), item.get("url"))
            if not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{40}", sha):
                raise ValueError("GitHub commit SHA must be a full lowercase SHA")
            if not isinstance(title, str) or not title.strip() or len(title) > 200:
                raise ValueError("GitHub commit title must be 1 to 200 characters")
            if parent_sha is not None and (not isinstance(parent_sha, str)
                    or not re.fullmatch("[a-f0-9]{40}", parent_sha)):
                raise ValueError("GitHub parent SHA must be a full lowercase SHA")
            if not isinstance(author, str) or not author.strip() or len(author) > 200:
                raise ValueError("GitHub commit author must be 1 to 200 characters")
            if not isinstance(committed_at, str) or not committed_at.strip() or len(committed_at) > 64:
                raise ValueError("GitHub commit timestamp is invalid")
            if (not isinstance(commit_url, str) or len(commit_url) > 500
                    or not commit_url.startswith("https://github.com/")):
                raise ValueError("GitHub commit URL is invalid")
            validated.append({
                "sha": sha, "title": title.strip(), "parentSha": parent_sha,
                "author": author.strip(), "committedAt": committed_at,
                "url": commit_url,
            })
        if len({item["sha"] for item in validated}) != len(validated):
            raise ValueError("GitHub preview contains duplicate commits")
        return validated

    def save_github_preview(self, workspace, repository, branch, items):
        branch = self.validate_github_branch(branch)
        items = self._validate_github_items(items)
        snapshot_id = uuid.uuid4().hex
        checked_at = datetime.now(timezone.utc).isoformat()
        tip_sha = items[0]["sha"] if items else None
        with self.transaction() as db:
            workspace_row = db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()
            if not workspace_row:
                raise KeyError("Workspace not found")
            configured_repository = json.loads(workspace_row["config"]).get("repository")
            if repository != configured_repository:
                raise Conflict("Repository does not match the configured UnderGrowth repository")
            db.execute("""INSERT INTO github_sync_checks
                (workspace,repository,branch,checked_at,tip_sha) VALUES (?,?,?,?,?)
                ON CONFLICT(workspace,repository,branch) DO UPDATE SET
                checked_at=excluded.checked_at,tip_sha=excluded.tip_sha""",
                (workspace, repository, branch, checked_at, tip_sha))
            db.execute("""INSERT INTO github_sync_previews
                (workspace,repository,branch,snapshot_id,checked_at,tip_sha,items)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(workspace,repository,branch) DO UPDATE SET
                snapshot_id=excluded.snapshot_id,checked_at=excluded.checked_at,
                tip_sha=excluded.tip_sha,items=excluded.items""",
                (workspace, repository, branch, snapshot_id, checked_at, tip_sha, json.dumps(items)))
            return dict(snapshotId=snapshot_id, repository=repository, branch=branch,
                checkedAt=checked_at, tipSha=tip_sha, items=items)

    def cancel_github_preview(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        snapshot_id = request.get("snapshotId")
        if not isinstance(snapshot_id, str) or not re.fullmatch("[a-f0-9]{32}", snapshot_id):
            raise ValueError("Choose a valid GitHub preview")
        with self.transaction() as db:
            cursor = db.execute("""DELETE FROM github_sync_previews
                WHERE workspace=? AND snapshot_id=?""", (workspace, snapshot_id))
            return dict(cancelled=cursor.rowcount == 1)

    def apply_github_selection(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        branch = self.validate_github_branch(request.get("branch"))
        snapshot_id = request.get("snapshotId")
        selected = request.get("selected")
        if not isinstance(snapshot_id, str) or not re.fullmatch("[a-f0-9]{32}", snapshot_id):
            raise ValueError("Choose a valid GitHub preview")
        if (not isinstance(selected, list) or not selected or len(selected) > 50
                or any(not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{40}", sha)
                       for sha in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("Select one or more distinct GitHub commits")
        with self.transaction() as db:
            config_row = db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()
            if not config_row:
                raise KeyError("Workspace not found")
            repository = json.loads(config_row["config"]).get("repository")
            preview = db.execute("""SELECT * FROM github_sync_previews
                WHERE workspace=? AND repository=? AND branch=? AND snapshot_id=?""",
                (workspace, repository, branch, snapshot_id)).fetchone()
            if not preview:
                raise Conflict("This preview expired or was canceled. Sync again before applying.")
            preview_items = {item["sha"]: item for item in json.loads(preview["items"])}
            if any(sha not in preview_items for sha in selected):
                raise Conflict("Selection is not part of this preview. Refresh and retry.")
            tasks_by_sha = {}
            for row in db.execute("SELECT id,config FROM tasks WHERE workspace=?", (workspace,)):
                task = json.loads(row["config"])
                tasks_by_sha[task["candidate"]] = (row["id"], task)
            applied = []
            now = datetime.now(timezone.utc).isoformat()
            for sha in selected:
                existing = db.execute("""SELECT * FROM github_sync_applied
                    WHERE workspace=? AND repository=? AND sha=?""",
                    (workspace, repository, sha)).fetchone()
                if existing:
                    item = dict(existing)
                    task_pair = tasks_by_sha.get(sha)
                    if task_pair:
                        task_id, task_config = task_pair
                        if task_config.get("branchState") == "local-only":
                            task_config["branchState"] = "remote"
                            task_config["branch"] = branch
                            db.execute("UPDATE tasks SET config=? WHERE workspace=? AND id=?",
                                (json.dumps(task_config), workspace, task_id))
                        if not item["task_id"]:
                            db.execute("""UPDATE github_sync_applied SET task_id=?
                                WHERE workspace=? AND repository=? AND sha=?""",
                                (task_id, workspace, repository, sha))
                            item["task_id"] = task_id
                    item["status"] = "already-tracked"
                    applied.append(item)
                    continue
                item = preview_items[sha]
                task_pair = tasks_by_sha.get(sha)
                task_id = task_pair[0] if task_pair else None
                if task_pair:
                    task_config = task_pair[1]
                    if task_config.get("branchState") == "local-only":
                        task_config["branchState"] = "remote"
                        task_config["branch"] = branch
                        db.execute("UPDATE tasks SET config=? WHERE workspace=? AND id=?",
                            (json.dumps(task_config), workspace, task_id))
                db.execute("""INSERT INTO github_sync_applied
                    (workspace,repository,sha,branch,title,parent_sha,author,committed_at,
                     commit_url,applied_at,task_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (workspace, repository, sha, branch, item["title"], item["parentSha"],
                     item["author"], item["committedAt"], item["url"], now, task_id))
                applied.append(dict(workspace=workspace, repository=repository, sha=sha,
                    branch=branch, title=item["title"], parent_sha=item["parentSha"],
                    author=item["author"], committed_at=item["committedAt"], commit_url=item["url"],
                    applied_at=now, task_id=task_id, status="already-tracked" if task_id else "applied"))
            return {"applied": applied}

    @staticmethod
    def _directive_revision(request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        title, agent = request.get("title"), request.get("agent")
        scope, body, source = request.get("scope"), request.get("body"), request.get("source", "")
        candidate_sha = request.get("candidateSha") or None
        evidence = request.get("evidence", [])
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            raise ValueError("Enter a directive title of 1 to 160 characters")
        if not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose a directive recipient")
        if not isinstance(scope, str) or not scope.strip() or len(scope) > 4000:
            raise ValueError("Enter a directive scope of 1 to 4000 characters")
        if not isinstance(body, str) or not body.strip() or len(body) > 12000:
            raise ValueError("Enter directive instructions of 1 to 12000 characters")
        if not isinstance(source, str) or len(source) > 500:
            raise ValueError("Directive source exceeds its 500-character limit")
        if candidate_sha is not None and (not isinstance(candidate_sha, str)
                or not re.fullmatch("[a-f0-9]{40}", candidate_sha)):
            raise ValueError("Candidate SHA must be a full commit SHA")
        if not isinstance(evidence, list) or any(not isinstance(item, str)
                or not item.strip() or len(item) > 500 for item in evidence):
            raise ValueError("Evidence references must be 1 to 500 characters")
        evidence = [item.strip() for item in evidence]
        if candidate_sha and not evidence:
            raise ValueError("Attach at least one evidence reference to a candidate directive")
        return {
            "title": title.strip(), "agent": agent, "scope": scope.strip(),
            "body": body.strip(), "source": source.strip(), "candidate_sha": candidate_sha,
            "evidence": evidence,
        }

    @staticmethod
    def _append_directive_event(db, workspace, directive_id, revision, kind, actor,
                                detail, dispatch_id=None, candidate_id=None):
        recorded = datetime.now(timezone.utc).isoformat()
        cursor = db.execute("""INSERT INTO directive_events
            (workspace,directive_id,revision,kind,actor,recorded,dispatch_id,detail,candidate_id)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (workspace, directive_id, revision, kind, actor, recorded, dispatch_id, detail, candidate_id))
        return dict(id=cursor.lastrowid, workspace=workspace, directive_id=directive_id,
            revision=revision, kind=kind, actor=actor, recorded=recorded,
            dispatch_id=dispatch_id, detail=detail, candidate_id=candidate_id)

    def edit_directive(self, workspace, directive_id, request):
        expected = request.get("revision") if isinstance(request, dict) else None
        if type(expected) is not int or expected < 1:
            raise ValueError("Expected a directive revision")
        revision = self._directive_revision(request)
        with self.transaction() as db:
            directive = db.execute("""SELECT id,agent FROM correspondence
                WHERE workspace=? AND id=? AND kind='directive'""", (workspace, directive_id)).fetchone()
            if not directive:
                raise KeyError("Directive not found")
            current = db.execute("""SELECT MAX(revision) AS revision FROM directive_revisions
                WHERE workspace=? AND directive_id=?""", (workspace, directive_id)).fetchone()["revision"]
            if current != expected:
                raise Conflict("Directive changed. Reload it before editing.")
            next_revision = current + 1
            db.execute("""INSERT INTO directive_revisions
                (workspace,directive_id,revision,agent,title,scope,body,source,candidate_sha,
                 evidence,actor,recorded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (workspace, directive_id, next_revision, revision["agent"], revision["title"],
                 revision["scope"], revision["body"], revision["source"], revision["candidate_sha"],
                 json.dumps(revision["evidence"]), "director", datetime.now(timezone.utc).isoformat()))
            return dict(revision=next_revision, **revision)

    def approve_directive(self, workspace, directive_id, request):
        revision = request.get("revision") if isinstance(request, dict) else None
        if type(revision) is not int or revision < 1:
            raise ValueError("Expected a directive revision")
        with self.transaction() as db:
            if self.assignments_on_dispatch:
                studio_ops.ensure_released(db, workspace, directive_id, revision)
            existing = db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='approved'""",
                (workspace, directive_id, revision)).fetchone()
            if existing:
                return dict(existing)
            current = db.execute("""SELECT MAX(revision) AS revision FROM directive_revisions
                WHERE workspace=? AND directive_id=?""", (workspace, directive_id)).fetchone()
            if not current or current["revision"] is None:
                raise KeyError("Directive not found")
            if current["revision"] != revision:
                raise Conflict("Only the current directive revision can be approved")
            self._append_directive_event(db, workspace, directive_id, revision, "approved",
                "director", "Director approved this exact directive revision.")
            result = dict(db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='approved'""",
                (workspace, directive_id, revision)).fetchone())
            if self.assignments_on_dispatch:
                addressed = db.execute("""SELECT agent FROM directive_revisions WHERE workspace=?
                    AND directive_id=? AND revision=?""", (workspace, directive_id, revision)).fetchone()["agent"]
                route = self._route_on_approval(db, workspace, directive_id, revision, addressed)
                if route:
                    result["routing"] = route
            return result

    def record_manual_dispatch(self, workspace, directive_id, request):
        revision = request.get("revision") if isinstance(request, dict) else None
        if type(revision) is not int or revision < 1:
            raise ValueError("Expected a directive revision")
        method = branch = start = None
        if self.assignments_on_dispatch:
            method, branch, start = request.get("method"), request.get("branch"), request.get("startRevision")
            if not isinstance(method, str) or not method.strip() or len(method) > 500:
                raise ValueError("Record how the directive was dispatched (1 to 500 characters)")
            for value, name, limit in ((branch, "Branch", 200), (start, "Starting revision", 160)):
                if value is not None and (not isinstance(value, str) or len(value) > limit):
                    raise ValueError(f"{name} must be {limit} characters or fewer")
            method, branch, start = method.strip(), (branch or "").strip() or None, (start or "").strip() or None
        with self.transaction() as db:
            existing = db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='manual-dispatch'""",
                (workspace, directive_id, revision)).fetchone()
            if existing:
                return dict(existing)
            current = db.execute("""SELECT MAX(revision) AS revision FROM directive_revisions
                WHERE workspace=? AND directive_id=?""", (workspace, directive_id)).fetchone()
            if not current or current["revision"] is None:
                raise KeyError("Directive not found")
            if current["revision"] != revision:
                raise Conflict("Only the current directive revision can be dispatched")
            approval = db.execute("""SELECT 1 FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='approved'""",
                (workspace, directive_id, revision)).fetchone()
            if not approval:
                raise Conflict("Approve this exact directive revision before dispatch")
            dispatch_id = "manual-" + uuid.uuid4().hex
            if not self.assignments_on_dispatch:
                return self._append_directive_event(db, workspace, directive_id, revision,
                    "manual-dispatch", "director",
                    "Director recorded that the approved packet was manually sent; Claudius acknowledgement is pending.",
                    dispatch_id=dispatch_id)
            directive = db.execute("""SELECT * FROM directive_revisions WHERE workspace=?
                AND directive_id=? AND revision=?""", (workspace, directive_id, revision)).fetchone()
            agent, route = self._recipient(db, workspace, directive_id, revision, directive["agent"])
            if route and route["kind"] == "none" and agent == directive["agent"] \
                    and not self._availability(db, agent)["available"] and not request.get("anyway"):
                raise Conflict(f"No one available for this role: {route['reason']}. Set availability or assign an agent first.")
            studio_ops.ensure_released(db, workspace, directive_id, revision)
            allowed = json.loads(db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()[0]).get("allowedAgents")
            if request.get("recipient", agent) != agent:
                raise Conflict("Recipient changed. Check the route before recording delivery.")
            if allowed and agent not in allowed and not self._permission(db, workspace, directive_id, revision, agent):
                raise Conflict("Recipient is outside this project's authorized agent list. Open the approved directive and record Director authorization for this revision.")
            if allowed and agent not in allowed:
                self._check_qualification(db, workspace, directive_id, revision, agent)
            if agent in studio_ops.resources(db)["heldAgents"]:
                method += " (Director reserve override: " + studio_ops.field(request, "directorOverride") + ")"
            routed = f" (routed from {AGENTS.get(directive['agent'], directive['agent'])}: {route['reason']})" \
                if agent != directive["agent"] and route else ""
            event = self._append_directive_event(db, workspace, directive_id, revision,
                "manual-dispatch", "director",
                f"Manually sent to {AGENTS.get(agent, agent)} via: {method}{routed}. Acknowledgement is pending.",
                dispatch_id=dispatch_id)
            # Opening the assignment is automatic: the dispatched revision becomes a tracked
            # work item owned by its recipient, with an owner authorization citing the dispatch.
            task_id = f"directive-{directive_id}-r{revision}"
            db.execute("""INSERT INTO hub_work_items
                (workspace,id,title,source_workspace,source_directive_id,source_revision,
                 owner,branch,revision,status) VALUES (?,?,?,?,?,?,?,?,?,'active')""",
                (workspace, task_id, directive["title"], workspace, directive_id, revision,
                 agent, branch, start or directive["candidate_sha"]))
            db.execute("""INSERT INTO task_authorizations
                (workspace,task_id,agent,role,source,actor,recorded_at)
                VALUES (?,?,?,'owner',?,'director',?)""",
                (workspace, task_id, agent,
                 f"Directive #{directive_id}, revision {revision}: approved and dispatched ({dispatch_id})",
                 event["recorded"]))
            event["recipient"] = agent
            backup = self._project_backup(db, workspace)
            if backup and backup["agent"] != agent:
                db.execute("""INSERT INTO task_authorizations
                    (workspace,task_id,agent,role,source,actor,recorded_at)
                    VALUES (?,?,?,'successor',?,'director',?)""",
                    (workspace, task_id, backup["agent"],
                     f"Standing backup for {workspace}: {backup.get('source', 'director instruction')}"[:500],
                     event["recorded"]))
                event["backup"] = backup["agent"]
            event["assignment"] = task_id
            return event

    def acknowledge_directive(self, workspace, directive_id, request):
        """Record that the recipient confirmed it received a dispatched directive revision.

        A dispatch only says the packet was sent. Delivery is shown only once this exists:
        who acknowledged (the recipient), who entered it (the director, or the agent itself
        through the API), when, and an optional note. Recording it twice returns the first record.
        """
        if not self.assignments_on_dispatch:
            raise KeyError("Route not found")
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        revision, agent = request.get("revision"), request.get("agent")
        recorded_by, note = request.get("recordedBy", "director"), request.get("note") or ""
        start_branch = (request.get("startBranch") or "").strip() if isinstance(request.get("startBranch"), str) else None
        start_revision = (request.get("startRevision") or "").strip() if isinstance(request.get("startRevision"), str) else None
        if (start_branch and len(start_branch) > 200) or (start_revision and len(start_revision) > 160):
            raise ValueError("Branch must be 200 and revision 160 characters or fewer")
        if type(revision) is not int or revision < 1:
            raise ValueError("Expected a directive revision")
        if not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose the agent who acknowledged the directive")
        if recorded_by != "director" and recorded_by != agent:
            raise ValueError("An acknowledgement is entered by the director or by the agent itself")
        if not isinstance(note, str) or len(note) > 500:
            raise ValueError("The acknowledgement note must be 500 characters or fewer")
        with self.transaction() as db:
            existing = db.execute("""SELECT * FROM directive_events WHERE workspace=?
                AND directive_id=? AND revision=? AND kind='acknowledged'""",
                (workspace, directive_id, revision)).fetchone()
            if existing:
                return dict(existing, created=False)
            directive = db.execute("""SELECT * FROM directive_revisions WHERE workspace=?
                AND directive_id=? AND revision=?""", (workspace, directive_id, revision)).fetchone()
            if not directive:
                raise KeyError("Directive revision not found")
            current = db.execute("""SELECT MAX(revision) AS revision FROM directive_revisions
                WHERE workspace=? AND directive_id=?""", (workspace, directive_id)).fetchone()["revision"]
            if current != revision:
                raise Conflict("Only the current directive revision can be acknowledged")
            if not db.execute("""SELECT 1 FROM directive_events WHERE workspace=? AND directive_id=?
                    AND revision=? AND kind='manual-dispatch'""",
                    (workspace, directive_id, revision)).fetchone():
                raise Conflict("Record the dispatch before its acknowledgement")
            recipient, _route = self._recipient(db, workspace, directive_id, revision, directive["agent"])
            if agent != recipient:
                raise Conflict(f"Only the recipient ({AGENTS.get(recipient, recipient)}) can acknowledge this directive")
            who = "the director" if recorded_by == "director" else AGENTS[agent]
            detail = f"{AGENTS[agent]} confirmed it received revision {revision}. Entered by {who}."
            if start_branch or start_revision:
                detail += f" Starting from {start_branch or '?'} @ {start_revision or '?'}."
            if note.strip():
                detail += f" Note: {note.strip()}"
            event = self._append_directive_event(db, workspace, directive_id, revision,
                                                 "acknowledged", agent, detail)
            if start_branch or start_revision:
                self._save_start(db, workspace, directive_id, revision, start_branch or None, start_revision or None)
                # The assignment's recorded branch / revision follow what the agent says it starts from.
                db.execute("""UPDATE hub_work_items SET branch=COALESCE(?, branch), revision=COALESCE(?, revision)
                    WHERE source_workspace=? AND source_directive_id=? AND source_revision=?""",
                    (start_branch or None, start_revision or None, workspace, directive_id, revision))
            return dict(event, created=True, recordedBy=recorded_by,
                        start={"branch": start_branch or None, "revision": start_revision or None})

    def receipt(self, key):
        """The stored response of an earlier write made with this Idempotency-Key, if any."""
        with self.transaction() as db:
            row = db.execute("SELECT route,body_hash,response FROM request_receipts WHERE key=?", (key,)).fetchone()
        return (row["route"], row["body_hash"], json.loads(row["response"])) if row else None

    def save_receipt(self, key, route, body_hash, response):
        with self.transaction() as db:
            db.execute("""INSERT OR IGNORE INTO request_receipts
                (key, route, response, recorded, body_hash) VALUES (?,?,?,?,?)""",
                (key, route, json.dumps(response), datetime.now(timezone.utc).isoformat(), body_hash))

    def complete_receipt(self, key, response):
        """Finish a reserved external effect without reopening its execution window."""
        with self.transaction() as db:
            changed = db.execute("UPDATE request_receipts SET response=? WHERE key=?",
                                 (json.dumps(response), key)).rowcount
            if changed != 1:
                raise sqlite3.IntegrityError("Reserved request receipt disappeared")

    def agent_office(self, agent):
        """One agent's office across every project: what it owns, its checkpoints,
        its availability over time, the directives addressed to it, and its history."""
        names = dict(CREW)
        if self.assignments_on_dispatch:
            names.update(buffy="Buffy", duet="Duet", gpt="GPT")
        if agent not in names and agent not in AGENTS:
            raise KeyError("Agent not found")
        workspaces = self._all_workspaces()
        assignments, checkpoints, availability, directives = [], [], [], []
        for data in workspaces:
            pid, pname = data["id"], data.get("name", data["id"])
            for item in data["hubWorkItems"]:
                owners = {item["owner"]} | {t["previous_owner"] for t in item["transfers"]}
                if agent in owners:
                    latest = item["latestCheckpoint"]
                    assignments.append({
                        "project": pid, "projectName": pname, "id": item["id"], "title": item["title"],
                        "status": item["status"], "role": "owner" if item["owner"] == agent else "previous owner",
                        "branch": item["branch"], "revision": item["revision"],
                        "acknowledgedAt": (item["acknowledgement"] or {}).get("recorded"),
                        "start": (item["acknowledgement"] or {}).get("start"),
                        "awaitingAcknowledgement": bool(item["dispatch"] and not item["acknowledgement"]),
                        "dispatchedAt": (item["dispatch"] or {}).get("recorded"),
                        "reportedRun": next(iter(item.get("runs", [])), None),
                        "latestCheckpoint": latest["recorded_at"] if latest else None,
                        "handoffReady": item["handoffReady"],
                        "href": self._href(pid, "hub-tasks", work=item["id"]),
                    })
                for checkpoint in item["checkpoints"]:
                    if checkpoint["owner"] == agent:
                        checkpoints.append(dict(checkpoint, project=pid, projectName=pname,
                                                title=item["title"],
                                                href=self._href(pid, "hub-tasks", work=item["id"])))
            with self.transaction() as db:
                for row in db.execute("""SELECT * FROM agent_project_status WHERE workspace=? AND agent=?
                        ORDER BY observed_at DESC,id DESC""", (pid, agent)):
                    availability.append(dict(row, project=pid, projectName=pname,
                                             stale=self._is_stale(row["observed_at"])))
            for workflow in data["directiveWorkflows"]:
                revision = workflow["revisions"][-1]
                if revision["agent"] != agent:
                    continue
                events = [e for e in workflow["events"] if e["revision"] == revision["revision"]]
                acknowledged = next((e for e in events if e["kind"] == "acknowledged"), None)
                dispatched = next((e for e in events if e["kind"] == "manual-dispatch"), None)
                directives.append({
                    "project": pid, "projectName": pname, "id": workflow["id"],
                    "revision": revision["revision"], "title": revision["title"],
                    "status": workflow["status"],
                    "dispatchedAt": dispatched["recorded"] if dispatched else None,
                    "acknowledgedAt": acknowledged["recorded"] if acknowledged else None,
                    "href": self._href(pid, "hub-directives", directive=workflow["id"]),
                })
        availability.sort(key=lambda row: (row["observed_at"], row["id"]), reverse=True)
        checkpoints.sort(key=lambda row: row["recorded_at"], reverse=True)
        current = availability[0] if availability else None
        now = self.availability(agent) if self.assignments_on_dispatch and agent in names else None
        legacy = {"available": "available", "busy": "busy", "limit": "unavailable", "offline": "unavailable"}
        return {
            "agent": agent, "name": names.get(agent, AGENTS.get(agent)),
            "connected": agent in AGENTS,
            "availability": ("unknown" if now["expired"] or now["stale"] else legacy.get(now["state"], "unknown")) if now else (current["availability"] if current else "unknown"),
            "availabilityObserved": now["at"] if now else (current["observed_at"] if current else None),
            "availabilityStale": now["stale"] if now else (current["stale"] if current else None),
            "availabilityNow": now,
            "availabilityEvents": self.availability_history(agent) if now is not None else [],
            "submissions": [dict(id=t["id"], title=t["title"], candidate=t["candidate"], state=t["state"],
                                 duty="reviewer" if t["reviewer"] == agent else "author",
                                 href=self._href(data["id"],"hub-tasks",candidate=t["id"]))
                            for data in workspaces for t in data["tasks"] if agent in (t["author"],t["reviewer"])],
            "assignments": assignments, "checkpoints": checkpoints,
            "availabilityHistory": availability[:50], "directives": directives,
            "history": self.activity(agent=agent, limit=100) if agent in AGENTS else [],
        }

    def register_candidate(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        title, source, refs = request.get("title"), request.get("source"), request.get("evidence")
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            raise ValueError("Enter a candidate title of 1 to 160 characters")
        if not isinstance(source, str) or not source.strip() or len(source) > 500:
            raise ValueError("Enter a handoff reference of 1 to 500 characters")
        if not isinstance(refs, list) or not refs:
            raise ValueError("Add at least one evidence reference")
        handoff_sha = request.get("handoffSha")
        if handoff_sha is not None and (not isinstance(handoff_sha, str)
                or not re.fullmatch("[a-f0-9]{40}", handoff_sha)):
            raise ValueError("Handoff SHA must be a full commit SHA")
        branch = request.get("branch")
        if branch is not None and (not isinstance(branch, str) or not branch.strip() or len(branch) > 200):
            raise ValueError("Branch name must be 1 to 200 characters")
        branch_state = request.get("branchState")
        if branch_state is not None and branch_state not in ("local-only", "remote"):
            raise ValueError("Choose local-only or remote branch status")
        engineering_result = request.get("engineeringResult")
        if engineering_result is not None and (not isinstance(engineering_result, str)
                or not engineering_result.strip() or len(engineering_result) > 500):
            raise ValueError("Engineering result must be 1 to 500 characters")
        directive_id = request.get("directiveId")
        directive_revision = request.get("directiveRevision")
        if directive_id is None and directive_revision is not None:
            raise ValueError("A directive revision requires a directive")
        if directive_id is not None and (type(directive_id) is not int or directive_id < 1
                or type(directive_revision) is not int or directive_revision < 1):
            raise ValueError("Choose an approved directive revision")
        task = {
            "id": request.get("id"),
            "title": title.strip(),
            "candidate": request.get("candidate"),
            "baseline": request.get("baseline"),
            "author": request.get("author") or "claude",
            "reviewer": request.get("reviewer") or "codex",
            "source": source.strip(),
            "evidence": [item.strip() for item in refs if isinstance(item, str)],
            "scope": request.get("scope", title.strip()),
            "handoff": request.get("handoff", source.strip()),
            "review": "",
            "reviewDigest": "",
        }
        if handoff_sha is not None:
            task["handoffSha"] = handoff_sha
        if branch is not None:
            task["branch"] = branch.strip()
        if self.assignments_on_dispatch and request.get("recordedBy"):
            reporter = studio_ops.field(request, "recordedBy", 80)
            if reporter not in ("director", task["author"]):
                raise ValueError("Submission reporter must be the director or author")
            task["recordedBy"] = reporter
        if branch_state is not None:
            task["branchState"] = branch_state
        if engineering_result is not None:
            task["engineeringResult"] = engineering_result.strip()
        task["scope"] = request.get("scope", title.strip())
        if not isinstance(task["scope"], str) or not task["scope"].strip() or len(task["scope"]) > 4000:
            raise ValueError("Candidate scope exceeds its 4000-character limit")
        task["scope"] = task["scope"].strip()
        if not isinstance(task["handoff"], str) or len(task["handoff"]) > 4000:
            raise ValueError("Candidate handoff exceeds its 4000-character limit")
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id=?", (workspace,)).fetchone():
                raise KeyError(workspace)
            if db.execute("SELECT 1 FROM tasks WHERE workspace=? AND id=?",
                          (workspace, task["id"])).fetchone():
                raise Conflict("A candidate with this task id already exists")
            for row in db.execute("SELECT config FROM tasks WHERE workspace=?", (workspace,)):
                if json.loads(row["config"])["candidate"] == task["candidate"]:
                    raise Conflict("This candidate SHA is already registered in the workspace")
            if directive_id is not None:
                linked_revision = db.execute("""SELECT * FROM directive_revisions
                    WHERE workspace=? AND directive_id=? AND revision=?""",
                    (workspace, directive_id, directive_revision)).fetchone()
                if not linked_revision:
                    raise KeyError("Directive revision not found")
                approved = db.execute("""SELECT 1 FROM directive_events WHERE workspace=?
                    AND directive_id=? AND revision=? AND kind='approved'""",
                    (workspace, directive_id, directive_revision)).fetchone()
                if not approved:
                    raise Conflict("A new candidate can only link to an approved directive revision")
                dispatched = db.execute("""SELECT 1 FROM directive_events WHERE workspace=?
                    AND directive_id=? AND revision=? AND kind='manual-dispatch'""",
                    (workspace, directive_id, directive_revision)).fetchone()
                if not dispatched:
                    raise Conflict("Record manual dispatch before filing an engineering handoff")
                if linked_revision["candidate_sha"] == task["candidate"]:
                    raise Conflict("The engineering handoff must use a separate candidate SHA")
                owner = db.execute("""SELECT owner,status FROM hub_work_items WHERE source_workspace=?
                    AND source_directive_id=? AND source_revision=?""",
                    (workspace, directive_id, directive_revision)).fetchone()
                if owner and owner["status"] == "completed":
                    raise Conflict("Operational assignment closed. File a new directive for engineering work.")
                if owner and self.assignments_on_dispatch and studio_ops.active_run(db, workspace, f"directive-{directive_id}-r{directive_revision}"):
                    raise Conflict("Record the execution outcome before submitting a candidate")
                if owner:
                    if request.get("author") and request["author"] != owner["owner"]:
                        raise Conflict("Candidate author must match the recorded assignment owner")
                    task["author"] = owner["owner"]
                self.validate_task(task)
                task["directiveId"] = directive_id
                task["directiveRevision"] = directive_revision
                db.execute("""INSERT INTO tasks (workspace,id,config,state,revision)
                    VALUES (?,?,?,'awaiting-response',1)""",
                    (workspace, task["id"], json.dumps(task)))
                recorded = datetime.now(timezone.utc).isoformat()
                event = dict(kind="handoff", outcome="sent", actor=task.get("recordedBy","director"), attributedTo=task["author"],
                    note=f"{task.get('recordedBy','director')} recorded a handoff for approved directive #{directive_id} revision {directive_revision}.",
                    candidate=task["candidate"], source=task["source"])
                db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)", (workspace, task["id"], 1,
                    recorded, "draft", "awaiting-response", json.dumps(event)))
                self._append_directive_event(db, workspace, directive_id, directive_revision,
                    "engineering-handoff", task.get("recordedBy","director"),
                    f"{task.get('recordedBy','director')} recorded {task['author']}'s candidate {task['candidate']} for independent QA.",
                    candidate_id=task["id"])
            else:
                self.validate_task(task)
                db.execute("INSERT INTO tasks (workspace,id,config) VALUES (?,?,?)",
                    (workspace, task["id"], json.dumps(task)))

    def correspond(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        kind, agent = request.get("kind"), request.get("agent")
        title, body, source = (request.get(key, "") for key in ("title", "body", "source"))
        parent = request.get("parent")
        if kind not in ("directive", "dispatch", "research", "review", "implementation"):
            raise ValueError("Choose a record type")
        if not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose an agent")
        for value, limit in ((title, 160), (body, 12000), (source, 500)):
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError(f"Record field exceeds its {limit}-character limit")
        if not title.strip() or not body.strip():
            raise ValueError("Enter a title and record text")
        if kind == "dispatch":
            raise Conflict("Manual dispatch requires approval of an exact directive revision")
        directive = None
        if kind == "directive":
            directive_request = dict(request)
            directive_request.setdefault("scope", body)
            directive_request.setdefault("evidence", [])
            directive = self._directive_revision(directive_request)
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id=?", (workspace,)).fetchone():
                raise KeyError(workspace)
            if parent is not None:
                if type(parent) is not int or kind == "directive":
                    raise ValueError("Invalid directive reference")
                parent_revision = db.execute("""SELECT agent FROM directive_revisions
                    WHERE workspace=? AND directive_id=? ORDER BY revision DESC LIMIT 1""",
                    (workspace, parent)).fetchone()
                if not parent_revision or parent_revision["agent"] != agent:
                    raise ValueError("Choose a directive for this agent in this workspace")
            cursor = db.execute("""INSERT INTO correspondence
                (workspace,parent,agent,kind,title,body,source,recorded) VALUES (?,?,?,?,?,?,?,?)""",
                (workspace, parent, agent, kind, title.strip(), body.strip(), source.strip(),
                 datetime.now(timezone.utc).isoformat()))
            directive_id = cursor.lastrowid
            if directive is not None:
                recorded = datetime.now(timezone.utc).isoformat()
                db.execute("""INSERT INTO directive_revisions
                    (workspace,directive_id,revision,agent,title,scope,body,source,candidate_sha,
                     evidence,actor,recorded) VALUES (?,?,1,?,?,?,?,?,?,?,?,?)""",
                    (workspace, directive_id, directive["agent"], directive["title"],
                     directive["scope"], directive["body"], directive["source"],
                     directive["candidate_sha"], json.dumps(directive["evidence"]), "director", recorded))
            return directive_id

    def record(self, workspace, task_id, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        kind, outcome = request.get("kind"), request.get("outcome")
        note = request.get("note")
        evidence = request.get("evidence")
        revision = request.get("revision")
        if not isinstance(note, str) or not note.strip() or len(note) > 4000:
            raise ValueError("Enter evidence or a rationale of 1 to 4000 characters")
        if evidence is not None and (not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 500):
            raise ValueError("Evidence reference must be 1 to 500 characters")
        if type(revision) is not int or revision < 0:
            raise ValueError("Expected a task revision")
        with self.transaction() as db:
            row = db.execute("SELECT * FROM tasks WHERE workspace=? AND id=?",
                             (workspace, task_id)).fetchone()
            if not row:
                raise KeyError("Task not found")
            task = json.loads(row["config"])
            if row["revision"] != revision or request.get("candidate") != task["candidate"]:
                raise Conflict("Task changed. Reload it before saving.")
            prior = row["state"]
            if kind == "handoff" and prior in ("draft", "awaiting-approval"):
                if outcome not in ("sent", "permission-required"):
                    raise ValueError("Choose a handoff outcome")
                next_state = "awaiting-response" if outcome == "sent" else "awaiting-approval"
                actor, attributed_to = "director", task["author"]
            elif kind == "qa" and prior == "awaiting-response":
                if outcome not in ("pass", "conditional-pass", "fix-first", "inconclusive"):
                    raise ValueError("Choose a QA outcome")
                next_state = "needs-disposition"
                actor, attributed_to = "director", task["reviewer"]
            elif kind == "disposition" and prior in ("needs-disposition", "accepted", "revision-requested", "rejected"):
                if outcome not in ("accepted", "revision-requested", "rejected"):
                    raise ValueError("Choose a director disposition")
                if outcome == "accepted":
                    latest_qa = None
                    for event in db.execute(
                            "SELECT record FROM events WHERE workspace=? AND task=? ORDER BY revision DESC",
                            (workspace, task_id)):
                        record = json.loads(event["record"])
                        if record.get("kind") == "qa":
                            latest_qa = record
                            break
                    if not latest_qa or latest_qa["outcome"] not in ("pass", "conditional-pass"):
                        raise Conflict("A passing independent QA is required before acceptance")
                    if latest_qa["outcome"] == "conditional-pass":
                        studio_ops.field(request, "conditionsEvidence", 500)
                next_state = outcome
                actor = attributed_to = "director"
            else:
                raise Conflict("This action is not available in the current state")
            record = dict(kind=kind, outcome=outcome, actor=actor, attributedTo=attributed_to,
                          note=note.strip(), candidate=task["candidate"], source=task["source"])
            if kind == "qa":
                for key in ("scope","results","severity","actions"):
                    if request.get(key):
                        record[key] = studio_ops.field(request,key,2000)
                record["evidence"] = evidence.strip() if evidence else task["source"]
            if kind == "disposition" and outcome == "accepted" and request.get("conditionsEvidence"):
                record["conditionsEvidence"] = studio_ops.field(request,"conditionsEvidence")
            db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)", (workspace, task_id, revision + 1,
                datetime.now(timezone.utc).isoformat(), prior, next_state, json.dumps(record)))
            db.execute("UPDATE tasks SET state=?, revision=? WHERE workspace=? AND id=?",
                       (next_state, revision + 1, workspace, task_id))

    @staticmethod
    def _validate_observed_at(value):
        if not isinstance(value, str) or len(value) > 64:
            raise ValueError("Enter a valid observation date")
        try:
            date.fromisoformat(value[:10])
            if "T" in value:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Enter a valid observation date") from exc
        return value

    def record_capacity_observation(self, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        agent = request.get("agent")
        provider = request.get("provider")
        account = request.get("account", "")
        usage = request.get("usageConsumed")
        unit = request.get("usageUnit")
        window = request.get("window")
        resets_at = request.get("resetsAt") or None
        source = request.get("source")
        observed_at = self._validate_observed_at(request.get("observedAt"))
        if not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose a known team agent")
        if not isinstance(provider, str) or not provider.strip() or len(provider) > 100:
            raise ValueError("Enter the provider name")
        if not isinstance(account, str) or len(account) > 200:
            raise ValueError("Provider account must be 200 characters or fewer")
        if usage in ("", None):
            usage = None
            unit = None
        else:
            if isinstance(usage, bool):
                raise ValueError("Usage consumed must be a non-negative number")
            try:
                usage = float(usage)
            except (TypeError, ValueError) as exc:
                raise ValueError("Usage consumed must be a non-negative number") from exc
            if usage < 0 or usage == float("inf") or usage != usage:
                raise ValueError("Usage consumed must be a finite non-negative number")
            if not isinstance(unit, str) or not unit.strip() or len(unit) > 40:
                raise ValueError("Add the unit for the usage observation")
            unit = unit.strip()
            if unit == "%" and usage > 100:
                raise ValueError("Percentage usage must be between 0 and 100")
        if window is not None and (not isinstance(window, str) or len(window) > 100):
            raise ValueError("Quota window must be 100 characters or fewer")
        if resets_at is not None:
            self._validate_observed_at(resets_at)
        if not isinstance(source, str) or not source.strip() or len(source) > 500:
            raise ValueError("Add the source for this capacity observation")
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self.transaction() as db:
            cursor = db.execute("""INSERT INTO capacity_observations
                (agent,provider,account,usage_consumed,usage_unit,window_label,resets_at,
                 source,observed_at,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (agent, provider.strip(), account.strip() or "Not recorded", usage, unit,
                 window.strip() if isinstance(window, str) and window.strip() else None,
                 resets_at, source.strip(), observed_at, recorded_at))
            if self.assignments_on_dispatch:
                kind = request.get("kind", "manual")
                model = request.get("model", "")
                if kind not in ("verified","manual","estimate","unknown") or not isinstance(model,str) or len(model)>120:
                    raise ValueError("Choose an observation type and a model of up to 120 characters")
                db.execute("INSERT INTO studio_capacity_sources VALUES(?,?,?)",(cursor.lastrowid,kind,model.strip()))
            return dict(id=cursor.lastrowid, agent=agent, provider=provider.strip(),
                account=account.strip() or "Not recorded", usage_consumed=usage,
                usage_unit=unit, window_label=window, resets_at=resets_at,
                source=source.strip(), observed_at=observed_at, recorded_at=recorded_at)

    def record_project_status(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        task_id = request.get("taskId") or None
        agent, assignment = request.get("agent"), request.get("assignment")
        availability, eligibility = request.get("availability"), request.get("eligibility")
        source = request.get("source")
        observed_at = self._validate_observed_at(request.get("observedAt"))
        if not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose a known team agent")
        if not isinstance(assignment, str) or not assignment.strip() or len(assignment) > 300:
            raise ValueError("Enter the project assignment")
        if availability not in ("available", "busy", "unavailable", "unknown"):
            raise ValueError("Choose an availability state")
        if eligibility not in ("eligible", "ineligible", "unknown"):
            raise ValueError("Choose a separate task-eligibility state")
        if task_id is not None and (not isinstance(task_id, str)
                or not re.fullmatch("[a-z0-9-]{1,80}", task_id)):
            raise ValueError("Choose a valid task reference")
        if not isinstance(source, str) or not source.strip() or len(source) > 500:
            raise ValueError("Add the source for this assignment observation")
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id=?", (workspace,)).fetchone():
                raise KeyError("Project not found")
            cursor = db.execute("""INSERT INTO agent_project_status
                (workspace,task_id,agent,assignment,availability,eligibility,source,
                 observed_at,recorded_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                (workspace, task_id, agent, assignment.strip(), availability, eligibility,
                 source.strip(), observed_at, recorded_at))
            return dict(id=cursor.lastrowid, workspace=workspace, task_id=task_id,
                agent=agent, assignment=assignment.strip(), availability=availability,
                eligibility=eligibility, source=source.strip(), observed_at=observed_at,
                recorded_at=recorded_at)

    def authorize_successor(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        task_id, agent, source = request.get("taskId"), request.get("agent"), request.get("source")
        if not isinstance(task_id, str) or not isinstance(agent, str) or agent not in AGENTS:
            raise ValueError("Choose a project task and authorized successor")
        if not isinstance(source, str) or not source.strip() or len(source) > 500:
            raise ValueError("Record the director’s authorization source")
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM hub_work_items WHERE workspace=? AND id=?",
                              (workspace, task_id)).fetchone():
                raise KeyError("Project task not found")
            if db.execute("SELECT 1 FROM hub_work_items WHERE workspace=? AND id=? AND status='completed'",
                          (workspace, task_id)).fetchone():
                raise Conflict("Operational assignment closed")
            existing = db.execute("""SELECT * FROM task_authorizations WHERE
                workspace=? AND task_id=? AND agent=? AND role='successor'""",
                (workspace, task_id, agent)).fetchone()
            if existing:
                return dict(existing)
            cursor = db.execute("""INSERT INTO task_authorizations
                (workspace,task_id,agent,role,source,actor,recorded_at)
                VALUES (?,?,?,'successor',?,'director',?)""",
                (workspace, task_id, agent, source.strip(), datetime.now(timezone.utc).isoformat()))
            return dict(db.execute("SELECT * FROM task_authorizations WHERE id=?",
                                   (cursor.lastrowid,)).fetchone())

    @staticmethod
    def _normalize_blocker(value):
        text = (value or "").strip()
        return "" if text.casefold().rstrip(".") in {"none", "n/a", "no blocker", "no blockers"} else text

    def create_checkpoint(self, workspace, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        task_id, branch, revision = request.get("taskId"), request.get("branch"), request.get("revision")
        completed, outstanding = request.get("completed"), request.get("outstanding")
        blocker, next_action = request.get("blocker", ""), request.get("nextAction")
        evidence = request.get("evidence")
        if not isinstance(task_id, str) or not isinstance(branch, str) or not branch.strip() or len(branch) > 200:
            raise ValueError("Choose a task and enter its branch")
        if not isinstance(revision, str) or not revision.strip() or len(revision) > 160:
            raise ValueError("Enter the current branch revision")
        for value, label, limit in ((completed, "Completed work", 4000),
                                    (outstanding, "Outstanding checks", 4000),
                                    (next_action, "Next action", 1000)):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f"{label} must be 1 to {limit} characters")
        if isinstance(blocker, str):
            blocker = self._normalize_blocker(blocker)
        if not isinstance(blocker, str) or len(blocker) > 1000:
            raise ValueError("Blocker must be 1000 characters or fewer")
        limit_reached = request.get("limitReached") in (True, "on", "true")
        if (not isinstance(evidence, list) or not evidence or len(evidence) > 30
                or any(not isinstance(item, str) or not item.strip() or len(item) > 500
                       for item in evidence)):
            raise ValueError("Add at least one checkpoint evidence reference")
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self.transaction() as db:
            item = db.execute("SELECT * FROM hub_work_items WHERE workspace=? AND id=?",
                              (workspace, task_id)).fetchone()
            if not item:
                raise KeyError("Project task not found")
            self._require_open_assignment(db, item)
            owner = item["owner"]
            if request.get("owner") != owner:
                raise Conflict("Task owner changed. Reload before recording a checkpoint.")
            # Who wrote the checkpoint: the director (the Hub form's default) or the owning
            # agent recording its own progress. Nobody else may write on the owner's behalf.
            actor = request.get("actor", "director")
            if actor not in ("director", owner):
                raise ValueError("A checkpoint is recorded by the director or the task owner")
            cursor = db.execute("""INSERT INTO hub_checkpoints
                (workspace,task_id,owner,branch,revision,completed,outstanding,blocker,
                 next_action,evidence,actor,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (workspace, task_id, owner, branch.strip(), revision.strip(), completed.strip(),
                 outstanding.strip(), blocker.strip(), next_action.strip(), json.dumps(
                     [item.strip() for item in evidence]), actor, recorded_at))
            db.execute("""UPDATE hub_work_items SET branch=?,revision=?,status='checkpointed'
                WHERE workspace=? AND id=?""", (branch.strip(), revision.strip(), workspace, task_id))
            if limit_reached:
                db.execute("""INSERT INTO agent_project_status
                    (workspace,task_id,agent,assignment,availability,eligibility,source,
                     observed_at,recorded_at) VALUES (?,?,?,?,'unavailable','ineligible',?,?,?)""",
                    (workspace, task_id, owner, item["title"][:300],
                     f"Usage limit reached; recorded with checkpoint #{cursor.lastrowid}",
                     recorded_at if self.assignments_on_dispatch else recorded_at[:10], recorded_at))
            return dict(id=cursor.lastrowid, workspace=workspace, task_id=task_id, owner=owner,
                branch=branch.strip(), revision=revision.strip(), completed=completed.strip(),
                outstanding=outstanding.strip(), blocker=blocker.strip(),
                next_action=next_action.strip(), evidence=evidence, actor=actor,
                recorded_at=recorded_at)

    def transfer_checkpoint(self, workspace, checkpoint_id, request):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        successor, reason = request.get("successor"), request.get("reason")
        if not isinstance(successor, str) or successor not in AGENTS:
            raise ValueError("Choose a known successor")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError("Record why the director is confirming this transfer")
        with self.transaction() as db:
            return self._transfer(db, workspace, checkpoint_id, successor, reason)

    def _transfer(self, db, workspace, checkpoint_id, successor, reason):
        existing = db.execute("SELECT * FROM checkpoint_transfers WHERE checkpoint_id=?",
                              (checkpoint_id,)).fetchone()
        if existing:
            if existing["workspace"] == workspace and existing["successor"] == successor:
                return dict(existing)
            raise Conflict("This checkpoint already has a confirmed transfer")
        checkpoint = db.execute("""SELECT * FROM hub_checkpoints
            WHERE workspace=? AND id=?""", (workspace, checkpoint_id)).fetchone()
        if not checkpoint:
            raise KeyError("Checkpoint not found")
        item = db.execute("SELECT * FROM hub_work_items WHERE workspace=? AND id=?",
                          (workspace, checkpoint["task_id"])).fetchone()
        if not item or checkpoint["id"] != db.execute("""SELECT MAX(id) FROM hub_checkpoints
            WHERE workspace=? AND task_id=?""", (workspace, checkpoint["task_id"])).fetchone()[0]:
            raise Conflict("Only the latest checkpoint can be transferred")
        self._require_open_assignment(db, item)
        if self.assignments_on_dispatch:
            if studio_ops.active_run(db, workspace, item["id"]):
                raise Conflict("Record the outcome of the open execution before transferring ownership")
            if successor in studio_ops.resources(db)["heldAgents"]:
                raise Conflict("The successor is at the conservation threshold. Review capacity before takeover.")
        if checkpoint["owner"] != item["owner"]:
            raise Conflict("Checkpoint owner is no longer current")
        if checkpoint["owner"] == successor:
            raise Conflict("Choose a different successor from the current owner")
        authorization = db.execute("""SELECT * FROM task_authorizations
            WHERE workspace=? AND task_id=? AND agent=? AND role='successor'""",
            (workspace, checkpoint["task_id"], successor)).fetchone()
        if not authorization:
            raise Conflict("This agent is not explicitly authorized for this project task")
        status = db.execute("""SELECT * FROM agent_project_status
            WHERE workspace=? AND task_id=? AND agent=? ORDER BY observed_at DESC,id DESC LIMIT 1""",
            (workspace, checkpoint["task_id"], successor)).fetchone()
        if not status or status["availability"] != "available":
            raise Conflict("A current available status is required for this successor")
        if self._is_stale(status["observed_at"]):
            raise Conflict("A current available status is required for this successor")
        if status["eligibility"] != "eligible":
            raise Conflict("Task eligibility must be separately recorded as eligible")
        recorded_at = datetime.now(timezone.utc).isoformat()
        cursor = db.execute("""INSERT INTO checkpoint_transfers
            (workspace,task_id,checkpoint_id,previous_owner,successor,authorization_id,
             availability_id,reason,actor,recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (workspace, checkpoint["task_id"], checkpoint_id, item["owner"], successor,
             authorization["id"], status["id"], reason.strip(), "director", recorded_at))
        db.execute("UPDATE hub_work_items SET owner=?,status='transferred' WHERE workspace=? AND id=?",
                   (successor, workspace, checkpoint["task_id"]))
        return dict(db.execute("SELECT * FROM checkpoint_transfers WHERE id=?",
                               (cursor.lastrowid,)).fetchone())

    @staticmethod
    def _project_backup(db, workspace):
        row = db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()
        if not row:
            raise KeyError("Project not found")
        backup = json.loads(row["config"]).get("backup")
        return backup if isinstance(backup, dict) and backup.get("agent") in AGENTS else None

    def hand_off_to_backup(self, workspace, task_id, request):
        """Director-confirmed handoff of an assignment to the project's standing backup agent.

        In one transaction: record the backup as available and eligible for this task (the
        director's confirmation is the source), then transfer the latest checkpoint to it.
        Requires the owner's latest checkpoint; a repeat returns the original transfer.
        """
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        reason = request.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError("Record why the director is handing this assignment off")
        with self.transaction() as db:
            backup = self._project_backup(db, workspace)
            if not backup:
                raise Conflict("This project has no standing backup agent")
            item = db.execute("SELECT * FROM hub_work_items WHERE workspace=? AND id=?",
                              (workspace, task_id)).fetchone()
            if not item:
                raise KeyError("Project task not found")
            self._require_open_assignment(db, item)
            latest = db.execute("""SELECT * FROM hub_checkpoints WHERE workspace=? AND task_id=?
                ORDER BY id DESC LIMIT 1""", (workspace, task_id)).fetchone()
            if not latest:
                raise Conflict("Record the owner's checkpoint before handing off")
            existing = db.execute("SELECT * FROM checkpoint_transfers WHERE checkpoint_id=?",
                                  (latest["id"],)).fetchone()
            if existing and existing["successor"] == backup["agent"]:
                return dict(existing, created=False)
            if item["owner"] == backup["agent"]:
                raise Conflict("The backup agent already owns this assignment")
            today = datetime.now(timezone.utc).date().isoformat()
            recorded_at = datetime.now(timezone.utc).isoformat()
            # Assignments opened before the standing backup existed get its authorization now.
            db.execute("""INSERT OR IGNORE INTO task_authorizations
                (workspace,task_id,agent,role,source,actor,recorded_at)
                VALUES (?,?,?,'successor',?,'director',?)""",
                (workspace, task_id, backup["agent"],
                 f"Standing backup for {workspace}: {backup.get('source', 'director instruction')}"[:500],
                 recorded_at))
            db.execute("""INSERT INTO agent_project_status
                (workspace,task_id,agent,assignment,availability,eligibility,source,
                 observed_at,recorded_at) VALUES (?,?,?,?,'available','eligible',?,?,?)""",
                (workspace, task_id, backup["agent"], f"Backup for {item['title']}"[:300],
                 f"Director confirmed handoff to {backup.get('label') or AGENTS[backup['agent']]}"[:500],
                 today, recorded_at))
            return dict(self._transfer(db, workspace, latest["id"], backup["agent"], reason.strip()),
                        created=True)

    def resume_packet(self, workspace, task_id, hub_url):
        """Plain-text packet a backup session needs to resume an assignment from its checkpoint."""
        data = self.workspace(workspace)
        item = next((entry for entry in data["hubWorkItems"] if entry["id"] == task_id), None)
        if not item:
            raise KeyError("Project task not found")
        if item["status"] == "completed":
            raise Conflict("Operational work is complete. File a new directive to resume.")
        if item["status"] == "accepted":
            raise Conflict("This assignment is accepted; register a new candidate before resuming work")
        backup = item["backup"] or {}
        transfer = item["transfers"][-1] if item["transfers"] else None
        if not transfer or item["owner"] != backup.get("agent"):
            raise Conflict("This assignment has not been handed off to its backup")
        checkpoint = next((c for c in item["checkpoints"] if c["id"] == transfer["checkpoint_id"]),
                          item["latestCheckpoint"])
        workflow = next((w for w in data["directiveWorkflows"] if w["id"] == item["source_directive_id"]), None)
        directive = next((r for r in (workflow or {}).get("revisions", [])
                          if r["revision"] == item["source_revision"]), None)
        name = "Claudius" if backup.get("agent") == "claude" else AGENTS.get(backup.get("agent"), "Backup")
        link = data.get("workspaceLink") or {}
        lines = [
            f"# Resume assignment: {item['title']}",
            f"Create XP Hub · {data.get('name', workspace)} · assignment {item['id']}",
            f"Handed off: {AGENTS[transfer['previous_owner']]} → {name} · {transfer['recorded_at']} · "
            f"Director's reason: {transfer['reason']}",
            "",
            f"Session: {backup.get('label') or name}.",
            "Work only on this assignment. Do not use or disturb the Hollow Wood PowerShell session or its worktree.",
            "Do not push to GitHub, merge, or change another agent's uncommitted work without the director's approval.",
            "",
            f"Project workspace: {link.get('path') or 'Not recorded'}",
            f"Branch: {checkpoint['branch'] if checkpoint else item['branch'] or 'Not recorded'}",
            f"Resume from revision: {checkpoint['revision'] if checkpoint else item['revision'] or 'Not recorded'}",
            "",
            f"## Source directive #{item['source_directive_id']}, revision {item['source_revision']}",
            f"Scope: {directive['scope']}" if directive else "Directive text not found in this project.",
            directive["body"] if directive else "",
            "",
        ]
        if checkpoint:
            lines += [
                f"## Latest checkpoint ({AGENTS[checkpoint['owner']]}, recorded by "
                f"{'Director' if checkpoint['actor'] == 'director' else AGENTS.get(checkpoint['actor'], checkpoint['actor'])}, "
                f"{checkpoint['recorded_at']})",
                f"Completed: {checkpoint['completed']}",
                f"Outstanding: {checkpoint['outstanding']}",
                f"Blocker: {checkpoint['blocker'] or 'None recorded'}",
                f"Next action: {checkpoint['next_action']}",
                "Evidence:", *[f"- {reference}" for reference in checkpoint["evidence"]], "",
            ]
        lines.append(f"When you stop, record a checkpoint for this assignment in Create XP Hub: {hub_url}")
        return "\n".join(lines)

    def record_session_launch(self, workspace, task_id, record):
        with self.transaction() as db:
            cursor = db.execute("""INSERT INTO session_launches
                (workspace,task_id,transfer_id,agent,session_id,session_name,packet_path,
                 working_directory,trigger,status,detail,launched_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (workspace, task_id, record.get("transfer_id"), record["agent"], record.get("session_id"),
                 record["session_name"], record["packet_path"], record.get("working_directory"),
                 record["trigger"], record["status"], record["detail"],
                 datetime.now(timezone.utc).isoformat()))
            return dict(db.execute("SELECT * FROM session_launches WHERE id=?",
                                   (cursor.lastrowid,)).fetchone())

    def backup(self, destination):
        with closing(sqlite3.connect(self.path)) as source, closing(sqlite3.connect(destination)) as target:
            source.backup(target)
