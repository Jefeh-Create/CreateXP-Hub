"""Durable director decisions and manually attested execution for the Studio profile."""
from datetime import datetime, timezone
import sqlite3

DECISIONS = (
    ("Internal authentication", "Conditionally approved for named trusted Tailnet devices. Protect server and client credentials, rehearse rotation and device removal. Attribution is reported. Individual access control requires a separate external release review."),
    ("Database recovery", "Preserve and hold. Stop all writers including legacy processes. Stage to new paths, verify hashes and retain safety and evidence off-host. Director selects later records and separately approves cutover. Preserve identifiers and relationships; verify integrity and workflow after recovery."),
)


def create_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS studio_decisions (
        id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
        title TEXT NOT NULL, ruling TEXT NOT NULL, source TEXT NOT NULL, recorded TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_runs (
        id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, assignment TEXT NOT NULL,
        owner TEXT NOT NULL, repository TEXT NOT NULL, branch TEXT NOT NULL,
        run_ref TEXT NOT NULL, state TEXT NOT NULL, evidence TEXT NOT NULL, recorded TEXT NOT NULL,
        FOREIGN KEY(workspace,assignment) REFERENCES hub_work_items(workspace,id))""")
    if "reporter" not in {row[1] for row in db.execute("PRAGMA table_info(studio_runs)")}:
        db.execute("ALTER TABLE studio_runs ADD COLUMN reporter TEXT NOT NULL DEFAULT 'director'")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_holds (
        workspace TEXT, directive_id INTEGER, revision INTEGER, state TEXT NOT NULL, reason TEXT NOT NULL,
        PRIMARY KEY(workspace,directive_id,revision),
        FOREIGN KEY(workspace,directive_id,revision) REFERENCES directive_revisions(workspace,directive_id,revision))""")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_thresholds (
        id INTEGER PRIMARY KEY, percent INTEGER NOT NULL, source TEXT NOT NULL, recorded TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_capacity_sources (
        observation INTEGER PRIMARY KEY REFERENCES capacity_observations(id), kind TEXT NOT NULL, model TEXT NOT NULL)""")


    db.execute("""CREATE TABLE IF NOT EXISTS studio_permissions (
        workspace TEXT NOT NULL, directive_id INTEGER NOT NULL, revision INTEGER NOT NULL,
        agent TEXT NOT NULL, qualification TEXT NOT NULL, actor TEXT NOT NULL, recorded TEXT NOT NULL,
        PRIMARY KEY(workspace,directive_id,revision,agent),
        FOREIGN KEY(workspace,directive_id,revision) REFERENCES directive_revisions(workspace,directive_id,revision))""")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_completions (
        workspace TEXT NOT NULL, task_id TEXT NOT NULL, checkpoint_id INTEGER NOT NULL UNIQUE
        REFERENCES hub_checkpoints(id), outcome TEXT NOT NULL, evidence TEXT NOT NULL,
        actor TEXT NOT NULL CHECK(actor='director'), recorded TEXT NOT NULL,
        PRIMARY KEY(workspace,task_id),
        FOREIGN KEY(workspace,task_id) REFERENCES hub_work_items(workspace,id))""")
    for table in ("studio_completions","studio_permissions","studio_decisions","studio_holds","studio_runs","studio_thresholds","studio_capacity_sources"):
        for verb in ("UPDATE","DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{verb} BEFORE {verb} ON {table}
                BEGIN SELECT RAISE(ABORT,'Studio history is append-only'); END""")


def field(body, key, limit=500):
    value = body.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Enter {key} (up to {limit} characters)")
    return value.strip()


def now():
    return datetime.now(timezone.utc).isoformat()


def seed_decisions(db, workspace):
    if workspace != "mycohub":
        return
    source = "Jeffry Batista · Operational Readiness & Workflow Activation · 2026-12-12"
    for title, ruling in DECISIONS:
        if not db.execute("SELECT 1 FROM studio_decisions WHERE workspace=? AND source=? AND title=?",
                          (workspace, source, title)).fetchone():
            db.execute("INSERT INTO studio_decisions VALUES(NULL,?,?,?,?,?)",
                       (workspace, title, ruling, source, now()))


def record_decision(db, workspace, body):
    db.execute("INSERT INTO studio_decisions VALUES(NULL,?,?,?,?,?)",
               (workspace, field(body,"title",160), field(body,"ruling",4000), field(body,"source"), now()))


def runs(db, workspace, assignment):
    return [dict(row) for row in db.execute(
        "SELECT * FROM studio_runs WHERE workspace=? AND assignment=? ORDER BY id DESC", (workspace,assignment))]


def active_run(db, workspace, assignment):
    row = db.execute("SELECT state FROM studio_runs WHERE workspace=? AND assignment=? ORDER BY id DESC LIMIT 1",
                     (workspace, assignment)).fetchone()
    return row and row["state"] == "running"


def record_run(store, db, workspace, body):
    from store import Conflict
    assignment = field(body, "taskId", 80)
    item = db.execute("SELECT * FROM hub_work_items WHERE workspace=? AND id=?", (workspace,assignment)).fetchone()
    if not item:
        raise KeyError("Assignment not found")
    store._require_open_assignment(db, item)
    owner = field(body, "owner", 80)
    if owner != item["owner"]:
        raise Conflict("Assignment owner changed. Reload the assignment.")
    history = runs(db, workspace, assignment)
    state = body.get("state")
    if state not in ("running", "interrupted", "failed", "finished"):
        raise ValueError("Select an execution state")
    active = history and history[0]["state"] == "running"
    if state == "running":
        if item["source_directive_id"] and not db.execute("""SELECT 1 FROM directive_events
            WHERE workspace=? AND directive_id=? AND revision=? AND kind='acknowledged'""",
            (item["source_workspace"],item["source_directive_id"],item["source_revision"])).fetchone():
            raise Conflict("Record receipt of the exact directive revision before reporting execution")
        if active:
            raise Conflict("An execution is already open for this assignment")
        import json
        repository = json.loads(db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()[0]).get("repository")
        if not repository:
            raise ValueError("Register the project repository before recording execution")
        branch, ref = field(body,"branch",200), field(body,"runRef",200)
        conflict = db.execute("""SELECT 1 FROM studio_runs r WHERE r.state='running'
            AND r.repository=? AND r.branch=? AND r.id=(SELECT MAX(id) FROM studio_runs
            WHERE workspace=r.workspace AND assignment=r.assignment)""",(repository,branch)).fetchone()
        if conflict:
            raise Conflict("Another assignment has an open execution on this repository and branch")
    else:
        if not active or str(history[0]["id"]) != str(body.get("expectedRun")):
            raise Conflict("Select the current open execution before recording its outcome")
        repository, branch, ref = (history[0][k] for k in ("repository","branch","run_ref"))
    reporter = body.get("recordedBy","director")
    if reporter not in ("director",owner):
        raise ValueError("Execution reports must identify the owner or recording director")
    db.execute("INSERT INTO studio_runs VALUES(NULL,?,?,?,?,?,?,?,?,?,?)",
               (workspace,assignment,owner,repository,branch,ref,state,field(body,"evidence",1000),now(),reporter))


def _capacity_time(value):
    """Compare instants, not ISO strings with potentially different offsets."""
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    except (AttributeError, ValueError):
        return None


def resources(db):
    threshold = db.execute("SELECT percent FROM studio_thresholds ORDER BY id DESC LIMIT 1").fetchone()
    percent = threshold[0] if threshold else 85
    instant = datetime.now(timezone.utc)
    rows = db.execute("""SELECT o.*, COALESCE(s.kind,'manual') AS kind, COALESCE(s.model,'') AS model
        FROM capacity_observations o LEFT JOIN studio_capacity_sources s ON s.observation=o.id
        ORDER BY o.observed_at DESC,o.id DESC""")
    latest, memberships, breaches, reductions = {}, {}, {}, {}
    earliest = datetime.min.replace(tzinfo=timezone.utc)
    for row in rows:
        pool = (row["provider"].strip().casefold(), row["account"].strip().casefold())
        if pool[1] in ("", "not recorded"):
            pool += (row["agent"],)
        memberships.setdefault(row["agent"], set()).add(pool)
        key = (pool, (row["window_label"] or "").strip().casefold())
        observed, reset, recorded = map(_capacity_time, (row["observed_at"], row["resets_at"], row["recorded_at"]))
        valid_time = observed and recorded and observed <= min(instant, recorded)
        freshness = ("unknown" if not valid_time else
                     "expired" if reset and reset <= instant else
                     "stale" if (instant-observed).days >= 7 else
                     "reset unknown" if not reset else "current")
        sample = dict(row, policy="unknown", freshness=freshness)
        # Keep the latest report for display, even if it has no policy authority.
        rank = (observed or earliest, row["id"])
        if key not in latest or rank > latest[key][0]:
            latest[key] = (rank, sample)
        kind, used = row["kind"], row["usage_consumed"]
        if (kind not in ("manual", "verified") or not valid_time or not reset or reset <= instant
                or not key[1] or row["usage_unit"] != "%" or used is None or not 0 <= used <= 100):
            continue
        if used >= percent:
            # An existing breach survives aging until its own reset. Equal times favor the hold.
            if (key, kind) not in breaches or observed > breaches[key, kind][0]:
                breaches[key, kind] = (observed, sample)
        elif freshness == "current":
            sample["policy"] = "below threshold"
            # Manual reports can resolve manual holds only. Never upgrade them to verified.
            levels = ("manual", "verified") if kind == "verified" else ("manual",)
            for level in levels:
                reductions[key, level] = max(observed, reductions.get((key, level), earliest))

    latest = {key: sample for key, (_, sample) in latest.items()}
    guarded = set()
    for (key, kind), (when, breach) in breaches.items():
        if reductions.get((key, kind), earliest) > when:
            continue
        guarded.add(key[0])
        window = latest[key]
        window["policy"] = "reserve"
        if window["id"] != breach["id"]:
            window.setdefault("reserveEvidence", []).append(dict(breach, policy="reserve"))
    for (pool, _), window in latest.items():
        window["members"] = sorted(a for a, pools in memberships.items() if pool in pools)
    options = []
    for agent, pools in memberships.items():
        if pools & guarded:
            continue
        for pool in pools:
            windows = [row for (key,_),row in latest.items() if key == pool]
            verified = {row["window_label"].strip().casefold() for row in windows if row["policy"] == "below threshold" and row["kind"] == "verified"}
            if len(pool) != 2 or not verified.intersection({"5h","5-hour","short"}) or "weekly" not in verified:
                continue
            for model in sorted({row["model"] for row in windows if row["model"] and row["agent"] == agent and row["policy"] == "below threshold" and row["kind"] == "verified"}):
                options.append(dict(agent=agent,model=model,pool=" / ".join(pool)))
    return {"threshold":percent,"windows":list(latest.values()),"modelOptions":options,
            "heldAgents":sorted(agent for agent,pools in memberships.items() if pools & guarded)}


def set_threshold(db, body):
    value = str(body.get("percent",""))
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 100:
        raise ValueError("Enter a whole conservation threshold from 1 to 100")
    db.execute("INSERT INTO studio_thresholds VALUES(NULL,?,?,?)",(int(value),field(body,"source"),now()))


def hold(db, workspace, body):
    from store import Conflict
    did, rev = body.get("directiveId"),body.get("revision")
    row = db.execute("SELECT MAX(revision) FROM directive_revisions WHERE workspace=? AND directive_id=?",
                     (workspace,did)).fetchone()
    if not row[0] or str(row[0]) != str(rev):
        raise Conflict("Only the current directive revision can be held")
    if db.execute("SELECT 1 FROM directive_events WHERE workspace=? AND directive_id=? AND revision=? AND kind='manual-dispatch'",
                  (workspace,did,rev)).fetchone():
        raise Conflict("This revision has already been dispatched")
    state = body.get("state")
    if state not in ("deferred","rejected"):
        raise ValueError("Select defer or reject")
    try:
        db.execute("INSERT INTO studio_holds VALUES(?,?,?,?,?)",(workspace,did,rev,state,field(body,"reason",1000)))
    except sqlite3.IntegrityError as exc:
        raise Conflict("This revision already has a decision. File a new revision.") from exc


def ensure_released(db, workspace, did, rev):
    from store import Conflict
    if db.execute("SELECT 1 FROM studio_holds WHERE workspace=? AND directive_id=? AND revision=?",
                  (workspace,did,rev)).fetchone():
        raise Conflict("This revision is on hold. File and approve a new revision.")
