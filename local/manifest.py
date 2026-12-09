"""Create XP Hub connector manifest, version 1.

Each managed project is described by one JSON file in local/hub-projects/. The Hub validates
every file when it starts and refuses to start with a clear message naming the file and the
field, instead of failing later on a missing value. The fields are documented in
docs/createxp-hub/connector-manifest-v1.md.
"""
import os
import re

MANIFEST_VERSION = 1
# Agents the Hub's records can name (store.AGENTS). Hydrogen has no Hub records yet.
KNOWN_AGENTS = ("claude", "codex", "gemini", "copilot", "gpt")
PROJECT_ID = re.compile(r"[a-z0-9-]{1,80}")
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
LOCAL_SERVICE = re.compile(r"http://127\.0\.0\.1:\d{2,5}/")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,254}")


class ManifestError(ValueError):
    """A managed-project manifest is missing a field or has an invalid value."""


def _text(manifest, key, where, limit, required=True):
    value = manifest.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ManifestError(f"{where}: '{key}' must be text of 1 to {limit} characters")
    return value


def _url(value, key, where, local_only=False):
    if local_only:
        if not isinstance(value, str) or not LOCAL_SERVICE.fullmatch(value):
            raise ManifestError(f"{where}: '{key}' must look like http://127.0.0.1:<port>/")
    elif not isinstance(value, str) or not re.fullmatch(r"https?://\S{1,500}", value):
        raise ManifestError(f"{where}: '{key}' must be an http(s) URL")
    return value


def validate_manifest(manifest, where="manifest"):
    """Check one managed-project manifest and return it unchanged when valid."""
    if not isinstance(manifest, dict):
        raise ManifestError(f"{where}: the file must contain a JSON object")
    if manifest.get("manifestVersion") != MANIFEST_VERSION:
        raise ManifestError(f"{where}: 'manifestVersion' must be {MANIFEST_VERSION}")
    project_id = manifest.get("id")
    if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
        raise ManifestError(f"{where}: 'id' must use lowercase letters, numbers and hyphens")
    _text(manifest, "name", where, 120)
    _text(manifest, "description", where, 500, required=False)
    _text(manifest, "owner", where, 120)
    _url(manifest.get("repository"), "repository", where)
    branch = manifest.get("defaultBranch")
    if not isinstance(branch, str) or not BRANCH.fullmatch(branch):
        raise ManifestError(f"{where}: 'defaultBranch' must be a branch name")
    order = manifest.get("projectOrder", 100)
    if type(order) is not int or order < 0:
        raise ManifestError(f"{where}: 'projectOrder' must be a whole number of 0 or more")
    colour = manifest.get("colour")
    if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
        raise ManifestError(f"{where}: 'colour' must be a hex colour such as #5b8def")

    agents = manifest.get("allowedAgents")
    if (not isinstance(agents, list) or not agents or len(set(agents)) != len(agents)
            or any(agent not in KNOWN_AGENTS for agent in agents)):
        raise ManifestError(f"{where}: 'allowedAgents' must list one or more of "
                            f"{', '.join(KNOWN_AGENTS)}, each once")
    backup = manifest.get("backup")
    if backup is not None:
        if not isinstance(backup, dict) or backup.get("agent") not in KNOWN_AGENTS:
            raise ManifestError(f"{where}: 'backup.agent' must be one of {', '.join(KNOWN_AGENTS)}")
        if backup["agent"] not in agents:
            raise ManifestError(f"{where}: the backup agent '{backup['agent']}' must also be in 'allowedAgents'")
        _text(backup, "label", f"{where} backup", 300)

    link = manifest.get("workspaceLink")
    if link is not None:
        if not isinstance(link, dict):
            raise ManifestError(f"{where}: 'workspaceLink' must be an object")
        _text(link, "path", f"{where} workspaceLink", 400)
        if link.get("service") is not None:
            _url(link["service"], "workspaceLink.service", where, local_only=True)
        active = link.get("activeWorkspaces", [])
        if not isinstance(active, list) or any(
                not isinstance(item, dict) or not isinstance(item.get("label"), str)
                or not isinstance(item.get("path"), str) for item in active):
            raise ManifestError(f"{where}: each 'workspaceLink.activeWorkspaces' entry needs a label and a path")
        # A path may start with "~" (the user's home folder), so the shipped files hold no
        # machine-specific paths and still point at the right folders on this computer.
        link["path"] = os.path.expanduser(link["path"])
        for item in active:
            item["path"] = os.path.expanduser(item["path"])

    tracker = manifest.get("tracker")
    if tracker is not None:
        if not isinstance(tracker, dict):
            raise ManifestError(f"{where}: 'tracker' must be an object with a url and a label")
        _url(tracker.get("url"), "tracker.url", where)
        _text(tracker, "label", f"{where} tracker", 80)

    # The project's own site (for MycoQuest: MycoHub). Create XP Hub manages the project; the site
    # shows it. 'checkout' is the site's folder on this computer, used to build its friends' copy.
    site = manifest.get("site")
    if site is not None:
        if not isinstance(site, dict):
            raise ManifestError(f"{where}: 'site' must be an object")
        _text(site, "name", f"{where} site", 80)
        _url(site.get("url"), "site.url", where, local_only=True)
        if site.get("publicUrl") is not None:
            _url(site.get("publicUrl"), "site.publicUrl", where)
        _text(site, "checkout", f"{where} site", 400)
        site["checkout"] = os.path.expanduser(site["checkout"])

    rules = manifest.get("workRules", [])
    if not isinstance(rules, list) or any(
            not isinstance(rule, str) or not rule.strip() or len(rule) > 500 for rule in rules):
        raise ManifestError(f"{where}: 'workRules' must be a list of rules of 1 to 500 characters")
    return manifest


def validate_manifests(manifests):
    """Validate (where, manifest) pairs and reject two files that claim the same project id."""
    seen = {}
    for where, manifest in manifests:
        validate_manifest(manifest, where)
        if manifest["id"] in seen:
            raise ManifestError(f"{where}: project id '{manifest['id']}' is already used by {seen[manifest['id']]}")
        seen[manifest["id"]] = where
    return [manifest for _, manifest in manifests]
