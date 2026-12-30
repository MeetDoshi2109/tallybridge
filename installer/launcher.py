"""
TallyBridge launcher.

This is what the desktop / Start Menu shortcut runs. It starts the local
TallyBridge web server and opens it in the default browser.

It is launched through ``pythonw.exe``, so it runs quietly in the background
with no console window. If anything goes wrong it writes a log file next to the
installation and shows a friendly message box.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

HOST = os.environ.get("TALLYBRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("TALLYBRIDGE_PORT", "8765"))
BASE_URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{BASE_URL}/api/v1/health"


def app_root() -> Path:
    """<install>/installer/launcher.py -> <install>"""
    return Path(__file__).resolve().parent.parent


def engine_dir() -> Path:
    return app_root() / "engine"


def log_path() -> Path:
    return app_root() / "tallybridge.log"


def has_console() -> bool:
    return sys.stdout is not None and sys.stderr is not None


def redirect_output_to_log() -> None:
    """Under pythonw there is no console, so send output to a log file."""
    if has_console():
        return
    try:
        stream = open(log_path(), "a", encoding="utf-8", buffering=1)
        sys.stdout = stream
        sys.stderr = stream
    except Exception:
        pass


def show_error(title: str, message: str) -> None:
    """Report a fatal problem the best way we can (console or message box)."""
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {title}: {message}\n")
            fh.write(traceback.format_exc())
    except Exception:
        pass

    if has_console():
        print(f"\n{title}\n\n{message}\n")
        try:
            input("Press Enter to close...")
        except Exception:
            pass
        return

    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        pass


def is_running(timeout: float = 0.8) -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def open_when_ready() -> None:
    # Give the server up to ~2 minutes to come up before opening the browser.
    for _ in range(240):
        if is_running():
            break
        time.sleep(0.5)
    try:
        webbrowser.open(BASE_URL)
    except Exception:
        pass


def main() -> int:
    redirect_output_to_log()

    print("=" * 62)
    print("   TallyBridge  -  Accounting Automation")
    print("=" * 62)

    if is_running():
        print(f"\nTallyBridge is already running at {BASE_URL}")
        print("Opening it in your browser...")
        webbrowser.open(BASE_URL)
        return 0

    engine = engine_dir()
    if not (engine / "app" / "main.py").exists():
        show_error(
            "TallyBridge could not start",
            "Some of the TallyBridge application files are missing.\n\n"
            "Please run the TallyBridge installer again.",
        )
        return 1

    os.chdir(engine)
    sys.path.insert(0, str(engine))

    threading.Thread(target=open_when_ready, daemon=True).start()

    print(f"\nStarting the server at {BASE_URL}")
    print("Your browser will open automatically in a few seconds.\n")

    try:
        import uvicorn
    except Exception:
        show_error(
            "TallyBridge could not start",
            "TallyBridge's libraries are missing or incomplete.\n\n"
            "Please run the TallyBridge installer again.",
        )
        return 1

    try:
        uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="info")
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        show_error(
            "TallyBridge could not start",
            "The server could not start because the network port is already in use.\n\n"
            f"Details: {exc}",
        )
        return 1
    except Exception as exc:  # noqa: BLE001
        show_error("TallyBridge stopped unexpectedly", str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
