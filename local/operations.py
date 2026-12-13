"""Create XP Hub operations: agent availability and role-based backup routing.

Hub profile only (the MycoHub profile's schema and behaviour are unchanged).

Availability
    The director (or an agent, through the API) records an agent's availability as an
    append-only event: available / busy / limit (at its usage limit) / offline, an optional
    "until" time, a required note, the source (director, agent or automatic) and when.
    Records the Hub already keeps (an agent's project status, e.g. after it answered a test)
    count as automatic observations. The newest wins. A state older than STALE_HOURS is
    flagged stale; a state whose "until" has passed is flagged expired.

Routing
    Each role (Engineering, Engineering support, QA & architecture, Research, Automation)
    has a lead, an ordered list of backups and an on/off switch for automatic routing.
    A directive's role is the role its addressed agent leads. When a directive revision is
    approved and its role's lead is known to be out (at its usage limit or offline), the Hub
    routes it to the first available backup and records why; if no one is available it records that, and the Needs-you queue
    says so. It never routes to an agent that is not available. The director can undo the
    routing, assign another agent, or re-check. Routing applies to new dispatches only;
    in-progress assignments keep the director-confirmed handoff.
"""
from datetime import datetime, timedelta, timezone
import json

STALE_HOURS = 12
STATES = {"available": "Available", "busy": "Busy", "limit": "At usage limit", "offline": "Offline"}
SOURCES = ("director", "agent", "automatic")
ROUTE_KINDS = ("auto", "director", "undo", "none")
# The Hub's older status vocabulary (agent_project_status) mapped onto availability states.
FROM_STATUS = {"available": "available", "busy": "busy", "unavailable": "offline", "unknown": "unknown"}
DEFAULT_ROLES = (
    ("engineering", "Engineering", "claude", ["copilot"]),
    ("engineering-support", "Engineering support", "copilot", ["claude"]),
    ("qa", "QA & architecture", "codex", ["gemini"]),
    ("research", "Research", "gemini", ["codex"]),
    ("automation", "Automation", "hydrogen", ["claude"]),
)


def _now():
    return datetime.now(timezone.utc)


