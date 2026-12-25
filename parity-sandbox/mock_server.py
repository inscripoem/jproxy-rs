#!/usr/bin/env python3
"""Deterministic HTTP mock for the Java/Rust JProxy parity sandbox.

Serves synthetic Sonarr, Radarr, Prowlarr, Jackett, TMDB, qBittorrent,
Transmission and rule-source endpoints from files in ``fixtures/``. Every
request is recorded and exposed through control endpoints so two proxies can
be compared by the upstream calls they make.

Control endpoints (not compared):
  POST /__reset   reset request log and downloader state from fixtures
  POST /__clear   clear only the request log
  GET  /__log     {"requests": [...]}
  GET  /__state   {"qb": ..., "transmission": ...}
"""

import argparse
import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

SONARR_KEY = "synthetic-sonarr-key"
RADARR_KEY = "synthetic-radarr-key"
TMDB_KEY = "synthetic-tmdb-key"
QB_USER = "qbuser"
QB_PASS = "qbpass"
QB_COOKIE = "SID=mock-session"
TR_USER = "truser"
TR_PASS = "trpass"
TR_SESSION = "mock-session-id"

ROOT = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(ROOT, "fixtures")


def load_fixture(name, default=None):
    path = os.path.join(FIXTURES, name)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError:
        return default


def load_torznab_text(name):
    path = os.path.join(FIXTURES, "torznab", name)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:torznab="http://torznab.com/schemas/2015/feed">
  <channel><title>Fixture Indexer</title></channel>
