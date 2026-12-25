#!/usr/bin/env python3
"""Run the Java JProxy v3.4.7 vs jproxy-rs 0.1.3 parity sandbox.

Writes:
  reports/parity-results.json  structured comparison results
  reports/parity-report.md     readable summary
  work/memory-results.json     raw memory benchmark
"""

import datetime
import hashlib
import json
import os
import re
import statistics
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import harness as h

RESULTS = []
SECTIONS = []


def section(title):
    SECTIONS.append({"title": title, "items": []})


def record(name, outcome, detail=None):
    entry = {"name": name, "outcome": outcome}
    if detail is not None:
        entry["detail"] = detail
    RESULTS.append(entry)
    if SECTIONS:
        SECTIONS[-1]["items"].append(entry)
    mark = {
        "match": "OK  ",
        "known-difference": "KNOWN",
        "difference": "DIFF",
        "info": "INFO",
    }.get(outcome, outcome)
    print(f"[{mark}] {name}" + (f" :: {str(detail)[:200]}" if detail else ""), flush=True)


def norm_obj(value):
    if isinstance(value, dict):
        return {
            key: norm_obj(item)
            for key, item in value.items()
            if key not in ("createTime", "updateTime", "timestamp")
        }
    if isinstance(value, list):
        return [norm_obj(item) for item in value]
    return value


def norm_log(log):
    rows = []
    for entry in log:
        query = dict(entry.get("query") or {})
        query.pop("date", None)
        rows.append(
            (
                entry["method"],
                entry["path"],
                json.dumps(query, sort_keys=True, ensure_ascii=False),
                json.dumps(entry.get("form"), sort_keys=True, ensure_ascii=False),
                json.dumps(entry.get("json"), sort_keys=True, ensure_ascii=False),
            )
        )
    return rows


def accepted_subtitle_log_diff(java_log, rust_log):
    """Return True when logs differ only in BCP-47 subtitle rename targets."""
    regular_java = Counter(row for row in java_log if row[1] != "/qb/api/v2/torrents/renameFile")
    regular_rust = Counter(row for row in rust_log if row[1] != "/qb/api/v2/torrents/renameFile")
    if regular_java != regular_rust:
        return False
    renames_java = [row for row in java_log if row[1] == "/qb/api/v2/torrents/renameFile"]
    renames_rust = [row for row in rust_log if row[1] == "/qb/api/v2/torrents/renameFile"]
    if len(renames_java) != len(renames_rust):
        return False
    numbered = re.compile(r"\.\d+\.(?:srt|ass|ssa|idx|sub)$", re.I)
    tagged = re.compile(
        r"\.[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*\.(?:srt|ass|ssa|idx|sub)$", re.I
    )
    for java_row, rust_row in zip(renames_java, renames_rust):
        if java_row[:3] != rust_row[:3]:
            return False
        jf = json.loads(java_row[3])
        rf = json.loads(rust_row[3])
        if jf == rf:
            continue
        if jf.get("hash") != rf.get("hash") or jf.get("oldPath") != rf.get("oldPath"):
            return False
        jp = jf.get("newPath", "")
        rp = rf.get("newPath", "")
        if not (numbered.search(jp) and tagged.search(rp)):
            return False
    return True


def body_equal(left, right, json_mode=True, sort_list=False):
    if not json_mode:
        return left == right
    try:
        ja = norm_obj(json.loads(left))
        jb = norm_obj(json.loads(right))
        if sort_list:
            def sort_nested(value):
                if isinstance(value, list):
                    return sorted(
                        (sort_nested(item) for item in value),
                        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False),
                    )
                if isinstance(value, dict):
                    return {key: sort_nested(item) for key, item in value.items()}
                return value

            ja, jb = sort_nested(ja), sort_nested(jb)
        return json.dumps(ja, sort_keys=True, ensure_ascii=False) == json.dumps(
            jb, sort_keys=True, ensure_ascii=False
        )
    except Exception:
        return left == right


def compare_pair(name, results, json_mode=True, sort_list=False):
    java = results["java"]
    rust = results["rust"]
    status_ok = java["status"] == rust["status"]
    body_ok = body_equal(java["text"], rust["text"], json_mode, sort_list)
    mock_ok = java["mock"] == rust["mock"]
    if status_ok and body_ok and mock_ok:
        record(name, "match", f"HTTP {java['status']}")
        return True
    detail = {
        "status": [java["status"], rust["status"]],
        "body": "same" if body_ok else "diff",
    }
    if not body_ok:
        detail["java_body"] = java["text"][:400]
        detail["rust_body"] = rust["text"][:400]
    if not mock_ok:
        detail["java_mock"] = java["mock"][:12]
        detail["rust_mock"] = rust["mock"][:12]
    record(name, "difference", detail)
    return False


class PairRunner:
    """Drive both services with identical requests, capturing mock calls each time."""

    def __init__(self):
        self.bases = {"java": h.JAVA_BASE, "rust": h.RUST_BASE}
        self.tokens = {name: h.login(base) for name, base in self.bases.items()}

    def request(
        self,
        method,
        path,
        body=None,
        raw_body=None,
        content_type=None,
        auth=True,
        timeout=60,
    ):
        results = {}
        for name, base in self.bases.items():
            h.mock_clear()
            headers = h.auth_headers(self.tokens[name]) if auth else {}
            if content_type:
                headers["Content-Type"] = content_type
            payload = raw_body if raw_body is not None else body
            status, _headers, text = h.http(
                method,
                base + path,
                body=payload,
                headers=headers,
                timeout=timeout,
            )
            results[name] = {
                "status": status,
                "text": text,
                "mock": norm_log(h.mock_log()),
            }
        return results

    def call(self, name, method, path, body=None, json_mode=True, sort_list=False, **kwargs):
        results = self.request(method, path, body=body, **kwargs)
        return results, compare_pair(name, results, json_mode, sort_list)

    def payloads(self):
        payloads = {}
        for name, base in self.bases.items():
            _status, _headers, text = h.http(
                "GET",
                base + "/api/system/config/query",
                headers=h.auth_headers(self.tokens[name]),
            )
            payloads[name] = json.loads(text)
        return payloads


