"""Local MycoHub and Create XP Hub entry point.

Run `python local/server.py` for the original MycoHub service, or
`python local/server.py --profile createxp-hub` for Create XP Hub.
"""
import argparse
import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets
import shutil
import sys
import sqlite3
import subprocess
import threading
import time
import uuid
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from mimetypes import guess_type

from github_sync import GitHubUnavailable, list_branches, list_commits
from gemini_launch import launch as launch_gemini, runs as gemini_runs
from manifest import ManifestError, validate_manifests
from store import Conflict, Store
from maintenance_lock import DatabaseLease

ROOT = Path(__file__).resolve().parents[1]
ROUTE = re.compile(r"/api/workspaces/([a-z0-9-]+)(?:/tasks/([a-z0-9-]+)/records)?")
CORRESPONDENCE = re.compile(r"/api/workspaces/([a-z0-9-]+)/correspondence")
CANDIDATES = re.compile(r"/api/workspaces/([a-z0-9-]+)/candidates")
DIRECTIVE_ACTION = re.compile(
    r"/api/workspaces/([a-z0-9-]+)/directives/(\d+)/(revisions|approve|dispatch|acknowledge|routing|launch-gemini)")
AGENT_OFFICE = re.compile(r"/api/agents/([a-z0-9-]{1,40})")
AGENT_AVAILABILITY = re.compile(r"/api/agents/([a-z0-9-]{1,40})/availability")
ROLE_ROUTE = re.compile(r"/api/roles/([a-z0-9-]{1,40})")
SITE_BUILD = re.compile(r"/api/projects/([a-z0-9-]{1,60})/site/build")
IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9_-]{8,80}")
GITHUB_SYNC = re.compile(
    r"/api/workspaces/([a-z0-9-]+)/github-sync/(branches|preview|apply|cancel)")
PROJECT_STATUS = re.compile(r"/api/workspaces/([a-z0-9-]+)/project-status")
AUTHORIZATIONS = re.compile(r"/api/workspaces/([a-z0-9-]+)/authorizations")
CHECKPOINT_ACTION = re.compile(r"/api/workspaces/([a-z0-9-]+)/checkpoints(?:/(\d+)/transfer)?")
BACKUP_HANDOFF = re.compile(
    r"/api/workspaces/([a-z0-9-]+)/assignments/([a-z0-9-]{1,80})/(handoff|launch-session)")
