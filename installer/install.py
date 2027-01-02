"""
TallyBridge Setup -- Windows installer / updater.

Run the produced TallyBridge-Setup.exe on any Windows PC. On first run it
installs the app; on a PC where TallyBridge is already installed it acts as an
updater, refreshing the application code while keeping your data intact.

It will:

  1. make sure a suitable Python is available (installing it via winget if not),
  2. download the latest code from GitHub (falling back to the version bundled
     with this installer if there is no internet),
  3. copy the application files to a per-user location, preserving your
     database, settings (.env) and uploads when updating,
  4. create/reuse a private virtual environment,
  5. install all Python dependencies,
  6. verify that everything loads,
  7. add a Desktop (and Start Menu) shortcut that starts TallyBridge and opens
     it in your browser.

Everything installs for the current user only -- no administrator rights needed.
"""
from __future__ import annotations

import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

APP_NAME = "TallyBridge"
APP_VERSION = "1.0.0"
PORT = 8765
HEALTH_URL = f"http://127.0.0.1:{PORT}/api/v1/health"

# Where "update" pulls the newest application code from.
REPO_URL = "https://github.com/MeetDoshi2109/tallybridge"
REPO_BRANCH = "main"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

EXCLUDE_DIRS = {
    "venv", "__pycache__", "uploads", "temp", "node_modules", "tests",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", ".buildvenv",
    "build", "release", "logs",
}
# NOTE: ".env" is excluded so an update never overwrites a user's settings
# (and so the developer's own .env is never baked into the installer).
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".db", ".log", ".env")

WINGET_PYTHON_IDS = ("Python.Python.3.12", "Python.Python.3.11", "Python.Python.3.10")


class FriendlyError(Exception):
    """An error we can show to the user in plain English."""

    def __init__(self, title: str, message: str, details: str = "") -> None:
        super().__init__(message)
        self.title = title
        self.message = message
        self.details = details


# --------------------------------------------------------------------------- helpers

def source_root() -> Path:
    """Where the bundled application files live (works frozen and from source)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def installer_dir() -> Path:
    """The folder TallyBridge-Setup.exe was run from (usually Downloads)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_install_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Programs" / APP_NAME


def normalize_install_dir(value: str) -> Path:
    """Always return an absolute path so shortcuts never contain relative paths."""
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    return p.resolve()