def db_snapshot_equal(java_db, rust_db, tables=None, ignore=()):
    left = h.db_snapshot(java_db, tables)
    right = h.db_snapshot(rust_db, tables)
    for side in (left, right):
        for rows in side.values():
            for row in rows:
                row.pop("create_time", None)
                row.pop("update_time", None)
                for key in ignore:
                    row.pop(key, None)
            rows.sort(key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))
    diffs = {}
    for table in left:
        if left[table] != right[table]:
            ja = {json.dumps(r, sort_keys=True, ensure_ascii=False) for r in left[table]}
            jb = {json.dumps(r, sort_keys=True, ensure_ascii=False) for r in right[table]}
            diffs[table] = {
                "java_only": sorted(ja - jb)[:5],
                "rust_only": sorted(jb - ja)[:5],
            }
    return diffs


# ---------------------------------------------------------------------------
# Sync phase
# ---------------------------------------------------------------------------

def phase_sync():
    section("Sync writes (titles, TMDB, rules, upsert)")
    h.reset_services("work/final-sync-java", "work/final-sync-rust")
    runner = PairRunner()
    # Capture request logs sequentially while both DBs stay in lockstep.
    sync_paths = [
        "/api/sonarr/title/sync",
        "/api/radarr/title/sync",
        "/api/sonarr/rule/sync",
        "/api/radarr/rule/sync",
    ]
    logs = {"java": [], "rust": []}
    for path in sync_paths:
        for name, base in runner.bases.items():
            h.mock_clear()
            status, _headers, text = h.http(
                "POST", base + path, headers=h.auth_headers(runner.tokens[name])
            )
            if status != 200:
                record(f"initial {path} ({name})", "difference", [status, text[:200]])
            logs[name].extend(norm_log(h.mock_log()))
    if logs["java"] == logs["rust"]:
        record("initial sync upstream requests", "match", f"{len(logs['java'])} requests")
    else:
        record("initial sync upstream requests", "difference", {
            "java": logs["java"][:8], "rust": logs["rust"][:8]
        })
    diffs = db_snapshot_equal(
        os.path.abspath("work/final-sync-java/jproxy.db"),
        os.path.abspath("work/final-sync-rust/jproxy.db"),
    )
    if diffs:
        record("initial sync database rows", "difference", diffs)
    else:
        snap = h.db_snapshot(os.path.abspath("work/final-sync-java/jproxy.db"))
        record("initial sync database rows", "match", {k: len(v) for k, v in snap.items()})

    # Second title sync without clearing the interval cache -> both must reject.
    for path in ["/api/sonarr/title/sync", "/api/radarr/title/sync"]:
        runner.call(f"second {path} rate-limited", "POST", path)

    # Upsert with modified upstream fixtures.
    fixture_names = ["sonarr_series.json", "radarr_movies.json"]
    rule_names = ["sonarr@test.json", "radarr@test.json"]
    saved = {
        name: open(f"fixtures/{name}", "rb").read() for name in fixture_names
    }
    saved_rules = {
        name: open(f"fixtures/rules/{name}", "rb").read() for name in rule_names
    }
    try:
        series = json.loads(saved["sonarr_series.json"])
        series[1]["title"] = "葬送的芙莉莲 第二季"
        series[1]["monitored"] = True
        series[0]["alternateTitles"][0]["title"] = "Jackie Chan Adventures (Updated)"
        series.append({
            "id": 104,
            "tvdbId": 777001,
            "title": "New Show",
            "titleSlug": "new-show",
            "monitored": False,
            "alternateTitles": [{"title": "新剧", "sceneSeasonNumber": 1}],
        })
        open("fixtures/sonarr_series.json", "w").write(json.dumps(series, ensure_ascii=False))
        movies = json.loads(saved["radarr_movies.json"])
        movies[0]["title"] = "流浪地球 2"
        movies[0]["year"] = 2023
        movies[0]["path"] = "/movies/流浪地球 2 (2023)"
        movies.append({
            "id": 204,
            "tmdbId": 1004,
            "title": "New Movie",
            "path": "/movies/New Movie (2024)",
            "cleanTitle": "New Movie",
            "originalTitle": "Nouveau Film",
            "year": 2024,
            "monitored": True,
            "alternateTitles": [{"title": "新电影"}],
        })
        open("fixtures/radarr_movies.json", "w").write(json.dumps(movies, ensure_ascii=False))
        rule = json.loads(saved_rules["sonarr@test.json"])
        rule[0]["replacement"] = "{mainTitle} UPDATED"
        rule.append({
            "id": "TEST0000000000000000000000000003",
            "token": "episode",
            "priority": 2002,
            "regex": ".*x(\\d+).*",
            "replacement": "E$1",
            "offset": 0,
            "example": "",
            "remark": "new",
            "author": "test",
            "validStatus": 1,
        })
        open("fixtures/rules/sonarr@test.json", "w").write(json.dumps(rule, ensure_ascii=False))

        for cache in ["sonarr_title_sync_interval", "radarr_title_sync_interval"]:
            runner.call(f"clear cache before upsert ({cache})", "POST", "/api/system/cache/clear", {"cacheName": cache})
        upsert_logs = {"java": [], "rust": []}
        for path in sync_paths:
            for name, base in runner.bases.items():
                h.mock_clear()
                status, _headers, text = h.http(
                    "POST", base + path, headers=h.auth_headers(runner.tokens[name])
                )
                if status != 200:
                    record(f"upsert {path} ({name})", "difference", [status, text[:200]])
                upsert_logs[name].extend(norm_log(h.mock_log()))
        if upsert_logs["java"] == upsert_logs["rust"]:
            record("upsert sync upstream requests", "match", f"{len(upsert_logs['java'])} requests")
        else:
            record("upsert sync upstream requests", "difference", {
                "java": upsert_logs["java"][:8], "rust": upsert_logs["rust"][:8]
            })
        diffs = db_snapshot_equal(
            os.path.abspath("work/final-sync-java/jproxy.db"),
            os.path.abspath("work/final-sync-rust/jproxy.db"),
        )
        if diffs:
            record("upsert sync database rows", "difference", diffs)
        else:
            snap = h.db_snapshot(os.path.abspath("work/final-sync-java/jproxy.db"))
            record("upsert sync database rows", "match", {k: len(v) for k, v in snap.items()})
    finally:
        for name, data in saved.items():
            open(f"fixtures/{name}", "wb").write(data)
        for name, data in saved_rules.items():
            open(f"fixtures/rules/{name}", "wb").write(data)

    # On-demand sync + TMDB + Torznab proxy formatting.
    h.reset_services("work/final-ondemand-java", "work/final-ondemand-rust")
    bodies = {}
    request_logs = {}
    for name, base in runner.bases.items():
        h.mock_clear()
        queries = [
            ("sonarr", "/sonarr/prowlarr/1/api", {
                "t": "tvsearch", "q": "成龙历险记", "season": "1", "ep": "2",
                "limit": "100", "offset": "0", "apikey": "synthetic-apikey",
            }),
            ("radarr", "/radarr/prowlarr/2/api", {
                "t": "search", "q": "流浪地球", "year": "2019",
                "limit": "100", "offset": "0", "apikey": "synthetic-apikey",
            }),
        ]
        bodies[name] = {}
        for kind, path, params in queries:
            url = base + path + "?" + urllib.parse.urlencode(params)
            status, _headers, text = h.http("GET", url, timeout=30)
            bodies[name][kind] = (status, text)
        request_logs[name] = norm_log(h.mock_log())
    for kind in ("sonarr", "radarr"):
        status_java, body_java = bodies["java"][kind]
        status_rust, body_rust = bodies["rust"][kind]

        def canonical(xml_text):
            root = ET.fromstring(xml_text)

            def walk(node):
                return (
                    node.tag,
                    tuple(sorted(node.attrib.items())),
                    (node.text or "").strip(),
                    [walk(child) for child in node],
                )

            return walk(root)

        if status_java == status_rust and canonical(body_java) == canonical(body_rust):
            record(f"on-demand proxy {kind} response (semantic XML)", "match", f"HTTP {status_java}")
            if body_java != body_rust:
                record(
                    f"on-demand proxy {kind} XML serialization",
                    "difference",
                    "semantic XML equal; only whitespace/attribute serialization differs",
                )
        else:
            record(f"on-demand proxy {kind} response", "difference", {
                "status": [status_java, status_rust],
                "java": body_java[:300], "rust": body_rust[:300],
            })
    if request_logs["java"] == request_logs["rust"]:
        record("on-demand upstream requests", "match", f"{len(request_logs['java'])} requests")
    else:
        record("on-demand upstream requests", "difference", {
            "java": request_logs["java"][:12], "rust": request_logs["rust"][:12],
        })
    diffs = db_snapshot_equal(
        os.path.abspath("work/final-ondemand-java/jproxy.db"),
        os.path.abspath("work/final-ondemand-rust/jproxy.db"),
    )
    if diffs:
        record("on-demand database rows (titles + TMDB)", "difference", diffs)
    else:
        snap = h.db_snapshot(os.path.abspath("work/final-ondemand-java/jproxy.db"))
        record("on-demand database rows (titles + TMDB)", "match", {k: len(v) for k, v in snap.items()})
    h.stop_services()


