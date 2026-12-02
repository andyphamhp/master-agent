"""Shared by the master-agent scripts: identity, locked and atomic JSON files, project config.

The scripts run with `python3 -I`, which leaves their folder off sys.path, so each one adds
`os.path.dirname(os.path.realpath(__file__))` before importing this module.
"""
import contextlib
import datetime
import fcntl
import json
import os
import re

HEARTBEAT_STALE_S = 25 * 60
WATCH_STALE_S = 90  # the watch stamps its session more often than this while it is armed
LEASE_S = 5 * 60  # how long an edit of notes.md may hold the memory lock


class BridgeError(Exception):
    """A refusal to print as one line; the script exits 2."""


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def now_iso():
    return now().isoformat(timespec="seconds")


def age_seconds(stamp):
    """Seconds since an ISO stamp; infinity when it is missing or unreadable."""
    try:
        return (now() - datetime.datetime.fromisoformat(stamp)).total_seconds()
    except (TypeError, ValueError):
        return float("inf")


def is_watching(session):
    return age_seconds(session.get("watch")) < WATCH_STALE_S


def append_line(path, data):
    """Append one JSON line; a single write, so parallel writers do not interleave."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "ab", buffering=0) as f:
        f.write((json.dumps(data, ensure_ascii=False) + "\n").encode())


def identity():
    """Who runs this command. The app session id survives restarts and /clear; the CLI id does not."""
    host = os.environ.get("CLAUDE_CODE_HOST_SESSION_ID", "")
    if not host:
        raise BridgeError("CLAUDE_CODE_HOST_SESSION_ID is not set: run this from a desktop app session")
    # Two copies of the app (e.g. Claude and Claude-2) cannot see each other's sessions.
    found = re.search(r"Application Support/([^/]+)/claude-code/", os.environ.get("CLAUDE_CODE_EXECPATH", ""))
    return {"host": host, "cli": os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
            "app": found.group(1) if found else "unknown"}


@contextlib.contextmanager
def locked(path):
    """Exclusive lock for a read-modify-write; released when the block or the process ends."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def load_json(path, default):
    """`default` when the file is absent. A corrupt file raises, so it is never overwritten."""
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except ValueError as e:
        raise BridgeError(f"unreadable JSON in {path}: {e}")


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def registry_path():
    return os.environ.get("BRIDGE_REGISTRY") or os.path.expanduser("~/.claude/session-bridge/bridges.json")


def ensure_config(notes):
    """<notes>/config.json; created with the repo the notes folder sits in (<repo>/.claude/<notes>)."""
    path = os.path.join(notes, "config.json")
    config = load_json(path, None)
    if config is None:
        config = {"repo": os.path.dirname(os.path.dirname(os.path.realpath(notes)))}
        write_json(path, config)
    return config
