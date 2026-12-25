#!/usr/bin/env python3
"""Docker sandbox helpers for Java JProxy v3.4.7 vs jproxy-rs 0.1.3 parity."""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
BASE_DB = os.path.join(ROOT, "fixtures", "base-jproxy.db")
JAVA_CFG = os.path.join(WORK, "tpl-java-cfg")
JAVA_IMAGE = os.environ.get("JAVA_IMAGE", "luckypuppy514/jproxy:v3.4.7")
RUST_IMAGE = os.environ.get("RUST_IMAGE", "ghcr.io/inscripoem/jproxy-rs:0.1.3")
MOCK_LOCAL = "http://127.0.0.1:18080"
MOCK_INTERNAL = "http://parity-mock:18080"
NETWORK = "jproxy-parity"
MOCK_CONTAINER = "parity-mock"
JAVA_BASE = "http://127.0.0.1:18117"
RUST_BASE = "http://127.0.0.1:19117"
JAVA_CONTAINER = "parity-java"
RUST_CONTAINER = "parity-rust"
ADMIN_USER = "jproxy"
ADMIN_PWD_MD5 = hashlib.md5(b"jproxy@2023").hexdigest().upper()

FAR_FUTURE_CRON = "0 0 0 1 1 ?"


def sh(args, check=True):
    result = subprocess.run(args, text=True, capture_output=True)
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(args)}\n{result.stderr}"
        )
    return result.stdout


def http(method, url, body=None, headers=None, timeout=30, raw=False):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        elif isinstance(body, str):
            data = body.encode("utf-8")
        else:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
            resp_headers = {k: v for k, v in response.headers.items()}
            status = response.status
    except urllib.error.HTTPError as error:
        payload = error.read()
        resp_headers = {k: v for k, v in error.headers.items()}
        status = error.code
    if raw:
        return status, resp_headers, payload
    return status, resp_headers, payload.decode("utf-8", errors="replace")


def mock_reset():
    http("POST", MOCK_LOCAL + "/__reset", b"")


def mock_clear():
    http("POST", MOCK_LOCAL + "/__clear", b"")


def mock_log():
    _, _, text = http("GET", MOCK_LOCAL + "/__log")
    return json.loads(text)["requests"]


def mock_state():
    _, _, text = http("GET", MOCK_LOCAL + "/__state")
    return json.loads(text)


def rules_url():
    return MOCK_LOCAL + "/rules"


DEFAULT_OVERRIDES = {
    "sonarrUrl": (MOCK_INTERNAL + "/sonarr", 1),
    "sonarrApikey": ("synthetic-sonarr-key", 1),
    "sonarrLanguage1": ("zh-CN", 1),
    "sonarrLanguage2": ("zh-TW", 1),
    "radarrUrl": (MOCK_INTERNAL + "/radarr", 1),
    "radarrApikey": ("synthetic-radarr-key", 1),
    "jackettUrl": (MOCK_INTERNAL + "/jackett", 1),
    "prowlarrUrl": (MOCK_INTERNAL + "/prowlarr", 1),
    "tmdbUrl": (MOCK_INTERNAL + "/tmdb", 1),
    "tmdbApikey": ("synthetic-tmdb-key", 1),
    "ruleSyncAuthors": ("ALL", 1),
    "qbittorrentUrl": ("", 0),
    "qbittorrentUsername": ("", 0),
    "qbittorrentPassword": ("", 0),
    "transmissionUrl": ("", 0),
    "transmissionUsername": ("", 0),
    "transmissionPassword": ("", 0),
}

DOWNLOADER_OVERRIDES = {
    "qbittorrentUrl": (MOCK_INTERNAL + "/qb", 1),
    "qbittorrentUsername": ("qbuser", 1),
    "qbittorrentPassword": ("qbpass", 1),
    "transmissionUrl": (MOCK_INTERNAL + "/transmission/rpc", 1),
    "transmissionUsername": ("truser", 1),
    "transmissionPassword": ("trpass", 1),
}


def seed_db(path, overrides=None, base_overrides=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(BASE_DB, path)
    merged = {}
    if base_overrides:
        merged.update(DEFAULT_OVERRIDES)
    if overrides:
        merged.update(overrides)
    conn = sqlite3.connect(path)
    try:
        for key, (value, status) in merged.items():
            updated = conn.execute(
                'UPDATE system_config SET value=?, valid_status=? WHERE "key"=?',
                (value, status, key),
            ).rowcount
            if updated == 0:
                raise RuntimeError(f"missing system_config key: {key}")
        conn.commit()
    finally:
        conn.close()


def clear_dir(path):
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)


def ensure_dirs():
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(JAVA_CFG, exist_ok=True)


def java_env(env_extra, suppress_schedules=True):
    env = {
        "PUID": "1000",
        "PGID": "100",
        "TZ": "Asia/Shanghai",
        "JAVA_OPTS": "-Xms128m -Xmx512m",
        "LOGIN_ENABLED": "true",
        "RULE_LOCATION": MOCK_INTERNAL + "/rules",
        "RULE_LOCATION_BACKUP": MOCK_INTERNAL + "/rules",
    }
    if suppress_schedules:
        for key in (
            "TIME_SONARR_TITLE_SYNC",
            "TIME_SONARR_RULE_SYNC",
            "TIME_RADARR_TITLE_SYNC",
            "TIME_RADARR_RULE_SYNC",
            "TIME_SONARR_RENAME",
            "TIME_RADARR_RENAME",
            "TIME_DOWNLOADER_LOGIN",
        ):
            env[key] = FAR_FUTURE_CRON
    env.update(env_extra or {})
    return env