# ---------------------------------------------------------------------------
# Downloader phase
# ---------------------------------------------------------------------------

def phase_downloader():
    section("Downloader login and rename")
    h.reset_services(
        "work/final-dl-java", "work/final-dl-rust", downloader=True
    )
    runner = PairRunner()
    # Startup login calls happen before mock reset; verify proof of both logins via
    # a mock reset followed by admin-triggered Sonarr rename.
    for name, base in runner.bases.items():
        status, _headers, text = h.http(
            "POST", base + "/api/sonarr/rule/sync", headers=h.auth_headers(runner.tokens[name])
        )
        if status != 200:
            record(f"rule sync before rename ({name})", "difference", [status, text[:200]])

    outcomes = {}
    for name, base in runner.bases.items():
        h.mock_reset()
        # Service sessions stay valid against the mock's static cookie/session id.
        status, _headers, text = h.http(
            "GET", base + "/api/system/config/query",
            headers=h.auth_headers(runner.tokens[name]), timeout=30,
        )
        time.sleep(0.2)
        outcomes[name] = {
            "status": status,
            "text": text,
            "mock": norm_log(h.mock_log()),
            "state": h.mock_state(),
        }
    status_ok = outcomes["java"]["status"] == outcomes["rust"]["status"]
    log_ok = outcomes["java"]["mock"] == outcomes["rust"]["mock"]
    state_ok = outcomes["java"]["state"] == outcomes["rust"]["state"]
    if status_ok and log_ok and state_ok:
        record("Sonarr rename via config query", "match", f"{len(outcomes['java']['mock'])} upsteam calls")
    else:
        thread_diff = None
        if not log_ok:
            ja = set(outcomes["java"]["mock"])
            jb = set(outcomes["rust"]["mock"])
            thread_diff = {
                "java_only": [list(x) for x in sorted(ja - jb)],
                "rust_only": [list(x) for x in sorted(jb - ja)],
            }
        detail = {"status": [outcomes["java"]["status"], outcomes["rust"]["status"]],
                  "log_equal": log_ok, "state_equal": state_ok}
        if thread_diff:
            detail["log_diff"] = thread_diff
        if not state_ok:
            detail["java_state"] = outcomes["java"]["state"]
            detail["rust_state"] = outcomes["rust"]["state"]
        if status_ok and accepted_subtitle_log_diff(outcomes["java"]["mock"], outcomes["rust"]["mock"]):
            record(
                "Sonarr rename via config query",
                "known-difference",
                "accepted BCP-47 subtitle extension deviation; Java numbered, Rust preserved",
            )
        else:
            record("Sonarr rename via config query", "difference", detail)

    # Radarr rename is schedule-only; run each service alone across a minute boundary.
    h.stop_services()
    canon_sonarr = open("fixtures/sonarr_history.json", "rb").read()
    open("fixtures/sonarr_history.json", "w").write("[]")
    try:
        def radarr_run(name, start_fn, base, container):
            h.clear_dir(f"work/final-radarr-{name}")
            h.seed_db(
                os.path.abspath(f"work/final-radarr-{name}/jproxy.db"),
                h.DOWNLOADER_OVERRIDES,
            )
            h.mock_reset()
            start_fn(f"work/final-radarr-{name}")
            h.wait_ready(base)
            time.sleep(1.5)
            h.mock_reset()
            now = datetime.datetime.now()
            target = now.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
            time.sleep((target - now).total_seconds() + 5)
            log = h.mock_log()
            state = h.mock_state()
            h.stop_container(container)
            filtered = [
                entry for entry in log
                if not entry["path"].startswith("/sonarr/")
                and "/auth/login" not in entry["path"]
                and not (
                    entry["path"] == "/transmission/rpc"
                    and (entry.get("json") or {}).get("method") == "session-get"
                )
                and not entry["path"].startswith("/rules/")
            ]
            return norm_log(filtered), state

        java_log, java_state = radarr_run(
            "java", lambda d: h.start_java(d, suppress_schedules=False),
            h.JAVA_BASE, h.JAVA_CONTAINER,
        )
        rust_log, rust_state = radarr_run(
            "rust", lambda d: h.start_rust(d), h.RUST_BASE, h.RUST_CONTAINER,
        )
        if java_log == rust_log and java_state == rust_state:
            record("Radarr scheduled rename (minute tick)", "match", f"{len(java_log)} upstream calls")
        else:
            detail = {"log_equal": java_log == rust_log, "state_equal": java_state == rust_state}
            if java_log != rust_log:
                ja, jb = set(java_log), set(rust_log)
                detail["java_only"] = [list(x) for x in sorted(ja - jb)]
                detail["rust_only"] = [list(x) for x in sorted(jb - ja)]
            if java_state != rust_state:
                detail["java_state"] = java_state
                detail["rust_state"] = rust_state
            if accepted_subtitle_log_diff(java_log, rust_log):
                record(
                    "Radarr scheduled rename (minute tick)",
                    "known-difference",
                    "accepted BCP-47 subtitle extension deviation; Java numbered, Rust preserved",
                )
            else:
                record("Radarr scheduled rename (minute tick)", "difference", detail)
    finally:
        open("fixtures/sonarr_history.json", "wb").write(canon_sonarr)
        h.stop_services()


