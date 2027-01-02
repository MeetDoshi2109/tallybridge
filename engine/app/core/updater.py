"""
Update checker.

Asks the GitHub API for the newest commit on the configured branch and compares
it with the commit that is currently installed, so the UI can tell the user
whether a newer version is available. Fails soft (returns a message, never
raises) so the app keeps working offline.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import httpx

from app.config import settings
from app.core.build_info import load_build_info

logger = logging.getLogger(__name__)

_TIMEOUT = 8.0


def _first_line(text: str | None) -> str | None:
    if not text:
        return None
    return text.strip().splitlines()[0][:200] or None


async def check_for_update() -> dict:
    build = load_build_info()
    installed_commit = build.get("commit")

    result: dict = {
        "installed": {
            "version": build.get("version"),
            "commit": installed_commit,
            "commit_short": build.get("commit_short"),
            "commit_date": build.get("commit_date"),
            "branch": build.get("branch"),
            "source": build.get("source"),
            "installed_at": build.get("installed_at"),
        },
        "repo": settings.github_repo,
        "branch": settings.github_branch,
        "latest": None,
        "update_available": None,
        "reachable": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "message": "",
    }

    url = f"https://api.github.com/repos/{settings.github_repo}/commits/{settings.github_branch}"
    # GitHub serves unauthenticated API responses through a ~1 minute CDN cache.
    # Without a unique query string a check run right after an update could still
    # see the previous commit and report that a newer build is available even
    # though the app is already current. The nonce forces a fresh read of the head.
    params = {"_": int(time.time())}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(
                url,
                params=params,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "TallyBridge",
                },
            )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001 — network hiccups must not bubble up
        logger.warning("Update check failed: %s", exc)
        result["message"] = (
            "Couldn't reach GitHub to check for updates. You may be offline — try again later."
        )
        return result

    sha = payload.get("sha")
    commit = payload.get("commit") or {}
    result["latest"] = {
        "commit": sha,
        "commit_short": sha[:7] if sha else None,
        "commit_date": (commit.get("committer") or {}).get("date"),
        "commit_message": _first_line(commit.get("message")),
        "url": payload.get("html_url"),
    }
    result["reachable"] = True

    if sha and installed_commit:
        result["update_available"] = sha != installed_commit
        result["message"] = (
            "A newer version is available — run the TallyBridge installer to update."
            if result["update_available"]
            else "You're running the latest version."
        )
    else:
        result["update_available"] = None
        result["message"] = (
            "Couldn't determine which version is installed, but the latest version on GitHub is shown below."
        )
    return result