</rss>
"""


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self.qb = {}
        self.transmission = {}
        self.reset()

    def reset(self):
        with self.lock:
            self.requests = []
            self.qb = load_fixture("qb_state.json", {"torrents": {}})
            self.transmission = load_fixture(
                "transmission_state.json", {"torrents": {}}
            )


STATE = State()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "jproxy-parity-mock/1"

    def log_message(self, fmt, *args):  # silence stderr noise
        pass

    # ---- low level helpers -------------------------------------------------

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def _record(self, body, parsed):
        entry = {
            "method": self.command,
            "path": parsed.path,
            "query_raw": parsed.query,
            "query": {
                key: values if len(values) > 1 else values[0]
                for key, values in parse_qs(parsed.query, keep_blank_values=True).items()
            },
            "time": round(time.time(), 3),
        }
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        text = body.decode("utf-8", errors="replace")
        if content_type == "application/x-www-form-urlencoded":
            entry["form"] = {
                key: values if len(values) > 1 else values[0]
                for key, values in parse_qs(text, keep_blank_values=True).items()
            }
        elif content_type == "application/json":
            try:
                entry["json"] = json.loads(text) if text else None
            except json.JSONDecodeError:
                entry["body"] = text
        elif text:
            entry["body"] = text
        with STATE.lock:
            STATE.requests.append(entry)

    def _send(self, status, body=b"", content_type="application/json", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, value, status=200, headers=None):
        self._send(
            status,
            json.dumps(value, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            headers,
        )

    # ---- dispatch ----------------------------------------------------------

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()

    def do_PUT(self):
        self._dispatch()

    def do_DELETE(self):
        self._dispatch()

    def _dispatch(self):
        parsed = urlsplit(self.path)
        path = entry_path = unquote(parsed.path)
        body = self._read_body()

        if path.startswith("/__"):
            return self._control(path, body)

        self._record(body, parsed)

        if path.startswith("/rules/"):
            return self._rules(path)
        if path.startswith("/sonarr/"):
            return self._arr("sonarr", path, parsed, body)
        if path.startswith("/radarr/"):
            return self._arr("radarr", path, parsed, body)
        if path.startswith("/prowlarr/"):
            return self._torznab(path, parsed)
        if path.startswith("/jackett/"):
            return self._torznab(path, parsed)
        if path.startswith("/tmdb/"):
            return self._tmdb(path, parsed)
        if path.startswith("/qb/"):
            return self._qb(path, parsed, body)
        if path == "/transmission/rpc" or path.startswith("/transmission"):
            return self._transmission(path, body)
        if path in ("/prowlarr", "/jackett", "/qb"):
            return self._send(200, "ok", "text/plain")
        return self._send(404, "not found", "text/plain")

    # ---- control -----------------------------------------------------------

    def _control(self, path, body):
        if path == "/__reset":
            STATE.reset()
            return self._json({"reset": True})
        if path == "/__clear":
            with STATE.lock:
                STATE.requests = []
            return self._json({"cleared": True})
        if path == "/__log":
            with STATE.lock:
                return self._json({"requests": list(STATE.requests)})
        if path == "/__state":
            with STATE.lock:
                return self._json({"qb": STATE.qb, "transmission": STATE.transmission})
        return self._json({"error": "unknown control"}, status=404)

    # ---- rule source -------------------------------------------------------

    def _rules(self, path):
        name = path[len("/rules/"):]
        if "/" in name or ".." in name:
            return self._send(404, "not found", "text/plain")
        file_path = os.path.join(FIXTURES, "rules", name)
        if not os.path.isfile(file_path):
            return self._send(404, "not found", "text/plain")
        with open(file_path, "rb") as handle:
            data = handle.read()
        return self._send(200, data, "application/json; charset=utf-8")

    # ---- Sonarr / Radarr ---------------------------------------------------

    def _arr(self, kind, path, parsed, body):
        query = parse_qs(parsed.query, keep_blank_values=True)
        api_key = (query.get("apikey") or [""])[0]
        expected = SONARR_KEY if kind == "sonarr" else RADARR_KEY
        prefix = "/" + kind

        if path == prefix:
            return self._send(200, kind, "text/plain")

        if path == prefix + "/api/v3/health":
            if api_key != expected:
                return self._json({"message": "Unauthorized"}, status=401)
            return self._json([])

        if path in (prefix + "/api/v3/series", prefix + "/api/v3/movie"):
            if api_key != expected:
                return self._json({"message": "Unauthorized"}, status=401)
            name = "sonarr_series.json" if kind == "sonarr" else "radarr_movies.json"
            return self._json(load_fixture(name, []))

        if path == prefix + "/api/v3/history/since":
            if api_key != expected:
                return self._json({"message": "Unauthorized"}, status=401)
            name = "sonarr_history.json" if kind == "sonarr" else "radarr_history.json"
            return self._json(load_fixture(name, []))

        return self._send(404, "not found", "text/plain")

    # ---- Torznab (Prowlarr / Jackett) ----------

    def _torznab(self, path, parsed):
        query = parse_qs(parsed.query, keep_blank_values=True)
        search = (query.get("q") or [""])[0]
        t = (query.get("t") or [""])[0]
        if t == "caps":
            body = load_torznab_text("empty.xml")
        elif search in ("成龙历险记",):
            body = load_torznab_text("jackie_zhcn.xml")
        elif search in ("成龍小子", "成龍歷險記"):
            body = load_torznab_text("jackie_zhtw.xml")
        elif search in ("The Fifth Element", "The Fifth Element 1997", "流浪地球", "流浪地球 2"):
            body = load_torznab_text("format_radarr_items.xml")
        elif "Kill la Kill" in search or "Kill la Kill 05" in search:
            body = load_torznab_text("format_sonarr_items.xml")
        else:
            body = load_torznab_text("empty.xml")
        return self._send(200, body, "application/xml; charset=utf-8")

    # ---- TMDB --------------------------------------------------------------

    def _tmdb(self, path, parsed):
        query = parse_qs(parsed.query, keep_blank_values=True)
        api_key = (query.get("api_key") or [""])[0]
        if api_key != TMDB_KEY:
            return self._json(
                {"status_message": "Invalid API key: You must be granted a valid key."},
                status=401,
            )
        fixture = load_fixture("tmdb.json", {})
        if path == "/tmdb/3/movie/550":
            return self._json(fixture.get("movie_550", {"id": 550, "title": "Fight Club"}))
        if path.startswith("/tmdb/3/find/"):
            tvdb_id = path[len("/tmdb/3/find/"):]
            language = (query.get("language") or [""])[0]
            names = fixture.get("find", {}).get(tvdb_id, {})
            entry = names.get(language)
            results = [
                {"id": entry["id"], "name": entry["name"]}
            ] if entry else []
            return self._json({"tv_results": results})
        return self._send(404, "not found", "text/plain")

    # ---- qBittorrent -------------------------------------------------------

    def _form(self, body):
        return {
            key: values if len(values) > 1 else values[0]
            for key, values in parse_qs(
                body.decode("utf-8", errors="replace"), keep_blank_values=True
            ).items()
        }

    def _qb_authed(self):
        cookie = self.headers.get("Cookie") or ""
        return QB_COOKIE in cookie

    def _qb(self, path, parsed, body):
        if path == "/qb":
            return self._send(200, "<html>qBittorrent</html>", "text/html")
        if path == "/qb/api/v2/auth/login":
            form = self._form(body)
            if (
                form.get("username") == QB_USER
                and form.get("password") == QB_PASS
            ):
                return self._send(
                    200,
                    "Ok.",
                    "text/plain; charset=utf-8",
                    {"Set-Cookie": QB_COOKIE + "; Path=/"},
                )
            return self._send(403, "Fails.", "text/plain; charset=utf-8")
        if not self._qb_authed():
            return self._send(403, "Forbidden", "text/plain")

        if path == "/qb/api/v2/torrents/files":
            hash_value = (parse_qs(parsed.query).get("hash") or [""])[0]
            with STATE.lock:
                torrent = STATE.qb.get("torrents", {}).get(hash_value)
                files = list(torrent.get("files", [])) if torrent else []
            return self._json([{"name": name} for name in files])

        if path == "/qb/api/v2/torrents/rename":
            form = self._form(body)
            hash_value = form.get("hash", "")
            name = form.get("name", "")
            with STATE.lock:
                torrent = STATE.qb.setdefault("torrents", {}).setdefault(
                    hash_value, {"name": "", "files": []}
                )
                torrent["name"] = name
            return self._send(200, "Ok.", "text/plain")

        if path == "/qb/api/v2/torrents/renameFile":
            form = self._form(body)
            hash_value = form.get("hash", "")
            old_path = form.get("oldPath", "")
            new_path = form.get("newPath", "")
            with STATE.lock:
                torrent = STATE.qb.setdefault("torrents", {}).setdefault(
                    hash_value, {"name": "", "files": []}
                )
                files = torrent.setdefault("files", [])
                if old_path in files:
                    files[files.index(old_path)] = new_path
            return self._send(200, "Ok.", "text/plain")

        return self._send(404, "not found", "text/plain")

    # ---- Transmission ------------------------------------------------------

    def _transmission(self, path, body):
        if path != "/transmission/rpc":
            # checkUrl probe: any HTTP status is valid
            return self._send(405, "method not allowed", "text/plain")

        auth = self.headers.get("Authorization") or ""
        expected = "Basic " + base64.b64encode(
            (TR_USER + ":" + TR_PASS).encode()
        ).decode()
        if auth != expected:
            return self._send(401, "unauthorized", "text/plain")

        if (self.headers.get("X-Transmission-Session-Id") or "") != TR_SESSION:
            return self._send(
                409,
                "<h1>409 Conflict</h1>",
                "text/html",
                {"X-Transmission-Session-Id": TR_SESSION},
            )

        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except json.JSONDecodeError:
            return self._json({"result": "bad request", "arguments": {}}, status=400)

        method = payload.get("method")
        arguments = payload.get("arguments") or {}

        if method == "session-get":
            return self._json(
                {"result": "success", "arguments": {"version": "4.0.6"}}
            )

        if method == "torrent-get":
            ids = arguments.get("ids")
            if isinstance(ids, list):
                ids = ids[0] if ids else ""
            with STATE.lock:
                torrents = STATE.transmission.get("torrents", {})
                entry = torrents.get(str(ids))
                result = [{"name": entry["name"]}] if entry else []
            return self._json(
                {"result": "success", "arguments": {"torrents": result}}
            )

        if method == "torrent-rename-path":
            ids = str(arguments.get("ids", ""))
            old_name = arguments.get("path", "")
            new_name = arguments.get("name", "")
            with STATE.lock:
                torrent = STATE.transmission.setdefault("torrents", {}).get(ids)
                if torrent is not None:
                    torrent["name"] = new_name
            return self._json({"result": "success", "arguments": {}})

        return self._json({"result": "unsupported", "arguments": {}})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=18080)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"mock listening on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
