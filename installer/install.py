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


def download_latest_source(log) -> Path | None:
    """
    Download the newest commit of the repository and return the extracted root.

    Uses GitHub's archive endpoint, so ``git`` does not need to be installed.
    Returns ``None`` (rather than raising) when the download or the archive
    contents are not usable, so the caller can fall back to the bundled code.
    """
    owner, name = _repo_parts()
    url = f"https://codeload.github.com/{owner}/{name}/tar.gz/refs/heads/{REPO_BRANCH}"
    log(f"Downloading the latest version from GitHub ({REPO_BRANCH})...")
    log(f"$ GET {url}")

    tmp = Path(tempfile.mkdtemp(prefix="tallybridge-src-"))
    archive = tmp / "source.tar.gz"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}-Setup"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(archive, "wb") as fh:
            shutil.copyfileobj(resp, fh)
        dest = tmp / "extracted"
        dest.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "r:gz") as tar:
            _safe_extract(tar, dest)
    except Exception as exc:  # noqa: BLE001
        log(f"Could not download the latest version: {exc}")
        shutil.rmtree(tmp, ignore_errors=True)
        return None

    roots = [p for p in dest.iterdir() if p.is_dir()]
    root = roots[0] if roots else None
    if root is None or not (root / "engine" / "app" / "main.py").exists():
        log("The downloaded package did not look like a TallyBridge release.")
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    return root


def resolve_code_source(bundled: Path, log, allow_github: bool) -> Path:
    """Pick where the application code comes from: GitHub latest, else bundled."""
    if allow_github:
        fetched = download_latest_source(log)
        if fetched is not None:
            log("Using the latest code from GitHub.")
            return fetched
        log("Falling back to the version bundled with this installer.")
    else:
        log("Using the version bundled with this installer.")
    return bundled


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


# --------------------------------------------------------------------------- install steps

def install(install_dir: Path, log, progress, status, allow_github: bool = True,
            step=None) -> None:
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
    code_src = resolve_code_source(bundled, log, allow_github)

    status("Copying application files...")
    mark(2)
    progress(20)
    log(f"{'Updating' if updating else 'Installing'} into: {install_dir}")
    if updating:
        log("Your database, settings and uploaded files are kept.")

    engine_dst = install_dir / "engine"
    copy_tree(code_src / "engine", engine_dst, log)

    # The built web frontend is not stored in the repository, so it always comes
    # from this installer's own build (produced from the same commit).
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
    from tkinter import ttk, messagebox, scrolledtext

    root = tk.Tk()
    root.title(f"{APP_NAME} Setup")
    root.geometry("720x540")
    root.minsize(640, 480)

    messages: "queue.Queue[tuple]" = queue.Queue()
    state = {"busy": False}
    install_dir = tk.StringVar(value=str(initial_dir))

    # Header
    header = tk.Frame(root, bg="#0b1120")
    header.pack(fill="x")
    tk.Label(
        header, text=f"{APP_NAME} Setup", bg="#0b1120", fg="white",
        font=("Segoe UI", 16, "bold"),
    ).pack(anchor="w", padx=18, pady=(16, 0))
    subtitle_var = tk.StringVar()
    tk.Label(
        header, textvariable=subtitle_var,
        bg="#0b1120", fg="#94a3b8", font=("Segoe UI", 9),
    ).pack(anchor="w", padx=18, pady=(2, 16))

    body = tk.Frame(root, bg="#f5f7fb")
    body.pack(fill="both", expand=True)

    # Install location
    path_row = tk.Frame(body, bg="#f5f7fb")
    path_row.pack(fill="x", padx=18, pady=(14, 6))
    tk.Label(path_row, text="Install location:", bg="#f5f7fb", font=("Segoe UI", 9)).pack(side="left")
    tk.Entry(path_row, textvariable=install_dir, font=("Segoe UI", 9)).pack(
        side="left", fill="x", expand=True, padx=(8, 0)
    )

    # Progress
    progress_bar = ttk.Progressbar(body, mode="determinate", maximum=100)
    progress_bar.pack(fill="x", padx=18, pady=(6, 4))

    status_var = tk.StringVar(value="Ready to install.")
    tk.Label(body, textvariable=status_var, bg="#f5f7fb", fg="#475569",
             font=("Segoe UI", 9)).pack(anchor="w", padx=18)

    # Log
    log_text = scrolledtext.ScrolledText(
        body, height=14, font=("Consolas", 8), bg="#0f172a", fg="#cbd5e1",
        insertbackground="#cbd5e1", relief="flat", wrap="word",
    )
    log_text.pack(fill="both", expand=True, padx=18, pady=(8, 12))
    log_text.configure(state="disabled")

    # Footer
    footer = tk.Frame(body, bg="#f5f7fb")
    footer.pack(fill="x", padx=18, pady=(0, 16))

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
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not start TallyBridge automatically.\n\n{exc}")

    def worker() -> None:
        try:
            install(Path(install_dir.get()), log, progress, status, allow_github=allow_github)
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

    install_button: ttk.Button | None = None

    def start() -> None:
        if state["busy"]:
            return
        state["busy"] = True
        assert install_button is not None
        install_button.configure(state="disabled")
        path_entry_state("disabled")
        log_text.configure(state="normal")
        log_text.delete("1.0", "end")
        log_text.configure(state="disabled")
        progress_bar["value"] = 0
        status_var.set("Starting...")
        threading.Thread(target=worker, daemon=True).start()

    def path_entry_state(value: str) -> None:
        for child in path_row.winfo_children():
            if isinstance(child, tk.Entry):
                child.configure(state=value)

    def wait_and_close() -> None:
        """Wait for TallyBridge to come up, then ask the GUI to close."""
        # Give the server up to ~3 minutes to start answering.
        for _ in range(360):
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
                    progress_bar["value"] = payload
                elif kind == "done":
                    state["busy"] = False
                    progress_bar["value"] = 100
                    status_var.set("Opening TallyBridge…")
                    append_log("Installation complete. Opening TallyBridge...")
                    # Start the app, then close this window automatically once
                    # the software has opened (the browser opens on its own).
                    launch_installed()
                    threading.Thread(target=wait_and_close, daemon=True).start()
                elif kind == "opened":
                    # The software has opened -- close the setup window itself.
                    root.destroy()
                    return
                elif kind == "error":
                    state["busy"] = False
                    assert install_button is not None
                    install_button.configure(state="normal")
                    path_entry_state("normal")
                    title, message, details = payload
                    if details:
                        append_log(details)
                    status_var.set("Setup failed")
                    messagebox.showerror(title, message)
        except queue.Empty:
            pass
        root.after(80, poll)

    install_button = ttk.Button(footer, text="Install", command=start)
    install_button.pack(side="right")
    ttk.Button(footer, text="Close", command=root.destroy).pack(side="right", padx=(0, 8))

    def refresh_mode(*_args) -> None:
        """Switch the whole window between Install and Update wording."""
        exists = is_installed(normalize_install_dir(install_dir.get()))
        install_button.configure(text="Update" if exists else "Install")
        subtitle_var.set(
            "Updates the existing TallyBridge at this location to the latest version."
            if exists else
            "Installs the local TallyBridge web app and adds a desktop shortcut."
        )
        if not state["busy"]:
            status_var.set("Ready to update." if exists else "Ready to install.")

    install_dir.trace_add("write", refresh_mode)
    refresh_mode()

    root.after(80, poll)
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