def _parse(moment):
    if not moment:
        return None
    try:
        value = datetime.fromisoformat(str(moment).replace("Z", "+00:00"))
    except ValueError:
        try:
            value = datetime.fromisoformat(str(moment)[:10])
        except ValueError:
            return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def create_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS agent_availability_events (
        id INTEGER PRIMARY KEY, agent TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('available','busy','limit','offline')),
        until TEXT, note TEXT NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('director','agent','automatic')),
        actor TEXT NOT NULL, recorded_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS role_routes (
        role TEXT PRIMARY KEY, label TEXT NOT NULL, lead TEXT NOT NULL, backups TEXT NOT NULL,
        auto INTEGER NOT NULL DEFAULT 1, position INTEGER NOT NULL, updated_at TEXT NOT NULL)""")
    for position, (role, label, lead, backups) in enumerate(DEFAULT_ROLES):
        db.execute("""INSERT OR IGNORE INTO role_routes VALUES (?,?,?,?,1,?,?)""",
                   (role, label, lead, json.dumps(backups), position, _now().isoformat()))
    db.execute("""CREATE TABLE IF NOT EXISTS directive_routes (
        id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, directive_id INTEGER NOT NULL,
        revision INTEGER NOT NULL, role TEXT NOT NULL, from_agent TEXT NOT NULL, to_agent TEXT,
        kind TEXT NOT NULL CHECK (kind IN ('auto','director','undo','none')),
        reason TEXT NOT NULL, actor TEXT NOT NULL, recorded TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS acknowledgement_starts (
        workspace TEXT NOT NULL, directive_id INTEGER NOT NULL, revision INTEGER NOT NULL,
        branch TEXT, start_revision TEXT, PRIMARY KEY (workspace, directive_id, revision))""")


class OperationsMixin:
    """Mixed into Store; uses self.transaction(), self.assignments_on_dispatch and CREW names."""

    # ------------------------------------------------------------ availability
    def _crew_names(self):
        from store import CREW
        return dict(CREW, gpt="GPT", buffy="Buffy", duet="Duet")

    def _availability(self, db, agent, now=None):
        """The agent's current availability: the newest of its availability events and the
        project statuses the Hub already records (automatic)."""
        now = now or _now()
        candidates = []
        row = db.execute("""SELECT * FROM agent_availability_events WHERE agent=?
            ORDER BY recorded_at DESC, id DESC LIMIT 1""", (agent,)).fetchone()
        if row:
            candidates.append({"state": row["state"], "until": row["until"], "note": row["note"],
                               "source": row["source"], "actor": row["actor"], "at": row["recorded_at"]})
        try:
            status = db.execute("""SELECT * FROM agent_project_status WHERE agent=?
                ORDER BY observed_at DESC, id DESC LIMIT 1""", (agent,)).fetchone()
        except Exception:  # noqa: BLE001 - a store without the table (never in practice)
            status = None
        if status and status["availability"] in FROM_STATUS:
            checkpoint_limit = (status["availability"] == "unavailable" and
                                status["source"].startswith("Usage limit reached; recorded with checkpoint #"))
            candidates.append({"state": "limit" if checkpoint_limit else FROM_STATUS[status["availability"]], "until": None,
                               "note": status["source"], "source": "automatic", "actor": "hub",
                               "at": status["recorded_at"] if checkpoint_limit else status["observed_at"]})
        if not candidates:
            return {"state": "unknown", "label": "Unknown", "source": None, "note": None, "at": None,
                    "until": None, "stale": False, "expired": False, "available": False}
        current = max(candidates, key=lambda entry: _parse(entry["at"]) or datetime.min.replace(tzinfo=timezone.utc))
        at, until = _parse(current["at"]), _parse(current["until"])
        stale = not at or at > now or now - at > timedelta(hours=STALE_HOURS)
        expired = bool(until and until <= now)
        return dict(current, label=STATES.get(current["state"], current["state"]), stale=stale,
                    expired=expired, available=current["state"] == "available" and not expired and not stale)

    def availability(self, agent):
        with self.transaction() as db:
            return self._availability(db, agent)

    def availability_history(self, agent, limit=50):
        with self.transaction() as db:
            return [dict(row) for row in db.execute("""SELECT * FROM agent_availability_events
                WHERE agent=? ORDER BY recorded_at DESC, id DESC LIMIT ?""", (agent, limit))]

    def set_availability(self, agent, request):
        if not self.assignments_on_dispatch:
            raise KeyError("Route not found")
        if agent not in self._crew_names():
            raise KeyError("Agent not found")
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        state, note = request.get("state"), request.get("note")
        until, recorded_by = request.get("until") or None, request.get("recordedBy", "director")
        if state not in STATES:
            raise ValueError("Choose Available, Busy, At usage limit or Offline")
        if not isinstance(note, str) or not note.strip() or len(note) > 300:
            raise ValueError("Add a short note (1 to 300 characters), e.g. how you confirmed it")
        if until is not None and (not isinstance(until, str) or not _parse(until)):
            raise ValueError("'Until' must be a date and time")
        if recorded_by not in ("director", agent):
            raise ValueError("Availability is set by the director or by the agent itself")
        source = "director" if recorded_by == "director" else "agent"
        recorded = _now().isoformat()
        with self.transaction() as db:
            cursor = db.execute("""INSERT INTO agent_availability_events
                (agent,state,until,note,source,actor,recorded_at) VALUES (?,?,?,?,?,?,?)""",
                (agent, state, _parse(until).isoformat() if until else None, note.strip(), source,
                 recorded_by, recorded))
            return dict(id=cursor.lastrowid, agent=agent, state=state, label=STATES[state],
                        until=_parse(until).isoformat() if until else None, note=note.strip(),
                        source=source, actor=recorded_by, recorded_at=recorded)

    # ------------------------------------------------------------ roles
    def _roles(self, db):
        return [dict(row, backups=json.loads(row["backups"]), auto=bool(row["auto"]))
                for row in db.execute("SELECT * FROM role_routes ORDER BY position")]

    def roles(self):
        if not self.assignments_on_dispatch:
            raise KeyError("Route not found")
        with self.transaction() as db:
            roles = self._roles(db)
            for role in roles:
                role["leadAvailability"] = self._availability(db, role["lead"])
            return roles

    def update_role(self, role, request):
        if not self.assignments_on_dispatch:
            raise KeyError("Route not found")
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        names = self._crew_names()
        lead, backups, auto = request.get("lead"), request.get("backups"), request.get("auto")
        if lead not in names:
            raise ValueError("Choose a lead from the crew")
        if not isinstance(backups, list) or len(backups) > 4 or any(b not in names for b in backups):
            raise ValueError("Backups must be up to four crew members")
        backups = [b for i, b in enumerate(backups) if b != lead and b not in backups[:i]]
        if not isinstance(auto, bool):
            raise ValueError("Automatic routing must be on or off")
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM role_routes WHERE role=?", (role,)).fetchone():
                raise KeyError("Role not found")
            db.execute("UPDATE role_routes SET lead=?, backups=?, auto=?, updated_at=? WHERE role=?",
                       (lead, json.dumps(backups), int(auto), _now().isoformat(), role))
            return next(r for r in self._roles(db) if r["role"] == role)

    def _role_for(self, db, agent):
        for role in self._roles(db):
            if role["lead"] == agent:
                return role
        return None

    # ------------------------------------------------------------ routing
    def _route_rows(self, db, workspace, directive_id, revision):
        return [dict(row) for row in db.execute("""SELECT * FROM directive_routes WHERE workspace=?
            AND directive_id=? AND revision=? ORDER BY id""", (workspace, directive_id, revision))]

    def _recipient(self, db, workspace, directive_id, revision, addressed):
        """Who the revision goes to now: the latest routing decision, else the addressed agent."""
        rows = self._route_rows(db, workspace, directive_id, revision) if self.assignments_on_dispatch else []
        last = rows[-1] if rows else None
        if last and last["kind"] in ("auto", "director") and last["to_agent"]:
            return last["to_agent"], last
        return addressed, last

    def _route_on_approval(self, db, workspace, directive_id, revision, addressed):
        """Called when a revision is approved: route it if its role's lead is not available."""
        names = self._crew_names()
        role = self._role_for(db, addressed)
        if not role or not role["auto"]:
            return None
        lead = self._availability(db, addressed)
        # Route only when the lead is known to be out (at its usage limit or offline, and not past
        # its "until"). Unknown or busy leads keep the directive: the Hub does not guess.
        if lead["state"] not in ("limit", "offline") or lead["expired"] or lead["stale"]:
            return None
        why = f"{names.get(addressed, addressed)} {lead['label'].lower() if lead['state'] != 'unknown' else 'availability unknown'}"
        if lead["at"] and lead["state"] != "unknown":
            why += f" since {lead['at'][:16].replace('T', ' ')} UTC"
        import studio_ops
        policy = studio_ops.resources(db)
        allowed = json.loads(db.execute("SELECT config FROM workspaces WHERE id=?", (workspace,)).fetchone()[0]).get("allowedAgents")
        capacity_routing = lead["state"] == "limit" and addressed in policy["heldAgents"]
        verified_backups = {entry["agent"] for entry in policy["modelOptions"]}
        for backup in role["backups"]:
            if (allowed and backup not in allowed) or backup in policy["heldAgents"]:
                continue
            if capacity_routing and backup not in verified_backups:
                continue
            state = self._availability(db, backup)
            if state["available"] and not state["stale"]:
                return self._add_route(db, workspace, directive_id, revision, role["role"], addressed, backup,
                    "auto", f"{why}; routed to {names.get(backup, backup)} ({role['label']} backup)", "hub")
        return self._add_route(db, workspace, directive_id, revision, role["role"], addressed, None, "none",
            f"{why}; no {role['label']} backup is available", "hub")

    def _add_route(self, db, workspace, directive_id, revision, role, from_agent, to_agent, kind, reason, actor):
        recorded = _now().isoformat()
        cursor = db.execute("""INSERT INTO directive_routes
            (workspace,directive_id,revision,role,from_agent,to_agent,kind,reason,actor,recorded)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (workspace, directive_id, revision, role, from_agent, to_agent, kind, reason, actor, recorded))
        return dict(id=cursor.lastrowid, workspace=workspace, directive_id=directive_id, revision=revision,
                    role=role, from_agent=from_agent, to_agent=to_agent, kind=kind, reason=reason,
                    actor=actor, recorded=recorded)

    def route_directive(self, workspace, directive_id, request):
        """The director's controls: undo the routing, assign an agent, or re-check availability."""
        if not self.assignments_on_dispatch:
            raise KeyError("Route not found")
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        action, revision, agent = request.get("action"), request.get("revision"), request.get("agent")
        if type(revision) is not int or revision < 1:
            raise ValueError("Expected a directive revision")
        names = self._crew_names()
        with self.transaction() as db:
            directive = db.execute("""SELECT * FROM directive_revisions WHERE workspace=? AND directive_id=?
                AND revision=?""", (workspace, directive_id, revision)).fetchone()
            if not directive:
                raise KeyError("Directive revision not found")
            if db.execute("""SELECT 1 FROM directive_events WHERE workspace=? AND directive_id=? AND revision=?
                    AND kind='manual-dispatch'""", (workspace, directive_id, revision)).fetchone():
                from store import Conflict
                raise Conflict("This revision has already been dispatched; routing applies to new dispatches only")
            addressed = directive["agent"]
            role = self._role_for(db, addressed)
            role_id = role["role"] if role else "unassigned"
            if action == "undo":
                return self._add_route(db, workspace, directive_id, revision, role_id, addressed, addressed,
                    "undo", f"Director undid the routing; back to {names.get(addressed, addressed)}", "director")
            if action == "assign":
                if agent not in names:
                    raise ValueError("Choose an agent from the crew")
                state = self._availability(db, agent)
                if not state["available"] and not request.get("anyway"):
                    from store import Conflict
                    raise Conflict(f"{names[agent]} is not available ({state['label']}). Set their availability first.")
                return self._add_route(db, workspace, directive_id, revision, role_id, addressed, agent,
                    "director", f"Director assigned it to {names[agent]}", "director")
            if action == "recheck":
                return self._route_on_approval(db, workspace, directive_id, revision, addressed) or self._add_route(
                    db, workspace, directive_id, revision, role_id, addressed, addressed, "undo",
                    f"Re-checked: {names.get(addressed, addressed)} is not marked out, so it stays with them", "director")
            raise ValueError("Choose undo, assign or recheck")

    # ------------------------------------------------------------ acknowledgement start
    def _save_start(self, db, workspace, directive_id, revision, branch, start):
        db.execute("""INSERT OR IGNORE INTO acknowledgement_starts VALUES (?,?,?,?,?)""",
                   (workspace, directive_id, revision, branch, start))

    def _start(self, db, workspace, directive_id, revision):
        row = db.execute("""SELECT branch,start_revision FROM acknowledgement_starts WHERE workspace=?
            AND directive_id=? AND revision=?""", (workspace, directive_id, revision)).fetchone()
        return {"branch": row["branch"], "revision": row["start_revision"]} if row else None
