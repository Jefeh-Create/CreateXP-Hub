"""R3 Phase 1: durable, fake-only build worktrees and Director review packets.

This program has no provider launcher or push/merge operation. A later pilot
must use a separate executor with provider-specific permission checks.
"""

import argparse
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone


ID = re.compile(r"[A-Za-z0-9_-]{8,64}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key] = value
    return result


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def atomic_json(path, data):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def load_job(path):
    raw = path.read_bytes()
    job = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
    if not isinstance(job, dict) or not isinstance(job.get("job_id"), str):
        raise ValueError("Invalid relay job")
    if not ID.fullmatch(job["job_id"]) or path.name != job["job_id"] + ".json":
        raise ValueError("Job ID and filename differ")
    if job.get("task_type") != "build" or job.get("for") not in ("claudius", "codex", "gemini", "copilot"):
        raise ValueError("R3 Phase 1 accepts only build jobs for named agents")
    if not isinstance(job.get("project"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", job["project"]):
        raise ValueError("Invalid project")
    if not isinstance(job.get("task_id"), str) or not isinstance(job.get("brief"), str):
        raise ValueError("Missing task or brief")
    if not isinstance(job.get("hop"), int) or not isinstance(job.get("hop_limit"), int):
        raise ValueError("Invalid hop")
    if not isinstance(job.get("usage"), dict):
        raise ValueError("Missing usage caps")
    usage = job["usage"]
    for field in ("cap_runs", "cap_tokens", "cap_minutes"):
        value = usage.get(field)
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or (isinstance(value, float) and not math.isfinite(value)) or value <= 0
                or (field != "cap_minutes" and not isinstance(value, int))):
            raise ValueError(f"Invalid {field}")
    for field in ("run_count", "tokens_used", "wall_clock_seconds"):
        value = usage.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Invalid {field}")
    return raw, job


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        job_id TEXT PRIMARY KEY, digest TEXT NOT NULL, agent TEXT NOT NULL,
        day TEXT NOT NULL, status TEXT NOT NULL, base_sha TEXT NOT NULL,
        branch TEXT NOT NULL, worktree TEXT NOT NULL, head_sha TEXT,
        outcome TEXT, recorded_utc TEXT NOT NULL)""")
    return db


def record_or_replay(db, job, digest, base, branch, worktree, daily_cap):
    day = datetime.now(timezone.utc).date().isoformat()
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job["job_id"],)).fetchone()
        if row:
            if row["digest"] != digest or row["worktree"] != str(worktree):
                raise ValueError("Job ID was already reserved for different inputs")
        else:
            used = db.execute("SELECT COUNT(*) FROM jobs WHERE agent=? AND day=?", (job["for"], day)).fetchone()[0]
            if used >= daily_cap:
                raise ValueError("Agent daily run cap is used up")
            db.execute("""INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (
                job["job_id"], digest, job["for"], day, "reserved", base,
                branch, str(worktree), None, None, datetime.now(timezone.utc).isoformat()))
        db.commit()
        return row
    except Exception:
        db.rollback()
        raise


def ensure_worktree(repo, worktree, branch, base):
    if worktree.exists():
        source_common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
        target_common = Path(git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
        if source_common != target_common:
            raise RuntimeError("Existing checkout does not belong to the supplied repository")
        if Path(git(worktree, "rev-parse", "--show-toplevel")).resolve() != worktree.resolve():
            raise RuntimeError("Existing path is not the reserved worktree")
        if git(worktree, "symbolic-ref", "--short", "HEAD") != branch:
            raise RuntimeError("Existing worktree is on the wrong branch")
        if git(worktree, "merge-base", base, "HEAD") != base:
            raise RuntimeError("Worktree does not descend from the reserved base")
        return
    if git(repo, "branch", "--list", branch):
        # A prior crash can leave the branch after worktree creation began.
        if git(repo, "rev-parse", branch) != base:
            raise RuntimeError("Reserved branch points to unexpected commit")
        git(repo, "worktree", "add", str(worktree), branch)
    else:
        git(repo, "worktree", "add", "-b", branch, str(worktree), base)


def fake_build(worktree, job_id):
    marker = worktree / "r3-fake-result.txt"
    expected = f"Fake R3 build for {job_id}\n"
    if marker.exists():
        if marker.read_text(encoding="utf-8") != expected:
            raise RuntimeError("Fake result marker has unexpected content")
        if not git(worktree, "status", "--porcelain"):
            return
        # A crash after writing or staging the fake file can be replayed.
        if git(worktree, "status", "--porcelain") not in ("?? r3-fake-result.txt", "A  r3-fake-result.txt"):
            raise RuntimeError("Reserved worktree contains unexpected changes")
        git(worktree, "add", "r3-fake-result.txt")
        git(worktree, "-c", "user.name=Create XP Test", "-c", "user.email=test@createxp.invalid",
            "commit", "-m", f"Fake R3 build {job_id}")
        return
    if git(worktree, "status", "--porcelain"):
        raise RuntimeError("Reserved worktree contains unexpected changes")
    marker.write_text(expected, encoding="utf-8")
    git(worktree, "add", "r3-fake-result.txt")
    git(worktree, "-c", "user.name=Create XP Test", "-c", "user.email=test@createxp.invalid",
        "commit", "-m", f"Fake R3 build {job_id}")


def refuse(job_path, relay_root, reason):
    review = relay_root / "needs-jeffry"
    review.mkdir(parents=True, exist_ok=True)
    reason_path = review / (job_path.stem + ".reason.txt")
    reason_path.write_text(reason + "\n", encoding="utf-8")
    destination = review / job_path.name
    if destination.exists():
        raise RuntimeError("Review destination already exists")
    os.replace(job_path, destination)


def reconcile_usage(db, root):
    # One row per job is the source of truth. Atomic export repairs a crash
    # between finishing a job and writing the JSONL view without duplicates.
    rows = db.execute("SELECT * FROM jobs WHERE status='complete' ORDER BY recorded_utc,job_id").fetchall()
    path = root / "r3-usage.jsonl"
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps({"job_id": row["job_id"], "agent": row["agent"],
                "base_sha": row["base_sha"], "head_sha": row["head_sha"],
                "outcome": row["outcome"], "tokens_used": None, "cost_usd": None,
                "recorded_utc": row["recorded_utc"]}) + "\n")
    os.replace(temporary, path)