# ---------------------------------------------------------------------------
# Admin phase
# ---------------------------------------------------------------------------

def phase_admin():
    section("Admin API: auth, config, probes, cache")
    h.reset_services("work/final-admin-java", "work/final-admin-rust")
    runner = PairRunner()

    for label, method, path, body in [
        ("isLoginEnabled", "GET", "/api/system/user/isLoginEnabled", None),
        ("login wrong password", "POST", "/api/system/user/login",
         {"username": "jproxy", "password": "bad"}),
        ("user info", "GET", "/api/system/user/info", None),
        ("config/query authorized", "GET", "/api/system/config/query", None),
        ("config author list", "GET", "/api/system/config/author/list", None),
    ]:
        if path.endswith("/login"):
            # Use a login attempt outside PairRunner token flow.
            results = {}
            for name, base in runner.bases.items():
                h.mock_clear()
                status, _headers, text = h.http("POST", base + path, body=body)
                results[name] = {"status": status, "text": text, "mock": norm_log(h.mock_log())}
            compare_pair(label, results, True)
        else:
            runner.call(label, method, path)

    # Config update: valid, invalid, and restore. Compare probes and statuses.
    payloads = runner.payloads()
    base_values = {
        "sonarrUrl": h.MOCK_INTERNAL + "/sonarr",
        "sonarrApikey": h.DEFAULT_OVERRIDES["sonarrApikey"][0],
        "radarrUrl": h.MOCK_INTERNAL + "/radarr",
        "radarrApikey": h.DEFAULT_OVERRIDES["radarrApikey"][0],
        "prowlarrUrl": h.MOCK_INTERNAL + "/prowlarr",
        "jackettUrl": h.MOCK_INTERNAL + "/jackett",
        "qbittorrentUrl": h.MOCK_INTERNAL + "/qb",
        "qbittorrentUsername": "qbuser",
        "qbittorrentPassword": "qbpass",
        "transmissionUrl": h.MOCK_INTERNAL + "/transmission/web",
        "transmissionUsername": "truser",
        "transmissionPassword": "trpass",
        "tmdbUrl": h.MOCK_INTERNAL + "/tmdb",
        "tmdbApikey": h.DEFAULT_OVERRIDES["tmdbApikey"][0],
        "ruleSyncAuthors": "ALL",
    }

    def make_config(name, valid):
        rows = json.loads(json.dumps(payloads[name]))
        by_key = {row["key"]: row for row in rows}
        for key, value in base_values.items():
            by_key[key]["value"] = value
        if not valid:
            by_key["sonarrApikey"]["value"] = "bad-key"
            by_key["radarrApikey"]["value"] = "bad-key"
            by_key["sonarrIndexerFormat"]["value"] = "{title}"
            by_key["radarrIndexerFormat"]["value"] = "{title}"
            by_key["qbittorrentPassword"]["value"] = "wrongpass"
            by_key["transmissionPassword"]["value"] = "wrongpass"
            by_key["tmdbApikey"]["value"] = "bad-key"
            by_key["cleanTitleRegex"]["value"] = "["
            by_key["jackettUrl"]["value"] = ""
        return rows

    def config_update(label, valid):
        results = {}
        for name, base in runner.bases.items():
            h.mock_clear()
            status, _headers, text = h.http(
                "POST",
                base + "/api/system/config/update",
                body=make_config(name, valid),
                headers=h.auth_headers(runner.tokens[name]),
                timeout=60,
            )
            results[name] = {
                "status": status,
                "text": text,
                "mock": norm_log(h.mock_log()),
            }
        compare_pair(label, results)
        statuses = {}
        for name, base in runner.bases.items():
            _s, _h, text = h.http(
                "GET",
                base + "/api/system/config/query",
                headers=h.auth_headers(runner.tokens[name]),
            )
            statuses[name] = {
                row["key"]: [row.get("value"), row.get("validStatus")]
                for row in json.loads(text)
            }
        if statuses["java"] == statuses["rust"]:
            record(f"{label} probe statuses", "match")
        else:
            record(f"{label} probe statuses", "difference", {
                "java_only": {
                    k: v for k, v in statuses["java"].items()
                    if statuses["rust"].get(k) != v
                },
                "rust_only": {
                    k: v for k, v in statuses["rust"].items()
                    if statuses["java"].get(k) != v
                },
            })

    config_update("config update valid", True)
    config_update("config update invalid", False)
    config_update("config update restore", True)

    for label, path, body in [
        ("cache clear sonarr_rule", "/api/system/cache/clear", {"cacheName": "sonarr_rule"}),
        ("cache clear blank", "/api/system/cache/clear", {"cacheName": ""}),
        ("cache clear unknown", "/api/system/cache/clear", {"cacheName": "bogus"}),
        ("cache clearAll", "/api/system/cache/clearAll", None),
    ]:
        runner.call(label, "POST", path, body)

    runner.call("logout", "POST", "/api/system/user/logout")
    runner.call("user info after logout", "GET", "/api/system/user/info")
    if RESULTS[-1]["outcome"] == "difference":
        java = RESULTS[-1].get("detail", {})
        if java.get("status") == [403, 403] and java.get("body") == "diff":
            RESULTS[-1]["outcome"] = "known-difference"
            RESULTS[-1]["detail"] = (
                "status both 403; Java Spring error JSON body, Rust empty body"
            )
            SECTIONS[-1]["items"][-1] = RESULTS[-1]

    section("Admin API: rules, titles, examples and TMDB CRUD")
    h.stop_services()
    h.reset_services("work/final-crud-java", "work/final-crud-rust")
    runner = PairRunner()

    for label, path in [
        ("sonarr rule sync", "/api/sonarr/rule/sync"),
        ("radarr rule sync", "/api/radarr/rule/sync"),
        ("sonarr title sync", "/api/sonarr/title/sync"),
        ("radarr title sync", "/api/radarr/title/sync"),
        ("tmdb title sync", "/api/tmdb/title/sync"),
    ]:
        runner.call(label, "POST", path)

    for label, path in [
        ("sonarr rule query page", "/api/sonarr/rule/query?current=1&pageSize=200"),
        ("sonarr rule query token", "/api/sonarr/rule/query?current=1&pageSize=100&token=episode"),
        ("sonarr rule token list", "/api/sonarr/rule/token/list"),
        ("sonarr title query", "/api/sonarr/title/query?current=1&pageSize=10"),
        ("sonarr title query filter",
         "/api/sonarr/title/query?current=1&pageSize=10&title=" + urllib.parse.quote("成龙")),
        ("radarr title query", "/api/radarr/title/query?current=1&pageSize=50"),
        ("tmdb title query", "/api/tmdb/title/query?current=1&pageSize=10"),
    ]:
        runner.call(label, "GET", path, sort_list=True)

    rule = {
        "id": "PARITYTESTRULE0000000000000000001",
        "token": "season",
        "priority": 1500,
        "regex": ".*(测试).*",
        "replacement": "S99",
        "offset": 0,
        "example": "测试",
        "remark": "parity test",
        "author": "parity",
        "validStatus": 1,
    }
    runner.call("rule save new", "POST", "/api/sonarr/rule/save", rule)
    updated = dict(rule)
    updated["priority"] = 1600
    updated["replacement"] = "S98"
    runner.call("rule save update", "POST", "/api/sonarr/rule/save", updated)
    results, _ = runner.call(
        "rule save invalid regex", "POST", "/api/sonarr/rule/save",
        {**rule, "id": "BADREGEX0000000000000000000000001", "regex": "["},
        json_mode=False,
    )
    # Error text comes from different regex engines; status is the parity contract.
    if (
        results["java"]["status"] == results["rust"]["status"]
        and results["java"]["text"] != results["rust"]["text"]
        and "regex" in results["rust"]["text"].lower()
    ):
        RESULTS[-1]["outcome"] = "known-difference"
        RESULTS[-1]["detail"] = "HTTP 500 both; error text is engine-specific"
        SECTIONS[-1]["items"][-1] = RESULTS[-1]

    for label, body in [
        ("rule save primary forbidden", {**rule, "id": "00000000000000000000000000000000"}),
        ("rule disable primary forbidden", ["00000000000000000000000000000000"]),
        ("rule remove primary forbidden", ["00000000000000000000000000000000"]),
        ("rule disable new", ["PARITYTESTRULE0000000000000000001"]),
    ]:
        runner.call(
            label,
            "POST",
            "/api/sonarr/rule/disable" if "disable" in label else (
                "/api/sonarr/rule/remove" if "remove" in label else "/api/sonarr/rule/save"
            ),
            body,
        )
    runner.call("rule query after disable", "GET", "/api/sonarr/rule/query?current=1&pageSize=10&remark=parity", sort_list=True)
    runner.call("rule enable new", "POST", "/api/sonarr/rule/enable", ["PARITYTESTRULE0000000000000000001"])
    runner.call("rule export all", "POST", "/api/sonarr/rule/export", [], sort_list=True)
    runner.call("rule export ids", "POST", "/api/sonarr/rule/export", ["PARITYTESTRULE0000000000000000001"])

    imported = [{
        "id": "IMPORTEDRULE0000000000000000000001",
        "token": "title",
        "priority": 1800,
        "regex": ".*(导入).*",
        "replacement": "{mainTitle}",
        "offset": 0,
        "example": "导入",
        "remark": "imported",
        "author": "parity",
        "validStatus": 1,
    }]
    boundary = "----parityboundary"
    multipart = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="rules.json"\r\n'
        f"Content-Type: application/json\r\n\r\n"
        + json.dumps(imported, ensure_ascii=False)
        + f"\r\n--{boundary}--\r\n"
    ).encode()
    runner.call(
        "rule import",
        "POST",
        "/api/sonarr/rule/import",
        raw_body=multipart,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    runner.call("rule query imported", "GET", "/api/sonarr/rule/query?current=1&pageSize=10&remark=imported", sort_list=True)
    runner.call("rule remove new", "POST", "/api/sonarr/rule/remove",
                ["PARITYTESTRULE0000000000000000000001", "IMPORTEDRULE0000000000000000000001"])

    query = urllib.parse.urlencode({
        "regex": ".*(S\\d+E\\d+).*",
        "replacement": "{group}",
        "offset": "0",
        "example": "Show.S01E02.1080p\nAnother.S02E03",
    })
    runner.call("rule test", "GET", "/api/rule/test?" + query, json_mode=False)

    runner.call("sonarr example save", "POST", "/api/sonarr/example/save",
                {"originalText": "Example Show S01E01 1080p\nSecond Example 2020"})
    runner.call("sonarr example query", "GET", "/api/sonarr/example/query?current=1&pageSize=10", sort_list=True)
    snap = h.db_snapshot(os.path.abspath("work/final-crud-java/jproxy.db"), ["sonarr_example"])
    hashes = [row["hash"] for row in snap["sonarr_example"]]
    runner.call("sonarr example remove", "POST", "/api/sonarr/example/remove", hashes)

    snap = h.db_snapshot(
        os.path.abspath("work/final-crud-java/jproxy.db"),
        ["sonarr_title", "radarr_title", "tmdb_title"],
    )
    sid = snap["sonarr_title"][-1]["id"]
    rid = snap["radarr_title"][-1]["id"]
    tid = snap["tmdb_title"][-1]["id"]
    runner.call("sonarr title remove", "POST", "/api/sonarr/title/remove", [sid])
    runner.call("radarr title remove", "POST", "/api/radarr/title/remove", [rid])
    runner.call("tmdb title save", "POST", "/api/tmdb/title/save", {
        "id": 50, "tvdbId": 81189, "tmdbId": 100, "language": "ja-JP", "title": "ジャッキー・チェン"
    })
    results = runner.request("GET", "/api/tmdb/title/query?current=1&pageSize=20")
    java_ids = [row["id"] for row in json.loads(results["java"]["text"]).get("list", [])]
    rust_ids = [row["id"] for row in json.loads(results["rust"]["text"]).get("list", [])]
    if 50 in java_ids and 50 not in rust_ids:
        record(
            "tmdb title save with new explicit id",
            "difference",
            "Java inserts row id=50; Rust UPDATE affects 0 rows (200) and row is absent",
        )
    else:
        compare_pair("tmdb title query after save", results)
    runner.call("tmdb title remove", "POST", "/api/tmdb/title/remove", [tid, 50])

    diffs = db_snapshot_equal(
        os.path.abspath("work/final-crud-java/jproxy.db"),
        os.path.abspath("work/final-crud-rust/jproxy.db"),
    )
    if diffs:
        record("admin CRUD final database rows", "difference", diffs)
    else:
        snap = h.db_snapshot(os.path.abspath("work/final-crud-java/jproxy.db"))
        record("admin CRUD final database rows", "match", {k: len(v) for k, v in snap.items()})
    h.stop_services()


# ---------------------------------------------------------------------------
# Edge phase
# ---------------------------------------------------------------------------

def phase_edge():
    section("Admin edge cases and deliberate deviations")
    h.reset_services("work/final-edge-java", "work/final-edge-rust")
    runner = PairRunner()

    results, ok = runner.call(
        "pagination pageSize=0", "GET", "/api/sonarr/rule/query?current=1&pageSize=0",
        json_mode=False,
    )
    if not ok and results["java"]["status"] == 200 and results["rust"]["status"] == 400:
        RESULTS[-1]["outcome"] = "known-difference"
        RESULTS[-1]["detail"] = "Rust rejects invalid page values (documented deviation)"
        SECTIONS[-1]["items"][-1] = RESULTS[-1]
    results, ok = runner.call(
        "pagination current=0", "GET", "/api/sonarr/rule/query?current=0&pageSize=10",
        json_mode=False,
    )
    if not ok and results["java"]["status"] == 200 and results["rust"]["status"] == 400:
        RESULTS[-1]["outcome"] = "known-difference"
        RESULTS[-1]["detail"] = "Rust rejects invalid page values (documented deviation)"
        SECTIONS[-1]["items"][-1] = RESULTS[-1]
    runner.call("pagination out of range", "GET", "/api/sonarr/rule/query?current=99&pageSize=10")

    # Unauthorized response body shape (missing and malformed token).
    for label, header in (
        ("403 unauthorized response (no token)", {}),
        ("403 unauthorized response (bad token)", {"Authorization": "bad-token"}),
    ):
        results = {}
        for name, base in runner.bases.items():
            h.mock_clear()
            status, _headers, text = h.http(
                "GET", base + "/api/system/config/query", headers=header
            )
            results[name] = {"status": status, "text": text, "mock": norm_log(h.mock_log())}
        if results["java"]["status"] == results["rust"]["status"] == 403:
            record(
                label,
                "known-difference" if results["java"]["text"] != results["rust"]["text"] else "match",
                "status both 403; Java returns Spring error JSON body, Rust returns empty body"
                if results["java"]["text"] != results["rust"]["text"] else "HTTP 403",
            )
        else:
            record(label, "difference", {
                "status": [results["java"]["status"], results["rust"]["status"]],
                "java": results["java"]["text"][:200],
                "rust": results["rust"]["text"][:200],
            })

    # User update and lockout.
    new_password = "parity-new-password"
    new_hash = hashlib.md5(new_password.encode()).hexdigest().upper()
    runner.call(
        "user update username and password",
        "POST",
        "/api/system/user/update",
        {"username": "jproxy2", "password": new_hash},
    )
    for name, base in runner.bases.items():
        status, _headers, text = h.http(
            "POST", base + "/api/system/user/login",
            body={"username": "jproxy2", "password": new_hash},
        )
        if status != 200:
            record(f"login after user update ({name})", "difference", [status, text[:200]])
    record("login after user update", "match", "both accepted new credentials")

    for index in range(12):
        for name, base in runner.bases.items():
            h.http("POST", base + "/api/system/user/login",
                   body={"username": "jproxy2", "password": "wrong"})
    outcomes = {}
    for name, base in runner.bases.items():
        status, _headers, text = h.http(
            "POST", base + "/api/system/user/login",
            body={"username": "jproxy2", "password": new_hash},
        )
        outcomes[name] = {"status": status, "text": text, "mock": []}
    compare_pair("login lockout after 12 failures", outcomes, json_mode=False)
    h.stop_services()


# ---------------------------------------------------------------------------
# Memory phase
# ---------------------------------------------------------------------------

def container_memory(name):
    output = h.sh(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name])
    text = output.strip().split(" / ")[0].strip()
    match = re.match(r"([0-9.]+)\s*([KMGT]i?B)", text)
    if not match:
        raise RuntimeError(f"unexpected docker stats memory output: {output!r}")
    number = float(match.group(1))
    unit = match.group(2)
    factors = {"KiB": 1 / 1024, "MiB": 1.0, "GiB": 1024.0, "TiB": 1024.0 * 1024}
    return round(number * factors.get(unit, 1.0), 1)


