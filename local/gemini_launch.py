"""Launch an approved Gemini directive with the local Antigravity CLI."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import uuid

from store import Conflict


def runs(store, workspace):
    directory = Path(store.path).resolve().parent / "gemini-runs"
    records = {}
    for path in directory.glob(f"{workspace}-*-r*-*.json"):
        try:
            receipt = json.loads(path.read_text(encoding="utf-8"))
            directive_id = receipt["directiveId"]
            if receipt["workspace"] == workspace and type(directive_id) is int:
                records.setdefault(str(directive_id), []).append(receipt)
        except (OSError, ValueError, KeyError):
            continue
    return records


def launch(store, workspace, directive_id, revision):
    data = store.workspace(workspace)
    workflow = next((item for item in data["directiveWorkflows"] if item["id"] == directive_id), None)
    if not workflow or workflow["currentRevision"] != revision:
        raise Conflict("Reload the current directive revision")
    if workflow["status"] != "approved-awaiting-dispatch" or workflow.get("restricted"):
        raise Conflict("The directive must be approved and eligible for dispatch")
    if workflow.get("recipient", workflow["agent"]) != "gemini":
        raise Conflict("Only Gemini directives can use this launch action")
    if "gemini" in data.get("resources", {}).get("heldAgents", []):
        raise Conflict("Gemini is held at the Studio capacity threshold")
    if (workflow.get("routing") or {}).get("kind") == "none" and not data.get(
            "availability", {}).get("gemini", {}).get("available", True):
        raise Conflict("Gemini is unavailable for this directive")

    executable = shutil.which("agy")
    if not executable and os.name == "nt":
        installed = Path.home() / "AppData/Local/agy/bin/agy.exe"
        executable = str(installed) if installed.is_file() else None
    if not executable:
        raise Conflict("Antigravity CLI is unavailable on the Studio host")
    try:
        auth = subprocess.run(
            [executable, "login", "--status"], capture_output=True, text=True,
            encoding="utf-8", timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Conflict(f"Could not check Antigravity sign-in: {error}") from error
    if auth.returncode != 0:
        raise Conflict("Antigravity sign-in required. Run 'agy login' on the Studio host.")
    project = Path(data["workspaceLink"]["path"]).resolve()
    if not project.is_dir():
        raise Conflict("The registered project workspace is unavailable")
    packet = workflow["revisions"][-1]
    prompt = (f"Create XP Studio directive #{directive_id}, revision {revision}. "
              "Follow the approved instructions below. Do not write to Studio.\n\n"
              f"{packet['body']}")
    message = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    try:
        result = subprocess.run(
            [executable, "--mode", "plan", "--input-format", "stream-json",
             "--output-format", "stream-json"],
            cwd=project, input=message, capture_output=True, text=True,
            encoding="utf-8", timeout=900,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        result = subprocess.CompletedProcess(error.cmd, 124, "", "Gemini run exceeded 15 minutes")
    except OSError as error:
        result = subprocess.CompletedProcess([executable], 1, "", f"Could not start Gemini: {error}")
    try:
        events = [json.loads(line.lstrip("\ufeff")) for line in result.stdout.splitlines() if line.strip()]
        answer = next(event["result"] for event in reversed(events) if event.get("event") == "result")
    except (json.JSONDecodeError, KeyError, StopIteration) as error:
        answer = {"status": "ERROR", "response": "", "error": f"Missing result event: {error}"}
    if not isinstance(answer, dict):
        answer = {"status": "ERROR", "response": "", "error": "Invalid CLI result"}
    run_id = uuid.uuid4().hex
    diagnostic = result.stderr[-4000:]
    if "Authentication required" in diagnostic or "authentication failed or timed out" in diagnostic:
        diagnostic = "Antigravity sign-in required. Run 'agy login' on the Studio host."
    receipt = {
        "runId": run_id, "workspace": workspace, "directiveId": directive_id,
        "revision": revision, "recorded": datetime.now(timezone.utc).isoformat(),
        "exitCode": result.returncode,
        "conversationId": answer.get("conversation_id"),
        "usage": answer.get("usage"), "deniedActions": answer.get("denied_actions") or [],
        "response": answer.get("response") or "", "stderr": diagnostic,
    }
    receipt["status"] = ("completed" if result.returncode == 0 and
                         answer.get("status") == "SUCCESS" and
                         isinstance(receipt["response"], str) and receipt["response"].strip() and
                         not receipt["deniedActions"] else "failed")
    receipt_dir = Path(store.path).resolve().parent / "gemini-runs"
    receipt_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = receipt_dir / f"{workspace}-{directive_id}-r{revision}-{run_id}.json"
    temporary = receipt_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, receipt_path)
    if receipt["status"] != "completed":
        raise Conflict(f"Gemini did not complete the directive. Inspect receipt {run_id}.")
    dispatch = store.record_manual_dispatch(workspace, directive_id, {
        "revision": revision, "method": f"Studio Antigravity CLI run {run_id}",
        "branch": "", "startRevision": "",
    })
    return {"dispatch": dispatch, "runId": run_id, "conversationId": receipt["conversationId"],
            "usage": receipt["usage"], "receipt": str(receipt_path)}
