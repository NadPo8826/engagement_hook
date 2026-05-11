#!/usr/bin/env python3
from __future__ import annotations
"""
GameZone engagement server.
States: idle | working | done | permission
Settings persisted to settings.json.
"""
import json
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PORT      = 8777
BASE_DIR  = Path(__file__).parent
INDEX_PATH = BASE_DIR / "index.html"
GAMES_DIR  = BASE_DIR / "games"
SETTINGS_FILE  = BASE_DIR / "settings.json"
SCORES_FILE    = BASE_DIR / "scores.json"

DEFAULT_SETTINGS: dict = {
    "fixed_game":     "",    # "" = random, game name = fixed
    "suspended_until": None, # ISO timestamp string or null
    "online_games":   True,  # include online URLs in rotation
}

TAB_ALIVE_TTL   = 8.0
DONE_TTL        = 8.0
PERMISSION_TTL  = 60.0  # auto-reset permission state after 60s if not resolved

# ── Persistent settings ────────────────────────────────────
_slock    = threading.Lock()
_settings: dict = {**DEFAULT_SETTINGS}

def _load_settings() -> None:
    global _settings
    if SETTINGS_FILE.exists():
        try:
            _settings = {**DEFAULT_SETTINGS, **json.loads(SETTINGS_FILE.read_text())}
            return
        except Exception:
            pass
    _settings = dict(DEFAULT_SETTINGS)

def _save_settings() -> None:
    SETTINGS_FILE.write_text(json.dumps(_settings, indent=2))

def _is_suspended() -> bool:
    with _slock:
        until = _settings.get("suspended_until")
    if not until:
        return False
    try:
        return datetime.fromisoformat(until) > datetime.now()
    except Exception:
        return False

_load_settings()

# ── Scores (persisted to scores.json) ─────────────────────
_sclock   = threading.Lock()
_scores: dict = {}

def _load_scores() -> None:
    global _scores
    if SCORES_FILE.exists():
        try:
            data = json.loads(SCORES_FILE.read_text())
            if isinstance(data, dict):
                _scores = data
                return
        except Exception:
            pass
    _scores = {}
    _save_scores()  # create a valid empty file if missing or corrupt

def _save_scores() -> None:
    SCORES_FILE.write_text(json.dumps(_scores, indent=2))

_load_scores()

# ── Runtime state ──────────────────────────────────────────
_state:         str   = "idle"
_lock                 = threading.Lock()
_timer: threading.Timer | None = None
_last_ping:     float = 0.0
_working_start: float = 0.0
MIN_WORKING_SECS      = 3.0


def _reset_to_idle() -> None:
    global _state
    with _lock:
        _state = "idle"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass

    def _json(self, code: int, data: dict) -> None:
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, content: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send_html(INDEX_PATH.read_bytes())
        elif self.path.startswith("/games/"):
            name     = self.path[7:]
            filepath = (GAMES_DIR / name).resolve()
            if filepath.parent == GAMES_DIR.resolve() and filepath.suffix == ".html" and filepath.exists():
                self._send_html(filepath.read_bytes())
            else:
                self._json(404, {"error": "not found"})
        elif self.path == "/api/health":
            with _lock:
                tab_alive = (time.time() - _last_ping) < TAB_ALIVE_TTL
                state     = _state
            self._json(200, {
                "ok": True,
                "tab_alive": tab_alive,
                "state": state,
                "suspended": _is_suspended(),
            })
        elif self.path == "/api/state":
            with _lock:
                state = _state
            self._json(200, {"state": state})
        elif self.path == "/api/settings":
            with _slock:
                s = dict(_settings)
            self._json(200, s)
        elif self.path.startswith("/api/scores"):
            game = (parse_qs(urlparse(self.path).query).get("game") or [None])[0]
            with _sclock:
                data = {"entries": list(_scores.get(game, []))} if game else dict(_scores)
            self._json(200, data)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        global _state, _timer, _last_ping, _working_start

        if self.path == "/api/ping":
            with _lock:
                _last_ping = time.time()
            self._json(200, {"ok": True})

        elif self.path == "/api/start":
            if not _is_suspended():
                with _lock:
                    if _state != "working":
                        _working_start = time.time()
                    _state = "working"
                    if _timer:
                        _timer.cancel()
                        _timer = None
            self._json(200, {"ok": True})

        elif self.path == "/api/done":
            if not _is_suspended():
                with _lock:
                    elapsed = time.time() - _working_start
                    if elapsed < MIN_WORKING_SECS:
                        _state = "idle"
                        if _timer:
                            _timer.cancel()
                            _timer = None
                    else:
                        _state = "done"
                        if _timer:
                            _timer.cancel()
                        _timer = threading.Timer(DONE_TTL, _reset_to_idle)
                        _timer.daemon = True
                        _timer.start()
            self._json(200, {"ok": True})

        elif self.path == "/api/permission":
            if not _is_suspended():
                with _lock:
                    _state = "permission"
                    if _timer:
                        _timer.cancel()
                    _timer = threading.Timer(PERMISSION_TTL, _reset_to_idle)
                    _timer.daemon = True
                    _timer.start()
            self._json(200, {"ok": True})

        elif self.path == "/api/resume":
            if not _is_suspended():
                with _lock:
                    if _state == "permission":
                        _state = "working"
                        if _timer:
                            _timer.cancel()
                            _timer = None
            self._json(200, {"ok": True})

        elif self.path == "/api/settings":
            body = self._read_body()
            with _slock:
                _settings.update(body)
                _save_settings()
            self._json(200, {"ok": True})

        elif self.path == "/api/scores":
            body  = self._read_body()
            game  = body.get("game", "")
            val   = body.get("score")
            date  = body.get("date", "")
            if game and val is not None:
                lower = game.startswith("minesweeper")
                entry: dict = {"score": val, "date": date}
                with _sclock:
                    lst = list(_scores.get(game, []))
                    lst.append(entry)
                    lst.sort(key=lambda x: x["score"], reverse=not lower)
                    lst = lst[:5]
                    try:
                        rank: int | None = lst.index(entry) + 1
                    except ValueError:
                        rank = None
                    _scores[game] = lst
                    _save_scores()
                self._json(200, {"entries": lst, "rank": rank})
            else:
                self._json(400, {"error": "missing game or score"})

        else:
            self._json(404, {"error": "not found"})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    server.serve_forever()