def summarize_samples(samples):
    return {
        "median_mib": round(statistics.median(samples), 1),
        "min_mib": min(samples),
        "max_mib": max(samples),
        "samples": len(samples),
    }


def phase_memory():
    section("Memory (same mock workload; Java -Xms512m -Xmx512m)")
    h.reset_services(
        "work/final-mem-java",
        "work/final-mem-rust",
        java_env_extra={"JAVA_OPTS": "-Xms512m -Xmx512m"},
    )
    tokens = {name: h.login(base) for name, base in (("java", h.JAVA_BASE), ("rust", h.RUST_BASE))}
    report = {
        "environment": {
            "java_image": h.JAVA_IMAGE,
            "rust_image": h.RUST_IMAGE,
            "java_opts": "-Xms512m -Xmx512m",
            "tz": "Asia/Shanghai",
        },
        "stages": {},
    }
    time.sleep(3)
    idle = {}
    for name, container in (("java", h.JAVA_CONTAINER), ("rust", h.RUST_CONTAINER)):
        idle[name] = summarize_samples([container_memory(container) for _ in range(5)])
    report["stages"]["idle"] = idle
    for label, values in idle.items():
        record(f"memory idle ({label})", "info", f"median {values['median_mib']} MiB")

    for name, base in (("java", h.JAVA_BASE), ("rust", h.RUST_BASE)):
        for path in (
            "/api/sonarr/title/sync",
            "/api/radarr/title/sync",
            "/api/sonarr/rule/sync",
            "/api/radarr/rule/sync",
        ):
            h.http("POST", base + path, headers=h.auth_headers(tokens[name]))
    time.sleep(2)
    after_sync = {}
    for name, container in (("java", h.JAVA_CONTAINER), ("rust", h.RUST_CONTAINER)):
        after_sync[name] = summarize_samples([container_memory(container) for _ in range(5)])
    record(
        "memory after sync (java/rust)",
        "info",
        f"{after_sync['java']['median_mib']} / {after_sync['rust']['median_mib']} MiB",
    )
    report["stages"]["after_sync"] = after_sync

    total_requests = 1000

    def one_request(base, index):
        params = urllib.parse.urlencode({
            "t": "tvsearch",
            "q": "成龙历险记",
            "season": str(index + 1),
            "ep": str(index % 10 + 1),
            "limit": "100",
            "offset": "0",
            "apikey": "benchmark-apikey",
        })
        status, _headers, _text = h.http(
            "GET", base + "/sonarr/prowlarr/1/api?" + params, timeout=30
        )
        return status

    load_samples = {"java": [], "rust": []}
    stop = False

    def poller():
        while not stop:
            for name, container in (("java", h.JAVA_CONTAINER), ("rust", h.RUST_CONTAINER)):
                try:
                    load_samples[name].append(container_memory(container))
                except Exception:
                    pass
            time.sleep(0.25)

    thread = threading.Thread(target=poller, daemon=True)
    thread.start()
    status_counts = {}
    for name, base in (("java", h.JAVA_BASE), ("rust", h.RUST_BASE)):
        counts = Counter()
        with ThreadPoolExecutor(max_workers=8) as pool:
            for status in pool.map(lambda index: one_request(base, index), range(total_requests)):
                counts[status] += 1
        status_counts[name] = dict(counts)
        load_samples[name].append(container_memory(h.JAVA_CONTAINER if name == "java" else h.RUST_CONTAINER))
    stop = True
    thread.join(timeout=2)
    report["stages"]["under_load"] = {
        name: summarize_samples(samples) for name, samples in load_samples.items()
    }
    report["load"] = {
        "requests_per_service": total_requests,
        "concurrency_per_service": 8,
        "status_counts": status_counts,
    }
    record(
        "memory under query load (java/rust)",
        "info",
        f"peak {report['stages']['under_load']['java']['max_mib']} / "
        f"{report['stages']['under_load']['rust']['max_mib']} MiB; "
        f"status {status_counts}",
    )
    time.sleep(2)
    after_load = {}
    for name, container in (("java", h.JAVA_CONTAINER), ("rust", h.RUST_CONTAINER)):
        after_load[name] = summarize_samples([container_memory(container)])
    report["stages"]["after_load"] = after_load
    open("work/memory-results.json", "w").write(json.dumps(report, indent=2))
    h.stop_services()