def run(job_path, repo, relay_root, worktree_root, daily_cap):
    repo, relay_root, worktree_root = (p.resolve() for p in (repo, relay_root, worktree_root))
    if repo == worktree_root or repo in worktree_root.parents or worktree_root in repo.parents:
        raise ValueError("Worktree root must be outside the main repository")
    if daily_cap < 1:
        raise ValueError("Daily cap must be positive")
    raw, job = load_job(job_path)
    if job["hop"] < 0 or job["hop"] >= job["hop_limit"]:
        refuse(job_path, relay_root, "Hop limit reached")
        raise ValueError("Hop limit reached")
    if job["usage"].get("run_count", 0) >= job["usage"]["cap_runs"]:
        refuse(job_path, relay_root, "Job run cap reached")
        raise ValueError("Job run cap reached")
    if job["usage"].get("tokens_used", 0) >= job["usage"]["cap_tokens"]:
        refuse(job_path, relay_root, "Job token cap reached")
        raise ValueError("Job token cap reached")
    base = git(repo, "rev-parse", "HEAD")
    if not SHA.fullmatch(base) or git(repo, "status", "--porcelain"):
        raise RuntimeError("Main checkout must start clean at an exact commit")
    if not job_path.resolve().is_relative_to((relay_root / "inbox" / job["for"]).resolve()):
        raise ValueError("Job must be in its agent inbox")
    review = relay_root / "needs-jeffry"
    review.mkdir(parents=True, exist_ok=True)
    worktree_root.mkdir(parents=True, exist_ok=True)
    branch = "relay/r3-" + job["job_id"]
    worktree = worktree_root / job["job_id"]
    with closing(connect(relay_root / "r3-jobs.sqlite3")) as db:
        try:
            previous = record_or_replay(db, job, hashlib.sha256(raw).hexdigest(), base,
                                        branch, worktree, daily_cap)
        except ValueError as exc:
            if str(exc) == "Agent daily run cap is used up":
                refuse(job_path, relay_root, str(exc))
            raise
        reserved_base = previous["base_sha"] if previous else base
        if not previous or previous["status"] != "complete":
            ensure_worktree(repo, worktree, branch, reserved_base)
            fake_build(worktree, job["job_id"])
            head = git(worktree, "rev-parse", "HEAD")
            if head == reserved_base:
                raise RuntimeError("Fake build produced no new commit")
            changed = git(worktree, "diff", "--stat", reserved_base, head)
            if git(repo, "status", "--porcelain"):
                raise RuntimeError("Main checkout changed during fake build")
            packet = {"job_id": job["job_id"], "task_id": job["task_id"],
                "project": job["project"], "agent": job["for"], "source_directive": job["task_id"],
                "base_sha": reserved_base, "head_sha": head, "branch": branch,
                "worktree": str(worktree), "diff_stat": changed,
                "tests": "fake worktree build only; repository tests not run",
                "usage": {"tokens_used": None, "cost_usd": None},
                "gate": "needs-jeffry; no push or merge authorization"}
            atomic_json(review / (job["job_id"] + ".review.json"), packet)
            db.execute("UPDATE jobs SET status='complete',head_sha=?,outcome='fake_finished' WHERE job_id=?",
                       (head, job["job_id"]))
            db.commit()
        reconcile_usage(db, relay_root)
    destination = review / job_path.name
    if job_path.exists() and not destination.exists():
        os.replace(job_path, destination)
    return json.loads((review / (job["job_id"] + ".review.json")).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--relay-root", required=True, type=Path)
    parser.add_argument("--worktree-root", type=Path)
    parser.add_argument("--daily-cap", type=int, default=3)
    args = parser.parse_args()
    root = args.worktree_root or (args.repo.resolve().parent / (args.repo.name + "-relay-worktrees"))
    try:
        packet = run(args.job, args.repo, args.relay_root, root, args.daily_cap)
        print(json.dumps({"job_id": packet["job_id"], "head_sha": packet["head_sha"], "gate": packet["gate"]}))
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        print(f"R3 fake build refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
