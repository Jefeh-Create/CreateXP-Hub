"""SQLite workflow and append-only evidence for the local Phase 1 pilot."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3


class Conflict(ValueError):
    pass


AGENTS = {
    "claude": "Claude Code", "codex": "Codex", "gemini": "Gemini",
    "copilot": "GitHub Copilot", "gpt": "GPT",
}


class Store:
    def __init__(self, path, configs):
        self.path = path
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2):
                raise ValueError("Unsupported database version")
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
            db.execute("PRAGMA user_version = 2")
            for config in configs:
                db.execute("INSERT OR IGNORE INTO workspaces VALUES (?, ?)",
                           (config["id"], json.dumps({k:v for k,v in config.items() if k != "tasks"})))
                for task in config["tasks"]:
                    self.validate_task(task)
                    db.execute("INSERT OR IGNORE INTO tasks (workspace,id,config) VALUES (?,?,?)",
                               (config["id"], task["id"], json.dumps(task)))

    @staticmethod
    def validate_task(task):
        if not isinstance(task.get("id"), str) or not re.fullmatch("[a-z0-9-]{1,80}", task["id"]):
            raise ValueError("A task id must use lowercase letters, numbers, and hyphens")
        for field in ("candidate", "baseline"):
            value = task.get(field)
            if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
                raise ValueError("A full commit SHA is required")
        if (not isinstance(task.get("author"), str) or not isinstance(task.get("reviewer"), str)
                or task["author"].casefold() == task["reviewer"].casefold()):
            raise ValueError("The reviewer must be independent of the author")
        evidence = task.get("evidence")
        if evidence is not None and (not isinstance(evidence, list) or not evidence
                or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in evidence)):
            raise ValueError("At least one evidence reference of 1 to 500 characters is required")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()

    def workspace(self, workspace):
        with self.transaction() as db:
            row = db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()
            if not row:
                raise KeyError("Workspace not found")
            data = json.loads(row["config"])
            data["tasks"] = []
            data["correspondence"] = [dict(item) for item in db.execute(
                "SELECT * FROM correspondence WHERE workspace=? ORDER BY id DESC", (workspace,))]
            for item in db.execute("SELECT * FROM tasks WHERE workspace=? ORDER BY id", (workspace,)):
                history = db.execute("SELECT * FROM events WHERE workspace=? AND task=? ORDER BY revision",
                                     (workspace, item["id"]))
                data["tasks"].append(dict(json.loads(item["config"]), state=item["state"],
                    revision=item["revision"], history=[dict(json.loads(event["record"]),
                    revision=event["revision"], recorded=event["recorded"], prior=event["prior"],
                    state=event["state"]) for event in history]))
            return data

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
        task = {
            "id": request.get("id"),
            "title": title.strip(),
            "candidate": request.get("candidate"),
            "baseline": request.get("baseline"),
            "author": "claude",
            "reviewer": "codex",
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
        if branch_state is not None:
            task["branchState"] = branch_state
        if engineering_result is not None:
            task["engineeringResult"] = engineering_result.strip()
        self.validate_task(task)
        task["scope"] = request.get("scope", title.strip())
        if not isinstance(task["scope"], str) or not task["scope"].strip() or len(task["scope"]) > 4000:
            raise ValueError("Candidate scope exceeds its 4000-character limit")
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
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id=?", (workspace,)).fetchone():
                raise KeyError(workspace)
            if kind == "dispatch" and parent is None:
                raise ValueError("A dispatch must reference its directive")
            if parent is not None:
                if type(parent) is not int or kind == "directive":
                    raise ValueError("Invalid directive reference")
                if not db.execute("""SELECT 1 FROM correspondence
                    WHERE id=? AND workspace=? AND agent=? AND kind='directive'""",
                    (parent, workspace, agent)).fetchone():
                    raise ValueError("Choose a directive for this agent in this workspace")
            if kind == "dispatch" and db.execute("""SELECT 1 FROM correspondence
                    WHERE workspace=? AND parent=? AND kind='dispatch'""", (workspace, parent)).fetchone():
                raise Conflict("Manual dispatch is already recorded")
            db.execute("""INSERT INTO correspondence
                (workspace,parent,agent,kind,title,body,source,recorded) VALUES (?,?,?,?,?,?,?,?)""",
                (workspace, parent, agent, kind, title.strip(), body.strip(), source.strip(),
                 datetime.now(timezone.utc).isoformat()))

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
                if outcome not in ("pass", "fix-first", "inconclusive"):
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
                    if not latest_qa or latest_qa["outcome"] != "pass":
                        raise Conflict("A passing independent QA is required before acceptance")
                next_state = outcome
                actor = attributed_to = "director"
            else:
                raise Conflict("This action is not available in the current state")
            record = dict(kind=kind, outcome=outcome, actor=actor, attributedTo=attributed_to,
                          note=note.strip(), candidate=task["candidate"], source=task["source"])
            if kind == "qa":
                record["evidence"] = evidence.strip() if evidence else task["source"]
            db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)", (workspace, task_id, revision + 1,
                datetime.now(timezone.utc).isoformat(), prior, next_state, json.dumps(record)))
            db.execute("UPDATE tasks SET state=?, revision=? WHERE workspace=? AND id=?",
                       (next_state, revision + 1, workspace, task_id))

    def backup(self, destination):
        with closing(sqlite3.connect(self.path)) as source, closing(sqlite3.connect(destination)) as target:
            source.backup(target)