ASSET = re.compile(r"/(?:js|styles|data)/[a-zA-Z0-9_/-]+\.(?:js|css|json)")
# Create XP brand artwork (the CXP mark, wordmark and app tile). Served by the Hub profile only.
BRAND_ASSET = re.compile(r"/assets/brand/[a-z0-9-]+\.(?:png|webp)")
IMAGE_TYPES = {".png": "image/png", ".webp": "image/webp"}
# The Hub's installable-app manifest (Create XP Hub only). Its service worker is /sw.js (js/sw.js).
APP_FILES = {"/manifest.webmanifest": "application/manifest+json"}
LOCAL_SERVICE = re.compile(r"http://127\.0\.0\.1:\d{2,5}/")
PROFILES = {
    # The original MycoHub service keeps its name, port, data store and workspace seeds.
    "mycohub": {"service": "MycoHub", "directory": "MycoHub", "database": "phase1.sqlite3",
                "configs": "local/workspaces", "port": 8792, "assignments_on_dispatch": False},
    # Create XP Hub is the organization's operations platform. It has its own port, data store
    # and managed-project registry, and owns the cross-project assignments created at dispatch.
    "createxp-hub": {"service": "Create XP Hub", "directory": "CreateXPHub",
                     "database": "createxp-hub.sqlite3", "configs": "local/hub-projects",
                     "port": 8810, "assignments_on_dispatch": True},
}


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def friends_preview(self, path):
        """A private preview of the friends' progress page (only with --friends-preview; off by default)."""
        if path == "/friends-preview":
            self.send_response(301)
            self.send_header("Location", "/friends-preview/")
            self.end_headers()
            return
        folder = self.server.friends_preview
        relative = path[len("/friends-preview/"):] or "index.html"
        file = (folder / relative).resolve()
        if folder not in file.parents or not file.is_file():
            return self.json(404, {"error": "Page not found"})
        kind = "application/manifest+json" if file.suffix == ".webmanifest" else (
            guess_type(file.name)[0] or "application/octet-stream")
        return self.respond(200, file.read_bytes(), kind)

    def json(self, status, obj):
        self.respond(status, json.dumps(obj).encode(), "application/json; charset=utf-8")

    def host_ok(self):
        host = self.headers.get("Host")
        return host == self.server.host or host in self.server.remote_hosts

    def origin_ok(self):
        """Writes must come from the page the request is addressed to: the local address over
        http, or an explicitly allowed private (e.g. Tailscale Serve) host over https."""
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        if host == self.server.host:
            return origin == f"http://{self.server.host}"
        return host in self.server.remote_hosts and origin == f"https://{host}"

    def remote_authorized(self):
        """Remote access requires a director credential on every request.

        TLS is terminated by the explicitly configured Tailscale Serve proxy. The
        server remains bound to loopback; never expose that upstream directly.
        """
        # A reverse proxy may forward an attacker-supplied Host header. When
        # remote access is enabled, do not treat the local Host as identity.
        if not self.server.remote_hosts:
            return True
        value = self.headers.get("Authorization", "")
        # Tailscale Serve connects from loopback, so the upstream cannot reliably
        # identify individual remote clients. Apply one shared, bounded cooldown.
        try:
            scheme, encoded = value.split(" ", 1)
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
            user, password = decoded.split(":", 1)
            valid = (scheme.lower() == "basic" and user == "director" and
                     bool(self.server.remote_secret) and
                     secrets.compare_digest(password.encode(), self.server.remote_secret.encode()))
        except (ValueError, UnicodeError, binascii.Error):
            valid = False
        # Check and update together so concurrent failed attempts cannot all
        # pass a stale cooldown check before any one of them records a failure.
        with self.server.auth_lock:
            # A shared proxy cannot identify clients. Do not let failed attempts
            # from one client deny access to a holder of the correct credential.
            blocked = not valid and time.monotonic() < self.server.auth_blocked_until
            if not blocked and value:
                if valid:
                    self.server.auth_failures = 0
                else:
                    self.server.auth_failures += 1
                    if self.server.auth_failures >= 5:
                        self.server.auth_blocked_until = time.monotonic() + 60
                        self.server.auth_failures = 0
        if blocked:
            self.send_response(429)
            self.send_header("Retry-After", "60")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if not valid:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Create XP Studio", charset="UTF-8"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
        return valid

    def do_GET(self):
        if not self.host_ok():
            return self.json(403, {"error": "Use the local MycoHub address"})
        if not self.remote_authorized():
            return
        path = urlsplit(self.path).path
        if self.server.friends_preview and (path == "/friends-preview" or path.startswith("/friends-preview/")):
            return self.friends_preview(path)
        if path == "/api/session":
            if self.headers.get("Host") == self.server.host:
                token = secrets.token_urlsafe(32)
                with self.server.auth_lock:
                    now = time.monotonic()
                    self.server.local_tokens = {key: expiry for key, expiry in self.server.local_tokens.items()
                                                if expiry > now}
                    if len(self.server.local_tokens) >= 256:
                        return self.json(503, {"error": "Too many local sessions"})
                    self.server.local_tokens[token] = now + 1800
                return self.json(200, {"token": token})
            token = secrets.token_urlsafe(32)
            with self.server.auth_lock:
                now = time.monotonic()
                self.server.remote_tokens = {key: expiry for key, expiry in self.server.remote_tokens.items()
                                             if expiry > now}
                if len(self.server.remote_tokens) >= 256:
                    return self.json(503, {"error": "Too many remote sessions"})
                self.server.remote_tokens[token] = now + 1800
            return self.json(200, {"token": token})
        if path == "/api/health":
            health = {
                "service": self.server.profile["service"],
                "profile": self.server.profile_name,
                "root": self.server.root,
                "build": self.server.build,
                "database": str(Path(self.server.store.path).resolve()),
            }
            if self.server.profile_name == "createxp-hub":
                # The exact revision being served, and whether the checkout has moved since start.
                health["buildInfo"] = build_report(self.server)
            return self.json(200, health)
        if path == "/api/projects":
            projects = self.server.store.projects()
            if self.server.profile_name == "createxp-hub":
                # Each project's checkout and service checks are independent; run them together.
                with ThreadPoolExecutor(max_workers=4) as pool:
                    statuses = pool.map(workspace_status,
                                        [project.get("workspaceLink") for project in projects])
                for project, status in zip(projects, statuses):
                    project["workspaceStatus"] = status
            return self.json(200, projects)
        if path == "/api/assignments":
            return self.json(200, self.server.store.assignments())
        if path in ("/api/studio", "/api/activity") and self.server.profile_name == "createxp-hub":
            # Read-only platform views; the MycoHub profile does not serve them.
            if path == "/api/studio":
                return self.json(200, self.server.store.studio())
            query = parse_qs(urlsplit(self.path).query)
            try:
                limit = query.get("limit", ["200"])[0]
                if not limit.isdigit():
                    raise ValueError("Limit must be between 1 and 1000")
                return self.json(200, self.server.store.activity(
                    project=query.get("project", [None])[0] or None,
                    agent=query.get("agent", [None])[0] or None, limit=int(limit)))
            except ValueError as exc:
                return self.json(400, {"error": str(exc)})
            except KeyError:
                return self.json(404, {"error": "Project not found"})
        if path == "/api/roles" and self.server.profile_name == "createxp-hub":
            return self.json(200, self.server.store.roles())
        office = AGENT_OFFICE.fullmatch(path)
        if office and self.server.profile_name == "createxp-hub":
            try:
                return self.json(200, self.server.store.agent_office(office[1]))
            except KeyError:
                return self.json(404, {"error": "Agent not found"})
        if path == "/sw.js" and self.server.profile_name == "createxp-hub":
            # Root-scoped service worker: shows a friendly "restarting" page instead of a proxy error.
            return self.respond(200, (ROOT / "js" / "sw.js").read_bytes(), "text/javascript; charset=utf-8")
        match = ROUTE.fullmatch(path)
        if match and match[2] is None:
            try:
                data = self.server.store.workspace(match[1])
            except KeyError:
                return self.json(404, {"error": "Workspace not found"})
            if self.server.profile_name == "createxp-hub":
                data["localPermissions"] = not self.server.remote_hosts
                data["geminiRuns"] = gemini_runs(self.server.store, match[1])
                for item in data["hubWorkItems"]:
                    backup = item.get("backup") or {}
                    if item["transfers"] and item["owner"] == backup.get("agent"):
                        item["resumePacket"] = self.server.store.resume_packet(
                            match[1], item["id"], hub_url(self.server, match[1]))
            return self.json(200, data)
        github_sync = GITHUB_SYNC.fullmatch(path)
        if github_sync:
            workspace, action = github_sync.groups()
            try:
                data = self.server.store.workspace(workspace)
                repository = data.get("repository")
                if action == "branches":
                    branches = list_branches(repository)
                    return self.json(200, {
                        "repository": repository,
                        "defaultBranch": data.get("defaultBranch", "main"),
                        "branches": branches,
                    })
                if action == "preview":
                    branch = parse_qs(urlsplit(self.path).query).get("branch", [""])[0]
                    branch = self.server.store.validate_github_branch(branch)
                    commits = list_commits(repository, branch)
                    preview = self.server.store.save_github_preview(
                        workspace, repository, branch, commits)
                    return self.json(200, preview)
            except GitHubUnavailable as exc:
                return self.json(503, {"error": str(exc)})
            except ValueError as exc:
                return self.json(400, {"error": str(exc)})
            except KeyError:
                return self.json(404, {"error": "Workspace not found"})
            except sqlite3.Error:
                return self.json(503, {"error": "GitHub preview could not be saved. No Tracker updates were applied."})
            return self.json(404, {"error": "Route not found"})
        if path == "/local/workspace.html":
            self.send_response(302)
            self.send_header("Location", "/")
            self.end_headers()
            return
        if path == "/":
            path = "/index.html"
        hub = self.server.profile_name == "createxp-hub"
        brand = hub and BRAND_ASSET.fullmatch(path)
        app_file = hub and path in APP_FILES
        if path != "/index.html" and not ASSET.fullmatch(path) and not brand and not app_file:
            return self.json(404, {"error": "Page not found"})
        file = ROOT / path.lstrip("/")
        if file.resolve() != file or not file.is_file():
            return self.json(404, {"error": "Page not found"})
        body = file.read_bytes()
        if path == "/index.html":
            marker = b'<meta name="mycohub-local" content="1">\n'
            styles = b'<link rel="stylesheet" href="/styles/workspace.css">'
            if self.server.profile_name == "createxp-hub":
                marker += b'<meta name="createxp-hub" content="1">\n'
                styles += (b'\n<link rel="stylesheet" href="/styles/createxp.css">'
                           b'\n<script src="/js/boot-guard.js"></script>'
                           b'\n<link rel="manifest" href="/manifest.webmanifest">')
            body = body.replace(b"</head>", marker + styles + b"</head>", 1)
        kind = (IMAGE_TYPES.get(file.suffix) if brand else APP_FILES[path] if app_file
                else guess_type(file.name)[0] or "application/octet-stream")
        self.respond(200, body, kind)

    def do_POST(self):
        if not self.host_ok():
            return self.json(403, {"error": "Local session required"})
        if not self.remote_authorized():
            return
        token = self.headers.get("X-MycoHub-Session")
        if self.headers.get("Host") == self.server.host:
            with self.server.auth_lock:
                valid_token = bool(token) and self.server.local_tokens.get(token, 0) > time.monotonic()
        else:
            with self.server.auth_lock:
                valid_token = bool(token) and self.server.remote_tokens.get(token, 0) > time.monotonic()
        if not self.origin_ok() or not valid_token:
            return self.json(403, {"error": "Local session required"})
        path = urlsplit(self.path).path
        # A forwarded Host header cannot establish workstation identity.
        if self.server.remote_hosts and path.endswith("/studio/permission"):
            return self.json(403, {"error": "Director authorizations require a local-only Studio instance."})
        key = self.headers.get("Idempotency-Key")
        if key is None or self.server.profile_name != "createxp-hub":
            return self.write(path)
        if not IDEMPOTENCY_KEY.fullmatch(key):
            return self.json(400, {"error": "Invalid Idempotency-Key"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 160000 or self.headers.get_content_type() != "application/json":
                raise ValueError("Expected a bounded JSON request")
        except ValueError as error:
            return self.json(400, {"error": str(error)})
        body = self.rfile.read(size)
        body_hash = hashlib.sha256(body).hexdigest()
        if SITE_BUILD.fullmatch(path) or BACKUP_HANDOFF.fullmatch(path) or path.endswith("/launch-gemini"):
            return self.write_external(path, key, body, body_hash)
        # A retried write (same key) returns the first result instead of recording it twice.
        # Writes with the same key are serialised, so a retry that overlaps the first waits for it.
        class RejectedWrite(Exception):
            def __init__(self, result):
                self.result = result

        with self.server.key_lock(key):
            try:
                with self.server.store.transaction():
                    stored = self.server.store.receipt(key)
                    if stored:
                        route, saved_hash, response = stored
                        if route != path:
                            result = (409, {"error": "This Idempotency-Key was used for another action"})
                        elif saved_hash is None:
                            result = (409, {"error": "This key belongs to a save made before retry verification. Check the saved records before taking another action."})
                        elif saved_hash != body_hash:
                            result = (409, {"error": "This entry changed after its previous save. Check the saved version before saving a new entry or revision."})
                        else:
                            result = (201, dict(response, replayed=True))
                    else:
                        result = self.write(path, send=False, raw_body=body)
                        if result[0] == 201:
                            self.server.store.save_receipt(key, path, body_hash, result[1])
                        else:
                            raise RejectedWrite(result)
            except RejectedWrite as rejected:
                return self.json(*rejected.result)
            except sqlite3.Error:
                return self.json(503, {"error": "Database write failed. The record was not saved."})
            return self.json(*result)

    def write_external(self, path, key, body, body_hash):
        """Reserve the key before an external effect, then run it without a DB write lock."""
        class RejectedWrite(Exception):
            def __init__(self, result):
                self.result = result

        with self.server.key_lock(key):
            try:
                with self.server.store.transaction():
                    stored = self.server.store.receipt(key)
                    if stored:
                        route, saved_hash, response = stored
                        if route != path:
                            return self.json(409, {"error": "This Idempotency-Key was used for another action"})
                        if saved_hash is None or saved_hash != body_hash:
                            return self.json(409, {"error": "This request changed. Check the saved records before taking another action."})
                        if response.get("_external_effect") == "pending":
                            return self.json(409, {"error": "This action may or may not have started. Its outcome is unconfirmed; investigate before taking another action."})
                        if response.get("_external_effect") == "finished":
                            status, saved = response["status"], response["body"]
                            return self.json(status, dict(saved, replayed=True) if status == 201 else saved)
                        return self.json(201, dict(response, replayed=True))
                    status, response = self.write(path, send=False, raw_body=body, defer_external=True)
                    if status != 201:
                        raise RejectedWrite((status, response))
                    effect, kind = self.deferred_effect, self.deferred_effect_kind
                    self.server.store.save_receipt(key, path, body_hash,
                        {"_external_effect": "pending"} if effect else response)
            except RejectedWrite as rejected:
                return self.json(*rejected.result)
            except sqlite3.Error:
                return self.json(503, {"error": "Database write failed. The action was not started."})
            if not effect:
                return self.json(status, response)
            try:
                outcome = effect()
                if kind == "site":
                    response["result"] = outcome
                elif kind == "handoff":
                    response["result"]["launch"] = outcome
                else:
                    response["result"] = outcome
                status = 201
            except Conflict as error:
                status, response = 409, {"error": str(error)}
            except ValueError as error:
                status, response = 400, {"error": str(error)}
            except KeyError as error:
                status, response = 404, {"error": str(error).strip("'") or "Record not found"}
            except sqlite3.Error:
                return self.json(503, {"error": "The action started, but its outcome could not be recorded. Check its status before retrying."})
            except Exception:
                return self.json(503, {"error": "The action started, but its outcome is uncertain. Check its status before retrying."})
            try:
                self.server.store.complete_receipt(key, {"_external_effect": "finished",
                    "status": status, "body": response})
            except sqlite3.Error:
                return self.json(503, {"error": "The action started, but its outcome could not be confirmed. Check its status before retrying."})
            return self.json(status, response)

    def write(self, path, send=True, raw_body=None, defer_external=False):
        """Perform one write. Returns the response, or (status, body) when send is False."""
        reply = (lambda status, body: self.json(status, body)) if send else (lambda status, body: (status, body))
        self.deferred_effect = None
        self.deferred_effect_kind = None
        match = ROUTE.fullmatch(path)
        correspondence = CORRESPONDENCE.fullmatch(path)
        candidates = CANDIDATES.fullmatch(path)
        directive_action = DIRECTIVE_ACTION.fullmatch(path)
        github_sync = GITHUB_SYNC.fullmatch(path)
        project_status = PROJECT_STATUS.fullmatch(path)
        authorizations = AUTHORIZATIONS.fullmatch(path)
        checkpoint_action = CHECKPOINT_ACTION.fullmatch(path)
        backup_handoff = (BACKUP_HANDOFF.fullmatch(path)
                          if self.server.profile_name == "createxp-hub" else None)
        studio_action = re.fullmatch(r"/api/workspaces/([a-z0-9-]+)/studio/(decisions|threshold|runs|hold|permission|complete)",path) if self.server.profile_name == "createxp-hub" else None
        capacity = path == "/api/capacity"
        hub = self.server.profile_name == "createxp-hub"
        availability = AGENT_AVAILABILITY.fullmatch(path) if hub else None
        role_route = ROLE_ROUTE.fullmatch(path) if hub else None
        site_build = SITE_BUILD.fullmatch(path) if hub else None
        if (not correspondence and not candidates and not directive_action and not github_sync
                and not project_status and not authorizations and not checkpoint_action
                and not capacity and not backup_handoff and not availability and not role_route
                and not site_build and not studio_action
                and (not match or not match[2])):
            return reply(404, {"error": "Route not found"})
        if github_sync and github_sync[2] not in ("apply", "cancel"):
            return reply(405, {"error": "This GitHub sync route is read-only"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 160000 or self.headers.get_content_type() != "application/json":
                raise ValueError("Expected a bounded JSON request")
            request = json.loads(raw_body if raw_body is not None else self.rfile.read(size))
            if site_build:
                if defer_external:
                    self.deferred_effect = lambda: build_project_site(self.server.store, site_build[1], request)
                    self.deferred_effect_kind = "site"
                    result = None
                else:
                    result = build_project_site(self.server.store, site_build[1], request)
            elif studio_action:
                result = self.server.store.studio_write(*studio_action.groups(), request)
            elif availability:
                result = self.server.store.set_availability(availability[1], request)
            elif role_route:
                result = self.server.store.update_role(role_route[1], request)
            elif correspondence:
                result = self.server.store.correspond(correspondence[1], request)
            elif candidates:
                result = self.server.store.register_candidate(candidates[1], request)
            elif capacity:
                result = self.server.store.record_capacity_observation(request)
            elif project_status:
                result = self.server.store.record_project_status(project_status[1], request)
            elif authorizations:
                result = self.server.store.authorize_successor(authorizations[1], request)
            elif backup_handoff:
                workspace, task_id, action = backup_handoff.groups()
                if action == "handoff":
                    result = self.server.store.hand_off_to_backup(workspace, task_id, request)
                    # Opening the backup's session is automatic, once, when the transfer is new.
                    if result.get("created"):
                        if defer_external:
                            self.deferred_effect = lambda: launch_backup_session(
                                self.server, workspace, task_id, result["id"], "handoff")
                            self.deferred_effect_kind = "handoff"
                        else:
                            result["launch"] = launch_backup_session(
                                self.server, workspace, task_id, result["id"], "handoff")
                else:
                    item = next((entry for entry in self.server.store.workspace(workspace)["hubWorkItems"]
                                 if entry["id"] == task_id), None)
                    if not item:
                        raise KeyError("Project task not found")
                    if item["status"] == "completed":
                        raise Conflict("Operational work is complete. File a new directive to resume.")
                    if item["status"] == "accepted":
                        raise Conflict("This assignment is accepted; register a new candidate before resuming work")
                    if item.get("runs") and item["runs"][0]["state"] == "running":
                        raise Conflict("An execution is already open for this assignment")
                    if item["owner"] in self.server.store.workspace(workspace)["resources"]["heldAgents"]:
                        raise Conflict("The backup is at the conservation threshold")
                    transfer = item["transfers"][-1] if item["transfers"] else None
                    if not transfer or item["owner"] != (item.get("backup") or {}).get("agent"):
                        raise Conflict("This assignment has not been handed off to its backup")
                    if defer_external:
                        self.deferred_effect = lambda: launch_backup_session(
                            self.server, workspace, task_id, transfer["id"], "relaunch")
                        self.deferred_effect_kind = "relaunch"
                        result = None
                    else:
                        result = launch_backup_session(self.server, workspace, task_id, transfer["id"],
                                                       "relaunch")
            elif checkpoint_action:
                workspace, checkpoint_id = checkpoint_action.groups()
                result = (self.server.store.transfer_checkpoint(workspace, int(checkpoint_id), request)
                          if checkpoint_id else self.server.store.create_checkpoint(workspace, request))
            elif github_sync:
                workspace, action = github_sync.groups()
                if action == "apply":
                    result = self.server.store.apply_github_selection(workspace, request)
                else:
                    result = self.server.store.cancel_github_preview(workspace, request)
            elif directive_action:
                workspace, directive_id, action = directive_action.groups()
                directive_id = int(directive_id)
                if action == "revisions":
                    result = self.server.store.edit_directive(workspace, directive_id, request)
                elif action == "approve":
                    result = self.server.store.approve_directive(workspace, directive_id, request)
                elif action == "acknowledge":
                    if self.server.profile_name != "createxp-hub":
                        return reply(404, {"error": "Route not found"})
                    result = self.server.store.acknowledge_directive(workspace, directive_id, request)
                elif action == "routing":
                    if self.server.profile_name != "createxp-hub":
                        return reply(404, {"error": "Route not found"})
                    result = self.server.store.route_directive(workspace, directive_id, request)
                elif action == "launch-gemini":
                    if self.server.profile_name != "createxp-hub" or not defer_external:
                        return reply(400, {"error": "A Studio idempotency key is required"})
                    revision = request.get("revision")
                    if type(revision) is not int or revision < 1:
                        raise ValueError("Expected a directive revision")
                    self.deferred_effect = lambda: launch_gemini_locked(
                        self.server, workspace, directive_id, revision)
                    self.deferred_effect_kind = "gemini"
                    result = None
                else:
                    result = self.server.store.record_manual_dispatch(workspace, directive_id, request)
            else:
                result = self.server.store.record(match[1], match[2], request)
        except Conflict as exc:
            return reply(409, {"error": str(exc)})
        except (json.JSONDecodeError, UnicodeError):
            return reply(400, {"error": "Invalid JSON"})
        except ValueError as exc:
            return reply(400, {"error": str(exc)})
        except KeyError as exc:
            return reply(404, {"error": str(exc).strip("'") or "Record not found"})
        except sqlite3.Error:
            return reply(503, {"error": "Database write failed. The record was not saved."})
        return reply(201, {"saved": True, "result": result})


def build_project_site(store, project_id, request):
    """'Publish to MycoHub', step one: build a project's view-only friends' site on this PC.

    Runs the site's own builder (its manifest names the checkout; the builder strips private data and
    refuses to finish if anything private remains). Nothing is uploaded: putting the folder online
    is a separate step the director approves."""
    if request.get("confirm") is not True:
        raise ValueError("Confirm building the friends' site")
    project = next((p for p in store.projects() if p["id"] == project_id), None)
    if not project:
        raise KeyError("Project not found")
    site = (project.get("manifest") or {}).get("site")
    if not site or not site.get("checkout"):
        raise Conflict("This project has no site to build")
    checkout = Path(site["checkout"])
    builder = checkout / "tools" / "build_public.py"
    if not builder.is_file():
        raise Conflict(f"{site.get('name', 'The site')} was not found on this computer")
    out = checkout / "public-build"
    try:
        done = subprocess.run([os.environ.get("PYTHON", sys.executable), "-B", str(builder), "--out", str(out)],
                              cwd=str(checkout), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Conflict(f"The site could not be built: {exc}") from exc
    if done.returncode != 0:
        message = (done.stderr or done.stdout or "unknown error").strip().splitlines()[-1][:300]
        raise Conflict(f"The site was not built: {message}")
    return {"site": site.get("name"), "builtAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "folder": str(out), "publicUrl": site.get("publicUrl"), "published": False}


def _git(path, *args):
    try:
        return subprocess.run(["git", "-C", path, *args], capture_output=True, text=True,
                              timeout=3, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def build_identity(root):
    """The checkout's HEAD, branch and a fingerprint of uncommitted changes to tracked files."""
    # Git searches parent directories. An extracted archive inside another checkout
    # must never inherit that unrelated checkout's commit as its own identity.
    top = _git(root, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != Path(root).resolve():
        return {"commit": None, "branch": None, "dirty": False, "changes": None}
    head = _git(root, "rev-parse", "HEAD")
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    status = _git(root, "status", "--porcelain", "--untracked-files=no")
    tracked = _git(root, "ls-files")
    if head is None or status is None or tracked is None:
        return {"commit": None, "branch": None, "dirty": False, "changes": None}
    tracked_paths = set(tracked.splitlines())
    extras = []
    for folder in ("js", "styles", "data", "assets/brand"):
        for file in (Path(root) / folder).rglob("*"):
            if not file.is_file():
                continue
            relative = file.relative_to(root).as_posix()
            path = "/" + relative
            if relative not in tracked_paths and (ASSET.fullmatch(path) or BRAND_ASSET.fullmatch(path)):
                extras.append((relative, hashlib.sha256(file.read_bytes()).hexdigest()))
    extras.sort()
    diff = None
    if status:
        try:
            diff = subprocess.run(["git", "-C", root, "diff", "HEAD", "--no-ext-diff", "--binary"],
                                  capture_output=True, timeout=5, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            diff = status.encode()
    if extras:
        diff = (diff or b"") + json.dumps(extras, separators=(",", ":")).encode()
    return {"commit": head, "branch": branch, "dirty": bool(status or extras),
            "changes": hashlib.sha256(diff).hexdigest() if diff is not None else None}


def build_report(server):
    """What /api/health reports about the served build. The Python code is loaded once at start,
    but pages and scripts are read from the checkout on every request, so a checkout that moved
    after start serves a mix: that is reported as stale."""
    started = server.build_identity
    now = time.monotonic()
    cached = getattr(server, "_build_now", None)
    if not cached or now - cached[0] > 5:
        cached = (now, build_identity(server.root))
        server._build_now = cached
    current = cached[1]
    if started["commit"] is None:
        state, message = "unknown", "Git could not report the served revision."
    elif current["commit"] != started["commit"]:
        state = "stale"
        message = (f"The checkout moved to {(current['commit'] or '?')[:7]} after start. "
                   "Restart the service to serve it as one build.")
    elif current["changes"] != started["changes"]:
        state, message = "stale", "Files changed after start. Restart the service to serve one exact build."
    elif started["dirty"]:
        state, message = "dirty", "Started with uncommitted changes, so no commit matches it exactly."
    else:
        state, message = "clean", "Serving exactly this commit."
    return {
        "commit": started["commit"], "short": (started["commit"] or "unknown")[:7],
        "branch": started["branch"], "dirtyAtStart": started["dirty"],
        "startedAt": server.started_at, "state": state, "message": message,
        "current": {"commit": current["commit"], "branch": current["branch"], "dirty": current["dirty"]},
    }


def workspace_status(link):
    """Read-only facts about a managed project's real workspace: its checkout and linked service."""
    if not isinstance(link, dict):
        return None
    path, service = link.get("path"), link.get("service")
    status = {"path": path, "pathFound": False, "branch": None, "head": None,
              "service": service, "serviceLabel": link.get("serviceLabel"), "serviceStatus": None,
              "activeWorkspaces": []}
    for active in link.get("activeWorkspaces", []):
        found = isinstance(active.get("path"), str) and Path(active["path"]).is_dir()
        status["activeWorkspaces"].append({
            "label": active.get("label"), "path": active.get("path"), "pathFound": found,
            "branch": _git(active["path"], "rev-parse", "--abbrev-ref", "HEAD") if found else None,
            "head": _git(active["path"], "rev-parse", "HEAD") if found else None})
    if isinstance(path, str) and Path(path).is_dir():
        status["pathFound"] = True
        status["branch"] = _git(path, "rev-parse", "--abbrev-ref", "HEAD")
        status["head"] = _git(path, "rev-parse", "HEAD")
    if isinstance(service, str) and LOCAL_SERVICE.fullmatch(service):
        try:
            with urlopen(service + "api/health", timeout=1.5) as response:
                health = json.loads(response.read(20000))
            status["serviceStatus"] = {"online": True, "service": health.get("service"),
                                       "build": health.get("build"), "root": health.get("root")}
        except (URLError, OSError, ValueError):
            status["serviceStatus"] = {"online": False}
    return status


def hub_url(server, workspace):
    return f"http://{server.host}/?project={workspace}#hub-tasks"


def start_claude_console(command, working_directory, environment):
    """Open a new, visible console window running the given Claude Code command."""
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    startup = None
    if hasattr(subprocess, "STARTUPINFO"):
        # The Hub itself runs hidden; ask Windows to show the new console window normally.
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 1  # SW_SHOWNORMAL
    process = subprocess.Popen(command, cwd=working_directory, env=environment,
                               creationflags=flags, startupinfo=startup)
    return process.pid


def launch_gemini_locked(server, workspace, directive_id, revision):
    with server.key_lock(f"gemini-directive-{workspace}-{directive_id}"):
        return launch_gemini(server.store, workspace, directive_id, revision)


def launch_backup_session(server, workspace, task_id, transfer_id, trigger):
    """Write the resume packet to the Hub's data folder and open a separate Claude Code session.

    The session runs in its own console window, in the project's workspace, with Claude Code's
    normal permission prompts. It never reuses another agent's terminal session.
    """
    store = server.store
    data = store.workspace(workspace)
    item = next(entry for entry in data["hubWorkItems"] if entry["id"] == task_id)
    backup = item.get("backup") or {}
    packet = store.resume_packet(workspace, task_id, hub_url(server, workspace))
    folder = Path(store.path).resolve().parent / "handoffs"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    packet_path = folder / f"{workspace}-{task_id}-transfer{transfer_id}-{stamp}.md"
    packet_path.write_text(packet, encoding="utf-8")
    working_directory = (data.get("workspaceLink") or {}).get("path")
    if not (isinstance(working_directory, str) and Path(working_directory).is_dir()):
        working_directory = str(folder)
    session_id = str(uuid.uuid4())
    session_name = f"Claudius · {item['title']}"[:120]
    prompt = (f"You are {backup.get('label') or 'the backup agent'}, taking over a Create XP Hub "
              f"assignment from its checkpoint. Read the resume packet at {packet_path} and follow it. "
              "Begin by summarising the checkpoint and your plan, then continue the work.")
    record = {"transfer_id": transfer_id, "agent": backup.get("agent", "claude"),
              "session_id": session_id, "session_name": session_name,
              "packet_path": str(packet_path), "working_directory": working_directory,
              "trigger": trigger}
    launcher = getattr(server, "session_launcher", None)
    claude = shutil.which("claude")
    if launcher is None:
        record.update(status="failed", detail="Automatic session launch is turned off for this service")
    elif not claude:
        record.update(status="failed", detail="Claude Code (claude) was not found on PATH")
    else:
        powershell = shutil.which("powershell") or "powershell.exe"
        environment = dict(os.environ, CXP_CLAUDE=claude, CXP_SESSION_NAME=session_name,
                           CXP_SESSION_ID=session_id, CXP_PROMPT=prompt)
        command = [powershell, "-NoExit", "-NoProfile", "-Command",
                   f"$Host.UI.RawUI.WindowTitle = $env:CXP_SESSION_NAME; "
                   f"& $env:CXP_CLAUDE --name $env:CXP_SESSION_NAME --session-id $env:CXP_SESSION_ID "
                   f"--permission-mode default $env:CXP_PROMPT"]
        # A keyed handoff commits before its external effect. Recheck both launch paths
        # without keeping a database transaction open across process creation.
        if record["agent"] in store.workspace(workspace)["resources"]["heldAgents"]:
            record.update(status="failed", detail="Conservation hold before launch. Review capacity.")
        else:
            try:
                pid = launcher(command, working_directory, environment)
                record.update(status="launched",
                              detail=f"Opened a new Claude Code window (process {pid}) in {working_directory}")
            except OSError as exc:
                record.update(status="failed", detail=f"Could not open the Claude session: {exc}")
    return store.record_session_launch(workspace, task_id, record)


TAILNET_HOST = re.compile(r"[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})*\.ts\.net:\d{1,5}")


def remote_host(value):
    """An exact private Tailscale address (MagicDNS name and port) that may reach this service
    through Tailscale Serve. Anything else, including bare IPs and public names, is refused."""
    value = value.strip().lower()
    if not TAILNET_HOST.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "use the exact Tailscale Serve address, e.g. desktop-name.tailnet.ts.net:8444")
    return value


class HubHTTPServer(ThreadingHTTPServer):
    # The default listen backlog (5) drops connections when a reverse proxy such as Tailscale
    # Serve fans a page's ~20 module requests out at once; those surface as 502s.
    request_queue_size = 64

    def server_close(self):
        try:
            super().server_close()
        finally:
            if getattr(self, "database_lease", None):
                self.database_lease.close()
                self.database_lease = None


def make_server(port, store, profile_name="mycohub", remote_hosts=(), remote_secret=None, database_lease=None):
    if remote_hosts and (not remote_secret or len(remote_secret) < 32):
        raise ValueError("Remote access requires CXP_REMOTE_SECRET of at least 32 characters")
    lease = database_lease or DatabaseLease(store.path).acquire()
    try:
        server = HubHTTPServer(("127.0.0.1", port), Handler)
    except Exception:
        lease.close()
        raise
    server.database_lease = lease
    server.host = f"127.0.0.1:{server.server_port}"
    # Off unless the operator names a host: the default service answers only its local address.
    server.remote_hosts = frozenset(remote_hosts)
    server.remote_secret = remote_secret
    server.auth_lock = threading.Lock()
    server.auth_failures = 0
    server.auth_blocked_until = 0
    server.remote_tokens = {}
    server.friends_preview = None  # a folder to preview the friends' page from (--friends-preview)
    server.token = secrets.token_urlsafe(32)
    server.local_tokens = {server.token: time.monotonic() + 1800}
    server.store = store
    server.profile_name = profile_name
    server.profile = PROFILES[profile_name]
    server.root = str(ROOT.resolve())
    server.build_identity = build_identity(server.root)
    server.build = server.build_identity["commit"] or "unknown"
    server.started_at = datetime.now(timezone.utc).isoformat()
    locks, guard = {}, threading.Lock()

    def key_lock(key):
        with guard:
            if len(locks) > 2000:
                locks.clear()
            return locks.setdefault(key, threading.Lock())
    server.key_lock = key_lock
    return server


def load_configs(profile_name):
    """Read a profile's project files. Create XP Hub files are connector manifests (v1)."""
    folder = ROOT / PROFILES[profile_name]["configs"]
    loaded = []
    for path in sorted(folder.glob("*.json")):
        where = f"{PROFILES[profile_name]['configs']}/{path.name}"
        try:
            loaded.append((where, json.loads(path.read_text(encoding="utf-8"))))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ManifestError(f"{where}: not valid JSON ({exc})") from exc
    if profile_name == "createxp-hub":
        return validate_manifests(loaded)
    return [config for _, config in loaded]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(PROFILES), default="mycohub")
    parser.add_argument("--port", type=int)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--allow-remote-host", action="append", type=remote_host, default=[],
                        metavar="NAME.ts.net:PORT",
                        help="also accept requests addressed to this exact Tailscale Serve address "
                             "(HTTPS only; session token and origin checks still apply)")
    parser.add_argument("--no-session-launch", action="store_true",
                        help="never open Claude Code windows on this computer (for review copies)")
    parser.add_argument("--friends-preview", type=Path, metavar="FOLDER",
                        help="also show the friends' progress page built in FOLDER at /friends-preview/ "
                             "(for the demo copy; see local/friends_page.py)")
    args = parser.parse_args()
    remote_secret = os.environ.get("CXP_REMOTE_SECRET")
    if args.allow_remote_host and (not remote_secret or len(remote_secret) < 32):
        parser.error("remote access requires CXP_REMOTE_SECRET of at least 32 characters")
    profile = PROFILES[args.profile]
    private = (Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
               / "CreatEXP" / profile["directory"])
    private.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        configs = load_configs(args.profile)
    except ManifestError as exc:
        raise SystemExit(f"{profile['service']} did not start: {exc}")
    database_path = private / profile["database"]
    with DatabaseLease(database_path) as lease:
        store = Store(database_path, configs,
                      assignments_on_dispatch=profile["assignments_on_dispatch"])
        if args.backup:
            with args.backup.open("xb"):
                pass
            store.backup(args.backup)
            return
        with make_server(args.port or profile["port"], store, args.profile,
                         args.allow_remote_host, remote_secret, database_lease=lease) as server:
            if args.friends_preview:
                server.friends_preview = args.friends_preview.resolve()
            if args.profile == "createxp-hub" and not args.no_session_launch:
                server.session_launcher = start_claude_console
            print(f"{profile['service']}: http://{server.host}/", flush=True)
            for host in sorted(server.remote_hosts):
                print(f"  also answering https://{host}/ (Tailscale Serve, tailnet only)", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
