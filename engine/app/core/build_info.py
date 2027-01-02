"""
Installed-build metadata.

The installer records which GitHub commit was installed into a small
``build-info.json`` file next to the application (kept *outside* ``engine/`` so
it survives updates). This module reads that file — and, when running from a
source checkout, falls back to the local git HEAD — and exposes it to the API so
the UI can show exactly which version is running.
"""
from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path

from app.config import settings

APP_VERSION = "1.0.0"

# engine/app/core/build_info.py -> [0]=core [1]=app [2]=engine [3]=<install or repo root>
_INSTALL_ROOT = Path(__file__).resolve().parents[3]
_BUILD_INFO_FILE = _INSTALL_ROOT / "build-info.json"


def _read_build_file() -> dict:
    try:
        with open(_BUILD_INFO_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@lru_cache(maxsize=1)
def _read_git() -> dict:
    """Best-effort read of the local git HEAD (developer / from-source runs).

    Cached because a source checkout has a ``.git`` directory and this shells
    out to git; the HEAD only moves on commit, and a dev restart picks it up.
    A real installation has no ``.git``, so this returns ``{}`` without work.
    """
    if not (_INSTALL_ROOT / ".git").exists():
        return {}
    try:
        out = subprocess.run(
            ["git", "-C", str(_INSTALL_ROOT), "log", "-1", "--format=%H%x1f%cI%x1f%s"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode != 0:
            return {}
        commit, _, rest = out.stdout.strip().partition("\x1f")
        date, _, message = rest.partition("\x1f")
        if not commit:
            return {}
        return {"commit": commit, "commit_date": date, "commit_message": message, "source": "dev"}
    except Exception:
        return {}


def load_build_info() -> dict:
    """Return the normalised build metadata for the running installation.

    Deliberately *not* cached: the installer rewrites ``build-info.json`` while
    the app may still be running, and the About panel / update check live off
    this value. Reading it fresh on each call means a successful update is
    reflected immediately instead of the app insisting a newer build is
    available until it happens to be restarted.
    """
    data = {**_read_git(), **_read_build_file()}

    commit = (data.get("commit") or "").strip() or None
    branch = (data.get("branch") or settings.github_branch or "").strip() or None
    repo = (data.get("repo") or settings.github_repo or "").strip() or None

    return {
        "version": data.get("version") or APP_VERSION,
        "commit": commit,
        "commit_short": commit[:7] if commit else None,
        "commit_date": data.get("commit_date") or None,
        "commit_message": (data.get("commit_message") or "").strip() or None,
        "branch": branch,
        "repo": repo,
        "source": data.get("source") or "unknown",
        "installed_at": data.get("installed_at") or None,
    }
