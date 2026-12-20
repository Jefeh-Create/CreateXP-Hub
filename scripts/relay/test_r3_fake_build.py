"""Integration checks for R3's fake-only worktree executor."""

import json
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest

from importlib.machinery import SourceFileLoader


MODULE = SourceFileLoader("r3_fake", str(Path(__file__).with_name("Run-RelayR3FakeBuild.py"))).load_module()


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


class FakeBuild(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "main"
        self.repo.mkdir()
        git(self.repo, "init")
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "base")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.relay = self.root / "relay"
        self.worktrees = self.root / "worktrees"
        (self.relay / "inbox" / "codex").mkdir(parents=True)

    def stage(self, job_id, hop=0):
        job = {"job_id": job_id, "for": "codex", "sender": "director", "task_id": "121",
               "project": "mycohub", "task_type": "build", "brief": "fake build",
               "files_to_read": [], "return": ["handoff"],
               "gate": {"required": True, "reason": "Director review"}, "hop": hop,
               "hop_limit": 4, "usage": {"agent": "codex", "model": "fake",
               "cap_tokens": 100, "cap_runs": 1, "cap_minutes": 1,
               "tokens_used": 0, "run_count": 0, "wall_clock_seconds": 0},
               "created_utc": "2026-12-20T00:00:00Z"}
        path = self.relay / "inbox" / "codex" / (job_id + ".json")
        path.write_text(json.dumps(job), encoding="utf-8")
        return path

    def run_job(self, path, cap=3):
        return MODULE.run(path, self.repo, self.relay, self.worktrees, cap)

    def test_packet_isolation_replay_and_cap(self):
        first = self.stage("fakejob01")
        original = first.read_bytes()
        packet = self.run_job(first, cap=1)
        self.assertEqual(packet["base_sha"], self.base)
        self.assertNotEqual(packet["head_sha"], self.base)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertTrue((self.worktrees / "fakejob01" / "r3-fake-result.txt").exists())
        self.assertTrue((self.relay / "needs-jeffry" / "fakejob01.review.json").exists())
        self.assertTrue((self.relay / "needs-jeffry" / "fakejob01.json").exists())
        first.write_bytes(original)  # Crash/repeated delivery of the same job.
        (self.relay / "r3-usage.jsonl").unlink()  # Interrupted usage export.
        replay = self.run_job(first, cap=1)
        self.assertEqual(replay["head_sha"], packet["head_sha"])
        self.assertEqual(len((self.relay / "r3-usage.jsonl").read_text().splitlines()), 1)
        with closing(sqlite3.connect(self.relay / "r3-jobs.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        second = self.stage("fakejob02")
        with self.assertRaisesRegex(ValueError, "daily run cap"):
            self.run_job(second, cap=1)
        self.assertFalse((self.worktrees / "fakejob02").exists())
        self.assertTrue((self.relay / "needs-jeffry" / "fakejob02.reason.txt").exists())

    def test_hop_and_worktree_boundary(self):
        path = self.stage("fakejob03", hop=4)
        with self.assertRaisesRegex(ValueError, "Hop limit"):
            self.run_job(path)
        self.assertTrue((self.relay / "needs-jeffry" / "fakejob03.json").exists())
        with self.assertRaisesRegex(ValueError, "outside"):
            MODULE.run(path, self.repo, self.relay, self.repo / ".worktrees", 3)

    def test_invalid_usage_is_rejected_before_reservation(self):
        cases = [(field, value) for field in ("cap_runs", "cap_tokens", "cap_minutes")
                 for value in (float("nan"), float("inf"), -float("inf"), True, 0, -1)]
        cases += [(field, 0.5) for field in ("cap_runs", "cap_tokens")]
        cases += [(field, value) for field in ("run_count", "tokens_used", "wall_clock_seconds")
                  for value in (None, True, -1, 0.5, "0", float("nan"))]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                path = self.stage("badusage1")
                job = json.loads(path.read_text())
                job["usage"][field] = value
                path.write_text(json.dumps(job), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid " + field):
                    self.run_job(path)
                self.assertFalse((self.relay / "r3-jobs.sqlite3").exists())
                self.assertFalse(self.worktrees.exists())

    def test_foreign_clone_is_rejected_without_modification(self):
        path = self.stage("foreign01")
        self.worktrees.mkdir()
        foreign = self.worktrees / "foreign01"
        git(self.repo, "clone", "--quiet", str(self.repo), str(foreign))
        git(foreign, "checkout", "-b", "relay/r3-foreign01")
        with self.assertRaisesRegex(RuntimeError, "does not belong"):
            self.run_job(path)
        self.assertEqual(git(foreign, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(foreign, "status", "--porcelain"), "")
        self.assertFalse((foreign / "r3-fake-result.txt").exists())
        self.assertFalse((self.relay / "needs-jeffry" / "foreign01.review.json").exists())

    def test_duplicate_json_property_is_rejected(self):
        path = self.stage("fakejob04")
        path.write_text(path.read_text()[:-1] + ',"job_id":"fakejob05"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            self.run_job(path)

    def test_crash_after_fake_write_replays_one_commit(self):
        path = self.stage("fakejob06")
        self.worktrees.mkdir()
        self.relay.mkdir(exist_ok=True)
        digest = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
        branch = "relay/r3-fakejob06"
        worktree = self.worktrees / "fakejob06"
        with closing(MODULE.connect(self.relay / "r3-jobs.sqlite3")) as db:
            MODULE.record_or_replay(db, json.loads(path.read_text()), digest,
                                    self.base, branch, worktree, 3)
        MODULE.ensure_worktree(self.repo, worktree, branch, self.base)
        (worktree / "r3-fake-result.txt").write_text("Fake R3 build for fakejob06\n", encoding="utf-8")
        packet = self.run_job(path)
        self.assertNotEqual(packet["head_sha"], self.base)
        self.assertEqual(len((self.relay / "r3-usage.jsonl").read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
