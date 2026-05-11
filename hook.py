#!/usr/bin/env python3
from __future__ import annotations
"""
Claude Code hook client for GameZone.
Called with "start", "done", "permission", or "resume" as argv[1].

Tab lifecycle:
  - On "start": check suspension, then POST /api/start, then launch a
    detached 3-second delayed opener.  The opener only opens/focuses the
    browser if Claude is still in "working" state at t+3s, so very short
    responses and fast auto-approved tools never open the browser.
  - On "done": POST immediately — no browser interaction (in-tab overlay is sufficient).
  - On "permission" / "resume": POST silently — no browser interaction.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

PORT     = 8777
BASE_URL = f"http://127.0.0.1:{PORT}"
SERVER_PY = Path(__file__).parent / "server.py"

# Bypass HTTP_PROXY env var set by Claude Code for localhost requests.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({"no": "127.0.0.1"}))

_DETACH_KWARGS: dict = (
    {"start_new_session": True}
    if os.name != "nt"
    else {"creationflags": subprocess.DETACHED_PROCESS}
)


def _health() -> dict | None:
    try:
        with _OPENER.open(f"{BASE_URL}/api/health", timeout=1) as r:
            return json.loads(r.read())
    except Exception:
        return None


def _post(path: str) -> None:
    req = urllib.request.Request(f"{BASE_URL}{path}", data=b"", method="POST")
    with _OPENER.open(req, timeout=3):
        pass


def _focus_existing_tab() -> None:
    try:
        result = subprocess.run(
            ["xdotool", "search", "--name", "GameZone"],
            capture_output=True, text=True, timeout=2,
        )
        if result.returncode == 0 and result.stdout.strip():
            wid = result.stdout.strip().split("\n")[0]
            subprocess.run(["xdotool", "windowactivate", "--sync", wid], timeout=2)
    except Exception:
        pass


def _start_server() -> None:
    subprocess.Popen(
        [sys.executable, str(SERVER_PY)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **_DETACH_KWARGS,
    )


def _launch_delayed_opener() -> None:
    subprocess.Popen(
        [sys.executable, str(Path(__file__)), "--delayed-open"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **_DETACH_KWARGS,
    )


def _do_delayed_open() -> None:
    time.sleep(3)
    health = _health()
    if not health or health.get("state") != "working" or health.get("suspended"):
        return
    if health.get("tab_alive"):
        _focus_existing_tab()
    else:
        import webbrowser
        webbrowser.open(BASE_URL)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--delayed-open":
        _do_delayed_open()
        return

    action = sys.argv[1] if len(sys.argv) > 1 else "start"
    health = _health()

    if action == "start":
        if health is None:
            _start_server()
            for _ in range(30):
                time.sleep(0.1)
                health = _health()
                if health:
                    break

        if health and health.get("suspended"):
            return

        try:
            _post("/api/start")
        except Exception:
            pass
        _launch_delayed_opener()

    elif action == "done":
        if health is None:
            return
        try:
            _post("/api/done")
        except Exception:
            pass

    else:
        # "permission" and "resume": notify server silently, no browser interaction
        if health is None:
            return
        try:
            _post(f"/api/{action}")
        except Exception:
            pass


if __name__ == "__main__":
    main()