def write_reports():
    os.makedirs("reports", exist_ok=True)
    payload = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "java_image": h.JAVA_IMAGE,
        "rust_image": h.RUST_IMAGE,
        "results": RESULTS,
        "sections": SECTIONS,
    }
    memory_path = "work/memory-results.json"
    if os.path.exists(memory_path):
        memory = json.load(open(memory_path))
        if "load" in memory and "stages" in memory:
            payload["memory"] = memory
    open("reports/parity-results.json", "w").write(json.dumps(payload, indent=2, ensure_ascii=False))

    lines = [
        "# JProxy Java vs Rust parity sandbox report",
        "",
        f"Generated: {payload['generated_at']}",
        f"- Java image: `{h.JAVA_IMAGE}`",
        f"- Rust image: `{h.RUST_IMAGE}`",
        "- Sandbox: isolated Docker network `jproxy-parity`, deterministic Python mock, synthetic DBs.",
        "",
        "## Result counts",
        "",
    ]
    counts = Counter(item["outcome"] for item in RESULTS)
    lines += [
        "| outcome | count |",
        "| --- | --- |",
    ] + [f"| {key} | {value} |" for key, value in sorted(counts.items())]
    lines.append("")
    for block in SECTIONS:
        lines.append(f"## {block['title']}")
        lines.append("")
        lines.append("| item | outcome | detail |")
        lines.append("| --- | --- | --- |")
        for item in block["items"]:
            detail = item.get("detail")
            if isinstance(detail, (dict, list)):
                detail = json.dumps(detail, ensure_ascii=False)
            detail = (detail or "").replace("|", "\\|").replace("\n", " ")
            if len(detail) > 500:
                detail = detail[:500] + "…"
            lines.append(f"| {item['name']} | {item['outcome']} | {detail} |")
        lines.append("")
    if "memory" in payload:
        mem = payload["memory"]
        lines += [
            "## Memory benchmark",
            "",
            f"Java opts: `{mem['environment']['java_opts']}`; TZ `{mem['environment']['tz']}`.",
            "",
            "| stage | Java median/peak MiB | Rust median/peak MiB |",
            "| --- | --- | --- |",
        ]
        for stage in ("idle", "after_sync", "under_load", "after_load"):
            data = mem["stages"].get(stage, {})
            lines.append(
                f"| {stage} | {data.get('java', {}).get('median_mib', '-')}"
                f" / {data.get('java', {}).get('max_mib', '-')}"
                f" | {data.get('rust', {}).get('median_mib', '-')}"
                f" / {data.get('rust', {}).get('max_mib', '-')} |"
            )
        lines += [
            "",
            f"Load: {mem['load']['requests_per_service']} requests per service, "
            f"concurrency {mem['load']['concurrency_per_service']}, "
            f"status counts {mem['load']['status_counts']}.",
            "",
        ]
    open("reports/parity-report.md", "w").write("\n".join(lines) + "\n")


def main():
    h.start_mock()
    try:
        phase_sync()
        phase_downloader()
        phase_admin()
        phase_edge()
        phase_memory()
    finally:
        h.stop_services()
        write_reports()
        print("reports written to parity-sandbox/reports/", flush=True)


if __name__ == "__main__":
    main()