def run_streamed(cmd: list, log, cwd: Path | None = None) -> int:
    log("$ " + " ".join(str(c) for c in cmd))
    proc = subprocess.Popen(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        creationflags=CREATE_NO_WINDOW,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            log(line)
    proc.wait()
    return proc.returncode


def run_quiet(cmd: list, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
    )


def server_is_up(timeout: float = 1.0) -> bool:
    """Return True once the TallyBridge web server answers its health check."""
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def stop_running_server(log) -> None:
    """
    Stop a TallyBridge server that is already running.

    The launcher keeps the previous server alive on the app port. If it is not
    stopped, the copy opened after an update is still the *old* code (the
    launcher only opens the browser once the port answers), and the running
    process keeps its SQLite database locked -- which also breaks imports. So an
    update must stop the previous instance before copying the new files.
    """
    log("Stopping any running TallyBridge so the update takes effect...")
    # Match both the shortcut launcher (launcher.py) and the engine server
    # itself (uvicorn app.main:app), so a previous instance is stopped however
    # it was started. Otherwise the old process keeps the port, the launcher
    # just reopens the *old* server, and the update appears to do nothing.
    script = (
        "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | "
        "Where-Object { $_.CommandLine -and "
        "($_.CommandLine -match 'launcher\\.py' -or $_.CommandLine -match 'app\\.main:app') } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    powershell(script)
    for _ in range(40):
        if not server_is_up(timeout=0.3):
            return
        time.sleep(0.25)
    log("Warning: a previous TallyBridge instance may still be running.")


def copy_tree(src: Path, dst: Path, log) -> None:
    if not src.exists():
        return
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        rel = Path(dirpath).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for name in filenames:
            if name.endswith(EXCLUDE_SUFFIX):
                continue
            shutil.copy2(Path(dirpath) / name, dst / rel / name)


# --------------------------------------------------------------------------- update source

def is_installed(install_dir: Path) -> bool:
    """True when TallyBridge is already installed at this location."""
    return (install_dir / "engine" / "app" / "main.py").exists()


def _repo_parts() -> tuple[str, str]:
    slug = REPO_URL.rstrip("/").split("github.com/")[-1]
    if slug.endswith(".git"):
        slug = slug[:-4]
    owner, _, name = slug.partition("/")
    return owner, name


def _safe_extract(tar: tarfile.TarFile, dest: Path) -> None:
    """Extract an archive, refusing any entry that would escape ``dest``."""
    base = dest.resolve()
    for member in tar.getmembers():
        target = (dest / member.name).resolve()
        if base != target and base not in target.parents:
            raise ValueError("Unsafe path in downloaded archive")
    tar.extractall(dest)


def download_source(log, ref: str) -> Path | None:
    """
    Download a commit of the repository and return the extracted root.

    ``ref`` is a commit SHA or a branch name. The caller passes a SHA so the code
    that gets installed is exactly the commit that is recorded in
    ``build-info.json`` -- downloading a moving branch while recording a commit
    read separately could make a freshly updated app keep reporting that a newer
    build was available. Uses GitHub's archive endpoint, so ``git`` does not need
    to be installed. Returns ``None`` (rather than raising) when the download or
    the archive contents are not usable, so the caller can fall back to the
    bundled code.
    """
    owner, name = _repo_parts()
    url = f"https://codeload.github.com/{owner}/{name}/tar.gz/{ref}"
    log(f"Downloading the latest version from GitHub ({REPO_BRANCH})...")
    log(f"$ GET {url}")

    tmp = Path(tempfile.mkdtemp(prefix="tallybridge-src-"))
    archive = tmp / "source.tar.gz"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}-Setup"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(archive, "wb") as fh:
            shutil.copyfileobj(resp, fh)
        # Extract next to the archive so removing the returned root's parent
        # also removes ``source.tar.gz`` -- otherwise every install left a
        # stray copy of the download behind in %TEMP%.
        with tarfile.open(archive, "r:gz") as tar:
            _safe_extract(tar, tmp)
    except Exception as exc:  # noqa: BLE001
        log(f"Could not download the latest version: {exc}")
        shutil.rmtree(tmp, ignore_errors=True)
        return None

    roots = [p for p in tmp.iterdir() if p.is_dir()]
    root = roots[0] if roots else None
    if root is None or not (root / "engine" / "app" / "main.py").exists():
        log("The downloaded package did not look like a TallyBridge release.")
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    return root


def resolve_code_source(bundled: Path, log, allow_github: bool,
                        confirm_retry=None) -> tuple[Path, dict | None]:
    """
    Pick where the application code comes from: GitHub latest, else bundled.

    Returns ``(code_root, commit_info)`` where ``commit_info`` is the commit that
    was actually installed (``None`` for a bundled install). The commit is
    resolved *before* the download and the archive is fetched by that exact SHA,
    so the code on disk and the recorded build always agree -- otherwise a
    just-updated app could keep reporting that a newer build was available.

    The newest code is always preferred so the installed app carries the latest
    bug fixes. When the download fails the user is asked to connect to the
    internet and retry; only if they decline (or there is no dialog) does the
    installer fall back to the copy bundled with this exe.
    """
    if not allow_github:
        log("Using the version bundled with this installer.")
        return bundled, None

    while True:
        # Ask GitHub which commit is the head, then download that commit. Reading
        # the commit id separately from the download meant the two could disagree
        # (GitHub's commit API can lag its archive endpoint by up to a minute), so
        # a fresh update recorded an older commit and looked out of date.
        commit_info = fetch_commit_info(log)
        ref = (commit_info or {}).get("commit") or REPO_BRANCH
        fetched = download_source(log, ref)
        if fetched is not None:
            log("Using the latest code from GitHub.")
            return fetched, commit_info

        log("Could not download the latest version from GitHub.")
        if confirm_retry is None:
            break
        if not confirm_retry(
            "Internet connection needed",
            "TallyBridge needs to download the latest version, but it could not "
            "reach the internet.\n\n"
            "Please connect this PC to the internet and click Retry.\n\n"
            "Choosing Cancel installs the (possibly older) version bundled with "
            "this installer instead.",
        ):
            break
        log("Retrying the download...")

    log("Falling back to the version bundled with this installer.")
    return bundled, None


def fetch_commit_info(log) -> dict | None:
    """
    Ask the GitHub API which commit is currently the head of the branch.

    The tarball download carries no commit id, so this is how the installed
    build knows exactly which version it is. Returns ``None`` when GitHub cannot
    be reached (the caller then records the install as "bundled").
    """
    owner, name = _repo_parts()
    # GitHub serves unauthenticated API responses through a ~1 minute CDN cache,
    # so an install run shortly after a push would otherwise read the *previous*
    # commit and record a build older than the code it just downloaded -- making
    # the freshly updated app keep reporting that an update was available. A
    # unique query string bypasses that cache so we read the true head.
    url = f"https://api.github.com/repos/{owner}/{name}/commits/{REPO_BRANCH}?_={int(time.time())}"
    try:
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"{APP_NAME}-Setup"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.load(resp)
    except Exception as exc:  # noqa: BLE001
        log(f"Could not determine the exact version from GitHub: {exc}")
        return None

    sha = payload.get("sha")
    if not sha:
        return None
    commit = payload.get("commit") or {}
    lines = (commit.get("message") or "").strip().splitlines()
    return {
        "commit": sha,
        "commit_date": (commit.get("committer") or {}).get("date"),
        "commit_message": lines[0][:200] if lines else None,
    }


def write_build_info(install_dir: Path, commit_info: dict | None, log) -> None:
    """
    Record the installed build next to the app so the UI can show its version.

    Written outside ``engine/`` so it is not overwritten by the engine copy
    during the next update.
    """
    data = {
        "version": APP_VERSION,
        "repo": "/".join(_repo_parts()),
        "branch": REPO_BRANCH,
        "source": "github" if commit_info else "bundled",
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    if commit_info:
        data.update(commit_info)
        data["commit_short"] = commit_info["commit"][:7]
    try:
        with open(install_dir / "build-info.json", "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        log(f"Recorded installed build: {data.get('commit_short') or data['source']}")
    except Exception as exc:  # noqa: BLE001
        log(f"Could not record the build info: {exc}")


# --------------------------------------------------------------------------- python discovery

def _python_version(cmd: list) -> tuple | None:
    try:
        res = run_quiet(cmd + ["-c", "import sys;print('%d.%d' % sys.version_info[:2])"])
    except Exception:
        return None
    if res.returncode != 0:
        return None
    last = res.stdout.strip().splitlines()
    if not last:
        return None
    try:
        major, minor = (int(x) for x in last[-1].split(".")[:2])
    except ValueError:
        return None
    return (major, minor)


def _python_candidates():
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    for ver in ("313", "312", "311", "310"):
        p = local / "Programs" / "Python" / f"Python{ver}" / "python.exe"
        if p.exists():
            yield [str(p)]
    for ver in ("313", "312", "311", "310"):
        p = Path(f"C:/Python{ver}/python.exe")
        if p.exists():
            yield [str(p)]
    if shutil.which("py"):
        for tag in ("3.13", "3.12", "3.11", "3.10", "3"):
            yield ["py", f"-{tag}"]
    for name in ("python", "python3"):
        exe = shutil.which(name)
        if exe:
            yield [exe]


def find_python() -> list | None:
    seen = set()
    for cmd in _python_candidates():
        key = tuple(cmd)
        if key in seen:
            continue
        seen.add(key)
        version = _python_version(cmd)
        if version and version >= (3, 9):
            return cmd
    return None


def winget_available() -> bool:
    return shutil.which("winget") is not None


def winget_install_python(log) -> bool:
    for pkg in WINGET_PYTHON_IDS:
        log(f"Installing {pkg} via winget (this may take a few minutes)...")
        code = run_streamed(
            [
                "winget", "install", "-e", "--id", pkg,
                "--accept-source-agreements", "--accept-package-agreements",
                "--silent", "--disable-interactivity",
            ],
            log,
        )
        if code == 0:
            return True
    return False


# --------------------------------------------------------------------------- shortcuts

def powershell(script: str) -> subprocess.CompletedProcess:
    return run_quiet(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script])


def shell_folder(kind: str) -> Path | None:
    res = powershell(f"[Environment]::GetFolderPath('{kind}')")
    out = res.stdout.strip()
    return Path(out) if out else None


def make_shortcut(link: Path, target: Path, args: str, workdir: Path, icon: str, log) -> bool:
    def q(value) -> str:
        return str(value).replace("'", "''")

    link.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{q(link)}'); "
        f"$sc.TargetPath = '{q(target)}'; "
        f"$sc.Arguments = '{q(args)}'; "
        f"$sc.WorkingDirectory = '{q(workdir)}'; "
        f"$sc.IconLocation = '{q(icon)}'; "
        f"$sc.Description = '{q(APP_NAME)}'; "
        "$sc.Save()"
    )
    if powershell(script).returncode != 0:
        log(f"Warning: could not create the shortcut at {link}")
        return False
    return True


def create_shortcuts(install_dir: Path, venv_python: Path, icon: Path | None, log) -> None:
    launcher = install_dir / "installer" / "launcher.py"
    # Use pythonw.exe so the server starts quietly with no console window.
    pythonw = venv_python.with_name("pythonw.exe")
    target = pythonw if pythonw.exists() else venv_python
    args = f'"{launcher}"'
    icon_value = f"{icon},0" if icon else f"{target},0"

    desktop = shell_folder("Desktop")
    if desktop:
        if make_shortcut(desktop / f"{APP_NAME}.lnk", target, args, install_dir, icon_value, log):
            log(f"Desktop shortcut created: {desktop / (APP_NAME + '.lnk')}")

    programs = shell_folder("Programs")
    if programs:
        start_menu = programs / APP_NAME
        if make_shortcut(start_menu / f"{APP_NAME}.lnk", target, args, install_dir, icon_value, log):
            log(f"Start Menu shortcut created: {start_menu / (APP_NAME + '.lnk')}")

    # Also drop a shortcut next to the installer itself, so a shortcut is left
    # in the folder it was run from (typically Downloads).
    origin = installer_dir()
    if origin != install_dir:
        if make_shortcut(origin / f"{APP_NAME}.lnk", target, args, install_dir, icon_value, log):
            log(f"Shortcut created next to the installer: {origin / (APP_NAME + '.lnk')}")


# --------------------------------------------------------------------------- install steps

def install(install_dir: Path, log, progress, status, allow_github: bool = True,
            step=None, confirm_retry=None) -> None:
    bundled = source_root()

    # Always work with an absolute path so shortcuts never end up relative.
    install_dir = normalize_install_dir(str(install_dir))
    updating = is_installed(install_dir)

    def mark(index: int) -> None:
        """Tell the UI which setup stage is now running (for the step list)."""
        if step:
            step(index)

    # 1. Python -------------------------------------------------------------
    status("Checking for Python...")
    mark(0)
    progress(5)
    log("Looking for a suitable Python installation...")
    py = find_python()
    if py is None and winget_available():
        log("Python was not found -- attempting an automatic install via winget...")
        if winget_install_python(log):
            py = find_python()
    if py is None:
        raise FriendlyError(
            "Python is required",
            "TallyBridge needs Python 3.9 or newer, but it could not be found on this PC.\n\n"
            "Please install Python from https://www.python.org/downloads/ "
            "(tick \"Add Python to PATH\" during setup), then run this installer again.",
        )
    log(f"Using Python: {' '.join(py)}")

    # 2. Fetch + copy application files ------------------------------------
    status("Getting the latest version...")
    mark(1)
    progress(12)
    code_src, commit_info = resolve_code_source(bundled, log, allow_github, confirm_retry)

    status("Copying application files...")
    mark(2)
    progress(20)
    log(f"{'Updating' if updating else 'Installing'} into: {install_dir}")
    if updating:
        log("Your database, settings and uploaded files are kept.")
        # A previous instance must be stopped or the update would appear to do
        # nothing: the launcher would just reopen the still-running old server.
        stop_running_server(log)

    engine_dst = install_dir / "engine"
    copy_tree(code_src / "engine", engine_dst, log)

    # Prefer the frontend that ships with the downloaded source (it is committed
    # under apps/web/dist so an update can deliver UI changes); fall back to the
    # copy built into this installer when the download is unavailable.
    dist_src = code_src / "apps" / "web" / "dist"
    if not dist_src.exists():
        dist_src = bundled / "apps" / "web" / "dist"
    copy_tree(dist_src, install_dir / "apps" / "web" / "dist", log)

    def first_existing(*paths: Path) -> Path | None:
        for p in paths:
            if p.exists():
                return p
        return None

    launcher_src = first_existing(
        code_src / "installer" / "launcher.py",
        bundled / "installer" / "launcher.py",
    )
    (install_dir / "installer").mkdir(parents=True, exist_ok=True)
    if launcher_src is not None:
        shutil.copy2(launcher_src, install_dir / "installer" / "launcher.py")

    icon_src = first_existing(
        bundled / "installer" / "assets" / "tallybridge.ico",
        code_src / "installer" / "assets" / "tallybridge.ico",
    )
    icon_dst = install_dir / "assets" / "tallybridge.ico"
    if icon_src is not None:
        icon_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(icon_src, icon_dst)
    else:
        icon_dst = None

    (engine_dst / "uploads").mkdir(exist_ok=True)
    (engine_dst / "temp").mkdir(exist_ok=True)

    # Keep the user's settings; only create .env from the template when missing.
    env_file = engine_dst / ".env"
    if not env_file.exists() and (engine_dst / ".env.example").exists():
        shutil.copy2(engine_dst / ".env.example", env_file)
        log("Created engine/.env from template.")

    # The downloaded copy is no longer needed once the files are in place.
    if code_src != bundled:
        shutil.rmtree(code_src.parent, ignore_errors=True)

    # 3. Virtual environment ------------------------------------------------
    status("Creating the virtual environment...")
    mark(3)
    progress(35)
    venv_dir = engine_dst / "venv"
    venv_python = venv_dir / "Scripts" / "python.exe"
    if venv_python.exists():
        log("Reusing the existing virtual environment.")
    else:
        log("Creating a private Python environment...")
        code = run_streamed(py + ["-m", "venv", str(venv_dir)], log)
        if code != 0 or not venv_python.exists():
            raise FriendlyError(
                "Could not create the environment",
                "TallyBridge could not create its Python environment.\n\n"
                "Make sure Python 3.9 or newer is installed correctly, then run this installer again.",
            )

    # 4. Dependencies -------------------------------------------------------
    status("Installing dependencies (a few minutes)...")
    mark(4)
    progress(45)
    log("Installing dependencies -- this can take a few minutes...")
    run_streamed([venv_python, "-m", "pip", "install", "--upgrade", "pip", "wheel", "setuptools"], log)
    requirements = engine_dst / "requirements.txt"
    code = run_streamed([venv_python, "-m", "pip", "install", "-r", str(requirements)], log)
    if code != 0:
        raise FriendlyError(
            "Dependency installation failed",
            "Some of the components could not be installed.\n\n"
            "Check your internet connection and run this installer again. "
            "If it keeps failing, the messages above can help identify the missing package.",
        )

    # 5. Verify -------------------------------------------------------------
    status("Verifying the installation...")
    mark(5)
    progress(80)
    log("Verifying that all components load correctly...")
    # Import the real application (not just its libraries) so that missing
    # pieces -- e.g. greenlet for SQLAlchemy's async support -- are caught now.
    check = run_quiet([venv_python, "-c", "import app.main"], cwd=engine_dst)
    if check.returncode != 0:
        raise FriendlyError(
            "Verification failed",
            "TallyBridge finished installing but could not start its components.\n\n"
            "Please run this installer again. If the problem continues, share the log above.",
            details=(check.stderr or check.stdout or "").strip(),
        )
    log("All components verified successfully.")

    # Record which build is now installed so the app can show its version.
    write_build_info(install_dir, commit_info, log)

    # 6. Shortcuts ----------------------------------------------------------
    status("Creating shortcuts...")
    mark(6)
    progress(90)
    create_shortcuts(install_dir, venv_python, icon_dst, log)

    progress(100)
    status("Finished")
    log("")
    if updating:
        log("TallyBridge has been updated to the latest version.")
        log("Your data was left untouched.")
    else:
        log("TallyBridge is installed and ready to use.")
    log("Open it any time from the TallyBridge shortcut on your Desktop.")


# --------------------------------------------------------------------------- GUI

def build_gui(initial_dir: Path, allow_github: bool = True) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext

    # ---- palette ---------------------------------------------------------
    BG = "#0b1120"          # window background
    CARD = "#111c33"        # panel background
    FIELD = "#0d1729"       # text field background
    BORDER = "#1f2b46"      # subtle borders
    ACCENT = "#3b82f6"      # brand blue
    ACCENT_LIGHT = "#7cb0ff"
    SUCCESS = "#22c55e"
    TEXT = "#e6edf7"
    MUTED = "#93a4bf"
    TRACK = "#1c2942"

    STEPS = (
        "Checking for Python",
        "Fetching the latest version",
        "Copying application files",
        "Creating the virtual environment",
        "Installing dependencies",
        "Verifying the installation",
        "Creating shortcuts",
    )

    # Crisp fonts on high-DPI displays.
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    # ---- small animated widgets -----------------------------------------
    class GlowBar(tk.Canvas):
        """A rounded progress bar with a moving shimmer while working."""

        def __init__(self, master, height: int = 10):
            super().__init__(master, height=height, bg=BG, highlightthickness=0, bd=0)
            self._h = height
            self.value = 0.0
            self.active = False
            self.phase = 0
            self.bind("<Configure>", lambda _e: self.render())

        def set(self, value: float, active: bool | None = None) -> None:
            self.value = max(0.0, min(100.0, float(value)))
            if active is not None:
                self.active = active
            self.render()

        def tick(self) -> None:
            if self.active:
                self.phase = (self.phase + 3) % 100
                self.render()

        def render(self) -> None:
            self.delete("all")
            width = self.winfo_width()
            if width <= 1:
                return
            h = self._h
            pad = h / 2 + 0.5
            x0, x1 = pad, width - pad
            y = h / 2
            self.create_line(x0, y, x1, y, width=h, capstyle="round", fill=TRACK)
            frac = self.value / 100.0
            if frac <= 0:
                return
            fx = x0 + (x1 - x0) * frac
            if fx - x0 < h:
                fx = x0 + h
            self.create_line(x0, y, fx, y, width=h, capstyle="round", fill=ACCENT)
            if self.active and frac > 0.05:
                band = max((x1 - x0) * 0.16, h * 2)
                center = x0 + (x1 - x0) * (self.phase / 100.0)
                s0 = max(x0, center - band / 2)
                s1 = min(fx, center + band / 2)
                if s1 > s0 + 1:
                    self.create_line(s0, y, s1, y, width=max(2, h - 2),
                                     capstyle="round", fill=ACCENT_LIGHT)

    class Spinner(tk.Canvas):
        """A small rotating ring shown next to the status text."""

        def __init__(self, master, size: int = 16):
            super().__init__(master, width=size, height=size, bg=BG,
                             highlightthickness=0, bd=0)
            self._s = size
            self._angle = 90
            self._on = False

        def start(self) -> None:
            self._on = True

        def stop(self) -> None:
            self._on = False
            self.delete("all")

        def tick(self) -> None:
            if not self._on:
                return
            self.delete("all")
            s = self._s
            self.create_oval(2, 2, s - 2, s - 2, outline=TRACK, width=2)
            self.create_arc(2, 2, s - 2, s - 2, start=self._angle, extent=100,
                            style="arc", outline=ACCENT, width=2)
            self._angle = (self._angle - 25) % 360

    class StepDot(tk.Canvas):
        """Status dot for one setup stage (pending / active / done)."""

        def __init__(self, master, size: int = 18):
            super().__init__(master, width=size, height=size, bg=CARD,
                             highlightthickness=0, bd=0)
            self._s = size
            self.state = "pending"
            self.render()

        def set(self, state: str) -> None:
            self.state = state
            self.render()

        def render(self, pulse: float = 0.0) -> None:
            self.delete("all")
            c = self._s / 2
            r = 6.0
            if self.state == "done":
                self.create_oval(c - r, c - r, c + r, c + r, fill=SUCCESS, outline="")
                self.create_line(c - 3, c, c - 1, c + 3, c + 3.5, c - 3.5,
                                 fill="#04121f", width=2,
                                 capstyle="round", joinstyle="round")
            elif self.state == "active":
                rr = r + 2.5 * pulse
                self.create_oval(c - rr, c - rr, c + rr, c + rr, outline=ACCENT, width=2)
                self.create_oval(c - 3.2, c - 3.2, c + 3.2, c + 3.2, fill=ACCENT, outline="")
            else:
                self.create_oval(c - r, c - r, c + r, c + r, outline=BORDER, width=2)

    def make_button(parent, text, command, kind="secondary"):
        """A flat, hoverable button that ignores ttk's grey Windows look."""
        if kind == "primary":
            bg, hover, fg = ACCENT, ACCENT_LIGHT, "#ffffff"
        elif kind == "ghost":
            bg, hover, fg = BG, CARD, MUTED
        else:
            bg, hover, fg = CARD, "#1b2942", TEXT
        btn = tk.Button(
            parent, text=text, command=command, bg=bg, fg=fg,
            activebackground=hover, activeforeground=fg,
            font=("Segoe UI", 10, "bold" if kind == "primary" else "normal"),
            relief="flat", bd=0, highlightthickness=0, padx=16, pady=8,
            cursor="hand2",
        )

        def on_enter(_e):
            if str(btn["state"]) != "disabled":
                btn.configure(bg=hover)

        def on_leave(_e):
            if str(btn["state"]) != "disabled":
                btn.configure(bg=bg)

        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        return btn

    # ---- window ----------------------------------------------------------
    root = tk.Tk()
    root.title(f"{APP_NAME} Setup")
    root.configure(bg=BG)

    messages: "queue.Queue[tuple]" = queue.Queue()
    state = {"busy": False, "done": False}
    install_dir = tk.StringVar(value=str(initial_dir))
    target_progress = [0.0]
    shown_progress = [0.0]
    current_step: list = [None]
    clock = [0]

    # Header
    header = tk.Frame(root, bg=BG)
    header.pack(fill="x")
    tk.Frame(header, bg=ACCENT, height=3).pack(fill="x")
    head_inner = tk.Frame(header, bg=BG)
    head_inner.pack(fill="x", padx=24, pady=(14, 12))
    tk.Label(head_inner, text=f"{APP_NAME} Setup", bg=BG, fg=TEXT,
             font=("Segoe UI", 18, "bold")).pack(anchor="w")
    subtitle_var = tk.StringVar()
    tk.Label(head_inner, textvariable=subtitle_var, bg=BG, fg=MUTED,
             font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))

    content = tk.Frame(root, bg=BG)
    content.pack(fill="both", expand=True, padx=24)

    # Install folder card
    folder_card = tk.Frame(content, bg=CARD, highlightbackground=BORDER,
                           highlightthickness=1)
    folder_card.pack(fill="x")
    folder_inner = tk.Frame(folder_card, bg=CARD)
    folder_inner.pack(fill="x", padx=16, pady=14)
    tk.Label(folder_inner, text="INSTALLATION FOLDER", bg=CARD, fg=MUTED,
             font=("Segoe UI", 8, "bold")).pack(anchor="w")
    path_row = tk.Frame(folder_inner, bg=CARD)
    path_row.pack(fill="x", pady=(8, 0))
    path_entry = tk.Entry(
        path_row, textvariable=install_dir, font=("Segoe UI", 10),
        bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
        highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
    )
    path_entry.pack(side="left", fill="x", expand=True, ipady=6)
    browse_btn = make_button(path_row, "Browse…", lambda: browse())
    browse_btn.pack(side="left", padx=(8, 0))
    hint_var = tk.StringVar()
    tk.Label(folder_inner, textvariable=hint_var, bg=CARD, fg=MUTED,
             font=("Segoe UI", 8), justify="left", anchor="w",
             wraplength=660).pack(anchor="w", pady=(8, 0))

    # Setup progress card
    steps_card = tk.Frame(content, bg=CARD, highlightbackground=BORDER,
                          highlightthickness=1)
    steps_card.pack(fill="x", pady=(12, 0))
    steps_inner = tk.Frame(steps_card, bg=CARD)
    steps_inner.pack(fill="x", padx=16, pady=14)
    tk.Label(steps_inner, text="SETUP PROGRESS", bg=CARD, fg=MUTED,
             font=("Segoe UI", 8, "bold")).pack(anchor="w")
    steps_grid = tk.Frame(steps_inner, bg=CARD)
    steps_grid.pack(fill="x", pady=(8, 0))
    dots: list = []
    step_labels: list = []
    for i, label in enumerate(STEPS):
        dot = StepDot(steps_grid)
        dot.grid(row=i, column=0, sticky="w", pady=1)
        text = tk.Label(steps_grid, text=label, bg=CARD, fg=MUTED,
                        font=("Segoe UI", 9), anchor="w")
        text.grid(row=i, column=1, sticky="w", padx=(10, 0), pady=1)
        dots.append(dot)
        step_labels.append(text)

    # Progress + status
    prog_wrap = tk.Frame(content, bg=BG)
    prog_wrap.pack(fill="x", pady=(14, 0))
    bar = GlowBar(prog_wrap, height=10)
    bar.pack(fill="x")
    status_row = tk.Frame(prog_wrap, bg=BG)
    status_row.pack(fill="x", pady=(8, 0))
    spinner = Spinner(status_row)
    spinner.pack(side="left")
    status_var = tk.StringVar(value="Ready to install.")
    tk.Label(status_row, textvariable=status_var, bg=BG, fg=MUTED,
             font=("Segoe UI", 9)).pack(side="left", padx=(8, 0))

    # Collapsible log
    log_frame = tk.Frame(content, bg=BG)
    log_text = scrolledtext.ScrolledText(
        log_frame, height=9, font=("Consolas", 8), bg="#081120", fg="#c7d2e0",
        insertbackground="#c7d2e0", relief="flat", wrap="word",
        highlightthickness=1, highlightbackground=BORDER,
    )
    log_text.pack(fill="both", expand=True, pady=(10, 0))
    log_text.configure(state="disabled")

    # Footer
    footer = tk.Frame(root, bg=BG)
    footer.pack(fill="x", padx=24, pady=14)

    # ---- behaviour -------------------------------------------------------
    def append_log(text: str) -> None:
        log_text.configure(state="normal")
        log_text.insert("end", text + "\n")
        log_text.see("end")
        log_text.configure(state="disabled")

    def log(text: str) -> None:
        messages.put(("log", str(text)))

    def status(text: str) -> None:
        messages.put(("status", str(text)))

    def progress(value: float) -> None:
        messages.put(("progress", float(value)))

    def step(index: int) -> None:
        messages.put(("step", int(index)))

    def set_inputs_enabled(enabled: bool) -> None:
        value = "normal" if enabled else "disabled"
        path_entry.configure(state=value)
        browse_btn.configure(state=value)

    def browse() -> None:
        """Native Windows folder picker."""
        if state["busy"]:
            return
        current = normalize_install_dir(install_dir.get())
        start = current if current.exists() else current.parent
        if not start.exists():
            start = Path.home()
        chosen = filedialog.askdirectory(
            parent=root,
            title="Choose where to install TallyBridge",
            initialdir=str(start),
            mustexist=False,
        )
        if chosen:
            install_dir.set(str(Path(chosen)))

    def open_folder() -> None:
        target = normalize_install_dir(install_dir.get())
        if not target.exists():
            messagebox.showinfo(APP_NAME, "That folder does not exist yet.")
            return
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Could not open the folder.\n\n{exc}")

    def apply_step(index: int) -> None:
        current_step[0] = index
        for i, (dot, label) in enumerate(zip(dots, step_labels)):
            if i < index:
                dot.set("done")
                label.configure(fg=MUTED)
            elif i == index:
                dot.set("active")
                label.configure(fg=TEXT)
            else:
                dot.set("pending")
                label.configure(fg=MUTED)

    def reset_steps() -> None:
        current_step[0] = None
        for dot, label in zip(dots, step_labels):
            dot.set("pending")
            label.configure(fg=MUTED)

    def launch_installed() -> None:
        base = normalize_install_dir(install_dir.get())
        venv_python = base / "engine" / "venv" / "Scripts" / "python.exe"
        pythonw = venv_python.with_name("pythonw.exe")
        if pythonw.exists():
            target, flags = pythonw, 0x08000000  # CREATE_NO_WINDOW
        else:
            target, flags = venv_python, 0x00000010  # CREATE_NEW_CONSOLE
        launcher = base / "installer" / "launcher.py"
        try:
            subprocess.Popen([str(target), str(launcher)], cwd=str(base), creationflags=flags)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Could not start TallyBridge automatically.\n\n{exc}")

    def confirm_retry(title: str, message: str) -> bool:
        """Ask the user (on the UI thread) whether to retry a failed download.

        The installer runs in a background thread, so the dialog is scheduled
        with ``after`` and this thread waits for the answer.
        """
        answer = {"retry": False}
        finished = threading.Event()

        def ask() -> None:
            try:
                answer["retry"] = bool(messagebox.askretrycancel(title, message, parent=root))
            finally:
                finished.set()

        root.after(0, ask)
        finished.wait()
        return answer["retry"]

    def worker() -> None:
        try:
            install(Path(install_dir.get()), log, progress, status,
                    allow_github=allow_github, step=step, confirm_retry=confirm_retry)
        except FriendlyError as exc:
            messages.put(("error", (exc.title, exc.message, exc.details)))
        except Exception as exc:  # noqa: BLE001
            messages.put((
                "error",
                (
                    "Unexpected problem",
                    "Something went wrong during setup. Please try again.",
                    f"{type(exc).__name__}: {exc}",
                ),
            ))
        else:
            messages.put(("done", None))

    def start() -> None:
        if state["busy"] or state["done"]:
            return
        state["busy"] = True
        updating = is_installed(normalize_install_dir(install_dir.get()))
        primary_btn.configure(state="disabled", text="Updating…" if updating else "Installing…")
        set_inputs_enabled(False)
        log_text.configure(state="normal")
        log_text.delete("1.0", "end")
        log_text.configure(state="disabled")
        reset_steps()
        shown_progress[0] = 0.0
        target_progress[0] = 0.0
        bar.set(0.0, active=True)
        spinner.start()
        status_var.set("Starting…")
        threading.Thread(target=worker, daemon=True).start()

    def wait_and_close() -> None:
        """Wait for TallyBridge to come up, then ask the GUI to close."""
        for _ in range(360):  # up to ~3 minutes
            if server_is_up():
                messages.put(("opened", None))
                return
            time.sleep(0.5)
        messages.put((
            "status",
            "TallyBridge is taking longer than expected to open.\n"
            "You can close this window and use the Desktop shortcut.",
        ))

    def poll() -> None:
        try:
            while True:
                kind, payload = messages.get_nowait()
                if kind == "log":
                    append_log(payload)
                elif kind == "status":
                    status_var.set(payload)
                elif kind == "progress":
                    target_progress[0] = payload
                elif kind == "step":
                    apply_step(payload)
                elif kind == "done":
                    state["busy"] = False
                    state["done"] = True
                    target_progress[0] = 100.0
                    apply_step(len(STEPS))
                    bar.set(100.0, active=False)
                    spinner.stop()
                    primary_btn.configure(state="normal", text="Finish",
                                          command=root.destroy)
                    open_folder_btn.configure(state="normal")
                    set_inputs_enabled(False)
                    status_var.set("Opening TallyBridge…")
                    append_log("Installation complete. Opening TallyBridge...")
                    # Start the app, then close this window once it has opened
                    # (the browser opens on its own).
                    launch_installed()
                    threading.Thread(target=wait_and_close, daemon=True).start()
                elif kind == "opened":
                    root.destroy()
                    return
                elif kind == "error":
                    state["busy"] = False
                    bar.set(shown_progress[0], active=False)
                    spinner.stop()
                    set_inputs_enabled(True)
                    primary_btn.configure(state="normal")
                    refresh_mode()
                    title, message, details = payload
                    if details:
                        append_log(details)
                    status_var.set("Setup failed")
                    messagebox.showerror(title, message)
        except queue.Empty:
            pass
        root.after(80, poll)

    def animate() -> None:
        """Single 30 fps loop: eases the bar, shimmers and pulses the active step."""
        shown = shown_progress[0]
        target = target_progress[0]
        if abs(target - shown) < 0.3:
            shown = target
        else:
            shown += (target - shown) * 0.16
        shown_progress[0] = shown
        bar.set(shown)
        bar.tick()
        spinner.tick()
        index = current_step[0]
        if state["busy"] and index is not None:
            pulse = 0.5 + 0.5 * math.sin(clock[0] / 6.0)
            dots[index].render(pulse)
        clock[0] += 1
        root.after(33, animate)

    def refresh_mode(*_args) -> None:
        """Switch the whole window between Install and Update wording."""
        exists = is_installed(normalize_install_dir(install_dir.get()))
        if not state["busy"] and not state["done"]:
            primary_btn.configure(text="Update" if exists else "Install")
        if exists:
            hint_var.set(
                "TallyBridge is already installed here. Running setup updates it to the "
                "latest version and keeps your database, settings and uploads."
            )
            subtitle_var.set("Updates the existing TallyBridge at this location.")
        else:
            hint_var.set(
                "TallyBridge will be installed into this folder for your user account — "
                "no administrator rights needed."
            )
            subtitle_var.set("Installs the TallyBridge web app and adds a desktop shortcut.")
        if not state["busy"] and not state["done"]:
            status_var.set("Ready to update." if exists else "Ready to install.")

    # ---- footer buttons --------------------------------------------------
    details_open = [False]

    def toggle_details() -> None:
        if details_open[0]:
            log_frame.pack_forget()
            details_btn.configure(text="Show details  ▸")
        else:
            log_frame.pack(fill="both", expand=True, pady=(12, 0))
            details_btn.configure(text="Hide details  ▾")
        details_open[0] = not details_open[0]

    details_btn = make_button(footer, "Show details  ▸", toggle_details, kind="ghost")
    details_btn.pack(side="left")
    open_folder_btn = make_button(footer, "Open folder", open_folder)
    open_folder_btn.pack(side="left", padx=(8, 0))
    open_folder_btn.configure(state="disabled")

    primary_btn = make_button(footer, "Install", start, kind="primary")
    primary_btn.pack(side="right")
    make_button(footer, "Close", root.destroy).pack(side="right", padx=(0, 8))

    install_dir.trace_add("write", refresh_mode)
    refresh_mode()

    # Centre on screen.
    root.update_idletasks()
    w, h = 780, 640
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 3)
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.minsize(720, 600)

    root.bind("<Return>", lambda _e: start())
    root.bind("<Escape>", lambda _e: root.destroy())

    root.after(80, poll)
    root.after(33, animate)
    root.mainloop()


def main() -> int:
    install_dir = default_install_dir()
    argv = sys.argv[1:]
    allow_github = not ("--offline" in argv or "--no-github" in argv)
    if "--dir" in argv:
        try:
            install_dir = Path(argv[argv.index("--dir") + 1]).expanduser()
        except IndexError:
            pass

    build_gui(install_dir, allow_github=allow_github)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
