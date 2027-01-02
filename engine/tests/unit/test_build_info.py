"""Unit tests — installed build metadata (About / update check)"""
import json

import app.core.build_info as bi


def _write(path, commit: str) -> None:
    path.write_text(
        json.dumps({"version": "1.0.0", "repo": "o/r", "branch": "main",
                    "source": "github", "commit": commit}),
        encoding="utf-8",
    )


def test_build_info_reflects_new_install_without_restart(tmp_path, monkeypatch):
    """
    The installer rewrites build-info.json while the app may still be running.
    The About panel must report the newly installed commit straight away instead
    of insisting a newer build is available until the server is restarted.
    """
    info = tmp_path / "build-info.json"
    monkeypatch.setattr(bi, "_BUILD_INFO_FILE", info)
    monkeypatch.setattr(bi, "_read_git", lambda: {})  # ignore any dev .git

    _write(info, "a" * 40)
    first = bi.load_build_info()
    assert first["commit"] == "a" * 40
    assert first["commit_short"] == "a" * 7

    _write(info, "b" * 40)
    second = bi.load_build_info()
    assert second["commit"] == "b" * 40
    assert second["commit_short"] == "b" * 7
