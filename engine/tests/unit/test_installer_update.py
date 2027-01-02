"""Unit tests -- installer update source.

The installer records which GitHub commit it installed in ``build-info.json``,
and the About panel compares that against the branch head to decide whether a
newer build is available. If the recorded commit ever disagrees with the code
that was actually downloaded, a freshly updated app keeps reporting that an
update is available.
"""
import importlib.util
from pathlib import Path

# engine/tests/unit/test_installer_update.py -> [0]=unit [1]=tests [2]=engine [3]=repo root
_ROOT = Path(__file__).resolve().parents[3]
_INSTALLER = _ROOT / "installer" / "install.py"


def _load_installer():
    spec = importlib.util.spec_from_file_location("tb_installer", _INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


installer = _load_installer()


def test_github_update_downloads_the_commit_it_records(tmp_path, monkeypatch):
    """
    The archive must be fetched by the same SHA that is written to
    ``build-info.json``. Downloading the moving branch while recording a commit
    read from a separate API call let a fresh install look out of date.
    """
    bundled = tmp_path / "bundled"
    code = tmp_path / "downloaded"
    code.mkdir()
    sha = "a" * 40

    monkeypatch.setattr(
        installer, "fetch_commit_info",
        lambda log: {"commit": sha, "commit_date": "2027-01-02T00:00:00Z", "commit_message": "x"},
    )
    seen = {}

    def fake_download(log, ref):
        seen["ref"] = ref
        return code

    monkeypatch.setattr(installer, "download_source", fake_download)

    root, info = installer.resolve_code_source(bundled, lambda _m: None, True)

    assert root == code
    assert info["commit"] == sha
    assert seen["ref"] == sha  # downloaded the exact commit that gets recorded


def test_offline_install_falls_back_to_bundled(tmp_path, monkeypatch):
    """Without GitHub the installer uses the bundled copy and records no commit."""
    bundled = tmp_path / "bundled"
    monkeypatch.setattr(installer, "fetch_commit_info", lambda log: None)
    monkeypatch.setattr(installer, "download_source", lambda log, ref: None)

    root, info = installer.resolve_code_source(bundled, lambda _m: None, True)

    assert root == bundled
    assert info is None
