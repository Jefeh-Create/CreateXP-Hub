"""Compare a source ZIP with an exact commit in a trusted local Git repository.

Usage: python local/verify_archive.py --repo PATH --commit FULL_SHA --archive FILE.zip
This compares paths, file contents and Unix modes, not ZIP timestamps or compression.
It does not authenticate the Git repository or attest to the running service.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile


def archive_entries(path):
    entries = {}
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            name = item.filename
            if name in entries or name.startswith("/") or "\\" in name or any(
                    part in (".", "..", "") for part in name.rstrip("/").split("/")):
                raise ValueError("Archive contains duplicate or unsafe paths")
            mode = (item.external_attr >> 16) & 0o177777
            entries[name] = (mode, hashlib.sha256(archive.read(item)).hexdigest())
    return entries


def verify(repo, commit, archive):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("A full lowercase 40-character commit ID is required")
    actual = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", commit + "^{commit}"],
                            check=True, capture_output=True, text=True).stdout.strip()
    if actual != commit:
        raise ValueError("Commit ID did not resolve exactly")
    with tempfile.TemporaryDirectory() as folder:
        reference = Path(folder) / "reference.zip"
        subprocess.run(["git", "-C", str(repo), "archive", "--format=zip",
                        "--output", str(reference), commit], check=True, capture_output=True)
        expected, observed = archive_entries(reference), archive_entries(archive)
    missing = sorted(expected.keys() - observed.keys())
    extra = sorted(observed.keys() - expected.keys())
    changed = sorted(name for name in expected.keys() & observed.keys() if expected[name] != observed[name])
    return {"commit": commit, "archiveSha256": hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
            "match": not (missing or extra or changed), "missing": missing, "extra": extra, "changed": changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--archive", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.repo, args.commit, args.archive)
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(2, f"Verification failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
