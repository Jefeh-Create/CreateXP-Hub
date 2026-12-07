"""Read-only GitHub metadata access through the user's authenticated gh CLI."""
import json
import re
import subprocess
from urllib.parse import urlsplit


class GitHubUnavailable(RuntimeError):
    pass


def repository_path(repository):
    parsed = urlsplit(repository or "")
    path = parsed.path.strip("/")
    if parsed.scheme != "https" or parsed.netloc.casefold() != "github.com":
        raise ValueError("The configured repository must be an HTTPS GitHub URL")
    if path.endswith(".git"):
        path = path[:-4]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", path):
        raise ValueError("The configured repository is not a valid GitHub repository")
    return path


def _api_json(repository, endpoint, fields=()):
    args = ["gh", "api", "-X", "GET", endpoint]
    for key, value in fields:
        args.extend(["-f", f"{key}={value}"])
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=20, check=False)
    except FileNotFoundError as exc:
        raise GitHubUnavailable("GitHub CLI (gh) is unavailable. Install it and retry.") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitHubUnavailable("GitHub read timed out. No changes were applied; retry the sync.") from exc
    if result.returncode:
        message = result.stderr.casefold()
        if "not logged" in message or "authentication" in message:
            detail = "GitHub CLI is not authenticated. Sign in with read-only repository access, then retry."
        elif "404" in message or "not found" in message:
            detail = "The repository or branch is unavailable to the current GitHub account."
        elif "rate limit" in message:
            detail = "GitHub rate limit reached. Wait briefly, then retry."
        else:
            detail = "GitHub could not be reached. Check the connection and retry."
        raise GitHubUnavailable(detail)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise GitHubUnavailable("GitHub returned an unreadable response. Retry the sync.") from exc


def list_branches(repository):
    path = repository_path(repository)
    payload = _api_json(repository, f"repos/{path}/branches", (("per_page", "100"),))
    if not isinstance(payload, list):
        raise GitHubUnavailable("GitHub returned an invalid branch list.")
    return sorted({item["name"] for item in payload
        if isinstance(item, dict) and isinstance(item.get("name"), str)})


def list_commits(repository, branch, limit=20):
    path = repository_path(repository)
    payload = _api_json(repository, f"repos/{path}/commits",
        (("sha", branch), ("per_page", str(limit))))
    if not isinstance(payload, list):
        raise GitHubUnavailable("GitHub returned an invalid commit list.")
    commits = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        commit = item.get("commit") or {}
        message = commit.get("message") or ""
        author = commit.get("author") or {}
        parents = item.get("parents") or []
        sha = item.get("sha")
        committed_at = author.get("date")
        login = (item.get("author") or {}).get("login")
        name = login or author.get("name")
        url = item.get("html_url")
        title = message.splitlines()[0].strip() if message else ""
        if not all(isinstance(value, str) and value for value in (sha, committed_at, name, url, title)):
            continue
        commits.append({
            "sha": sha,
            "title": title[:200],
            "parentSha": parents[0].get("sha") if parents else None,
            "author": name[:200],
            "committedAt": committed_at,
            "url": url,
        })
    return commits