def rust_env(env_extra):
    env = {
        "TZ": "Asia/Shanghai",
        "DATABASE_PATH": "/data/jproxy.db",
        "LISTEN_ADDR": "0.0.0.0:8117",
        "CONTROL_SOCKET": "/tmp/jproxy/control.sock",
        "ADMIN_UI_DIR": "/app/admin_dist",
        "SYNC_ENABLED": "true",
        "LOGIN_ENABLED": "true",
        "RUST_LOG": "jproxy_rs=info,tower_http=info",
        "RULE_LOCATION": MOCK_INTERNAL + "/rules",
        "RULE_LOCATION_BACKUP": MOCK_INTERNAL + "/rules",
    }
    env.update(env_extra or {})
    return env


def stop_container(name):
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def ensure_network():
    result = subprocess.run(
        ["docker", "network", "inspect", NETWORK], capture_output=True
    )
    if result.returncode != 0:
        sh(["docker", "network", "create", NETWORK])


def start_mock():
    ensure_network()
    stop_container(MOCK_CONTAINER)
    sh([
        "docker", "run", "-d", "--name", MOCK_CONTAINER,
        "--network", NETWORK,
        "-p", "127.0.0.1:18080:18080",
        "-v", f"{ROOT}:/sandbox:ro",
        "-w", "/sandbox",
        "python:3.12-alpine",
        "python3", "/sandbox/mock_server.py", "--host", "0.0.0.0", "--port", "18080",
    ])
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            status, _, _ = http("GET", MOCK_LOCAL + "/__log", timeout=1)
            if status == 200:
                return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("mock container did not start")


def start_java(db_dir, env_extra=None, suppress_schedules=True, name=JAVA_CONTAINER):
    ensure_dirs()
    db_dir = os.path.abspath(db_dir)
    stop_container(name)
    cmd = [
        "docker", "run", "-d", "--name", name,
        "--network", NETWORK,
        "-p", "127.0.0.1:18117:8117",
        "-v", f"{db_dir}:/app/database:rw",
        "-v", f"{JAVA_CFG}:/app/config:rw",
    ]
    for key, value in java_env(env_extra, suppress_schedules).items():
        cmd += ["-e", f"{key}={value}"]
    cmd.append(JAVA_IMAGE)
    sh(cmd)


def start_rust(db_dir, env_extra=None, name=RUST_CONTAINER):
    ensure_dirs()
    db_dir = os.path.abspath(db_dir)
    stop_container(name)
    cmd = [
        "docker", "run", "-d", "--name", name,
        "--user", "1000:100",
        "--network", NETWORK,
        "-p", "127.0.0.1:19117:8117",
        "-v", f"{db_dir}:/data:rw",
    ]
    if os.environ.get("RUST_NEEDS_NIX") == "1":
        cmd += ["-v", "/nix/store:/nix/store:ro"]
    for key, value in rust_env(env_extra).items():
        cmd += ["-e", f"{key}={value}"]
    cmd.append(RUST_IMAGE)
    sh(cmd)


def wait_ready(base, timeout=90):
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            status, _, _ = http(
                "GET", base + "/api/system/user/isLoginEnabled", timeout=2
            )
            if status == 200:
                return True
            last = f"status {status}"
        except Exception as error:  # connection refused while booting
            last = str(error)
        time.sleep(0.5)
    raise RuntimeError(f"service at {base} not ready: {last}")


def login(base):
    status, _, text = http(
        "POST",
        base + "/api/system/user/login",
        {"username": ADMIN_USER, "password": ADMIN_PWD_MD5},
    )
    if status != 200:
        raise RuntimeError(f"login at {base} failed: {status} {text}")
    return text.strip()


def auth_headers(token, extra=None):
    headers = {"Authorization": token}
    if extra:
        headers.update(extra)
    return headers


def reset_services(java_db_dir, rust_db_dir, overrides=None, downloader=False,
                   java_env_extra=None, rust_env_extra=None, suppress_java=True):
    """Seed fresh copies of the base DB and start both services."""
    merged = {}
    if downloader:
        merged.update(DOWNLOADER_OVERRIDES)
    if overrides:
        merged.update(overrides)
    for directory in (java_db_dir, rust_db_dir):
        directory = os.path.abspath(directory)
        clear_dir(directory)
        seed_db(os.path.join(directory, "jproxy.db"), merged)
    mock_reset()
    start_java(java_db_dir, java_env_extra, suppress_java)
    start_rust(rust_db_dir, rust_env_extra)
    wait_ready(JAVA_BASE)
    wait_ready(RUST_BASE)


def stop_services():
    stop_container(JAVA_CONTAINER)
    stop_container(RUST_CONTAINER)


def db_snapshot(db_path, tables=None):
    """Return {table: [row dicts]} for application tables, ordered deterministically."""
    if tables is None:
        tables = [
            "system_config",
            "system_user",
            "sonarr_title",
            "radarr_title",
            "tmdb_title",
            "sonarr_rule",
            "radarr_rule",
            "sonarr_example",
            "radarr_example",
        ]
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        result = {}
        for table in tables:
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            result[table] = [dict(row) for row in rows]
        return result
    finally:
        conn.close()


def container_logs(name):
    return subprocess.run(
        ["docker", "logs", name], text=True, capture_output=True
    ).stdout + subprocess.run(
        ["docker", "logs", name], text=True, capture_output=True
    ).stderr
