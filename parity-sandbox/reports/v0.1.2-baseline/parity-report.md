# JProxy Java vs Rust parity sandbox report

Generated: 2026-12-23T15:17:41
- Java image: `luckypuppy514/jproxy:v3.4.7`
- Rust image: `ghcr.io/inscripoem/jproxy-rs:0.1.2`
- Sandbox: isolated Docker network `jproxy-parity`, deterministic Python mock, synthetic DBs.

## Result counts

| outcome | count |
| --- | --- |
| difference | 5 |
| info | 4 |
| known-difference | 6 |
| match | 66 |

## Sync writes (titles, TMDB, rules, upsert)

| item | outcome | detail |
| --- | --- | --- |
| initial sync upstream requests | match | 12 requests |
| initial sync database rows | match | {"system_config": 20, "system_user": 1, "sonarr_title": 9, "radarr_title": 14, "tmdb_title": 0, "sonarr_rule": 92, "radarr_rule": 40, "sonarr_example": 0, "radarr_example": 0} |
| second /api/sonarr/title/sync rate-limited | match | HTTP 400 |
| second /api/radarr/title/sync rate-limited | match | HTTP 400 |
| clear cache before upsert (sonarr_title_sync_interval) | match | HTTP 200 |
| clear cache before upsert (radarr_title_sync_interval) | match | HTTP 200 |
| upsert sync upstream requests | match | 12 requests |
| upsert sync database rows | match | {"system_config": 20, "system_user": 1, "sonarr_title": 12, "radarr_title": 19, "tmdb_title": 0, "sonarr_rule": 93, "radarr_rule": 40, "sonarr_example": 0, "radarr_example": 0} |
| on-demand proxy sonarr response (semantic XML) | match | HTTP 200 |
| on-demand proxy sonarr XML serialization | difference | semantic XML equal; only whitespace/attribute serialization differs |
| on-demand proxy radarr response (semantic XML) | match | HTTP 200 |
| on-demand proxy radarr XML serialization | difference | semantic XML equal; only whitespace/attribute serialization differs |
| on-demand upstream requests | match | 13 requests |
| on-demand database rows (titles + TMDB) | match | {"system_config": 20, "system_user": 1, "sonarr_title": 9, "radarr_title": 14, "tmdb_title": 4, "sonarr_rule": 0, "radarr_rule": 0, "sonarr_example": 0, "radarr_example": 0} |

## Downloader login and rename

| item | outcome | detail |
| --- | --- | --- |
| Sonarr rename via config query | difference | {"status": [200, 200], "log_equal": false, "state_equal": false, "log_diff": {"java_only": [["POST", "/qb/api/v2/torrents/renameFile", "{}", "{\"hash\": \"abcdef123456abcdef123456abcdef12\", \"newPath\": \"Jackie.Chan.Adventures.S01E02.1080p.WEB-DL/S1E2.1.srt\", \"oldPath\": \"Old.Torrent.Folder/Jackie.Chan.Adventures.S01E02.1080p.zh-CN.srt\"}", "null"]], "rust_only": [["POST", "/qb/api/v2/torrents/renameFile", "{}", "{\"hash\": \"abcdef123456abcdef123456abcdef12\", \"newPath\": \"Jackie.Chan.Ad… |
| Radarr scheduled rename (minute tick) | difference | {"log_equal": false, "state_equal": false, "java_only": [["POST", "/qb/api/v2/torrents/renameFile", "{}", "{\"hash\": \"radarrhash0000000000000000000001\", \"newPath\": \"The Fifth Element 1997 1080p BluRay/The Fifth Element 1997 1080p BluRay.1.srt\", \"oldPath\": \"The.Fifth.Element.1997.1080p.BluRay/The.Fifth.Element.1997.1080p.en.srt\"}", "null"]], "rust_only": [["POST", "/qb/api/v2/torrents/renameFile", "{}", "{\"hash\": \"radarrhash0000000000000000000001\", \"newPath\": \"The Fifth Element … |

## Admin API: auth, config, probes, cache

| item | outcome | detail |
| --- | --- | --- |
| isLoginEnabled | match | HTTP 200 |
| login wrong password | match | HTTP 400 |
| user info | match | HTTP 200 |
| config/query authorized | match | HTTP 200 |
| config author list | match | HTTP 200 |
| config update valid | match | HTTP 200 |
| config update valid probe statuses | match |  |
| config update invalid | match | HTTP 200 |
| config update invalid probe statuses | match |  |
| config update restore | match | HTTP 200 |
| config update restore probe statuses | match |  |
| cache clear sonarr_rule | match | HTTP 200 |
| cache clear blank | match | HTTP 400 |
| cache clear unknown | match | HTTP 200 |
| cache clearAll | match | HTTP 200 |
| logout | match | HTTP 200 |
| user info after logout | known-difference | status both 403; Java Spring error JSON body, Rust empty body |

## Admin API: rules, titles, examples and TMDB CRUD

| item | outcome | detail |
| --- | --- | --- |
| sonarr rule sync | match | HTTP 200 |
| radarr rule sync | match | HTTP 200 |
| sonarr title sync | match | HTTP 200 |
| radarr title sync | match | HTTP 200 |
| tmdb title sync | match | HTTP 200 |
| sonarr rule query page | match | HTTP 200 |
| sonarr rule query token | match | HTTP 200 |
| sonarr rule token list | match | HTTP 200 |
| sonarr title query | match | HTTP 200 |
| sonarr title query filter | match | HTTP 200 |
| radarr title query | match | HTTP 200 |
| tmdb title query | match | HTTP 200 |
| rule save new | match | HTTP 200 |
| rule save update | match | HTTP 200 |
| rule save invalid regex | known-difference | HTTP 500 both; error text is engine-specific |
| rule save primary forbidden | match | HTTP 400 |
| rule disable primary forbidden | match | HTTP 400 |
| rule remove primary forbidden | match | HTTP 400 |
| rule disable new | match | HTTP 200 |
| rule query after disable | match | HTTP 200 |
| rule enable new | match | HTTP 200 |
| rule export all | match | HTTP 200 |
| rule export ids | match | HTTP 200 |
| rule import | match | HTTP 200 |
| rule query imported | match | HTTP 200 |
| rule remove new | match | HTTP 200 |
| rule test | match | HTTP 200 |
| sonarr example save | match | HTTP 200 |
| sonarr example query | match | HTTP 200 |
| sonarr example remove | match | HTTP 200 |
| sonarr title remove | match | HTTP 200 |
| radarr title remove | match | HTTP 200 |
| tmdb title save | match | HTTP 200 |
| tmdb title save with new explicit id | difference | Java inserts row id=50; Rust UPDATE affects 0 rows (200) and row is absent |
| tmdb title remove | match | HTTP 200 |
| admin CRUD final database rows | match | {"system_config": 20, "system_user": 1, "sonarr_title": 8, "radarr_title": 13, "tmdb_title": 3, "sonarr_rule": 93, "radarr_rule": 40, "sonarr_example": 0, "radarr_example": 0} |

## Admin edge cases and deliberate deviations

| item | outcome | detail |
| --- | --- | --- |
| pagination pageSize=0 | known-difference | Rust rejects invalid page values (documented deviation) |
| pagination current=0 | known-difference | Rust rejects invalid page values (documented deviation) |
| pagination out of range | match | HTTP 200 |
| 403 unauthorized response (no token) | known-difference | status both 403; Java returns Spring error JSON body, Rust returns empty body |
| 403 unauthorized response (bad token) | known-difference | status both 403; Java returns Spring error JSON body, Rust returns empty body |
| user update username and password | match | HTTP 200 |
| login after user update | match | both accepted new credentials |
| login lockout after 12 failures | match | HTTP 400 |

## Memory (same mock workload; Java -Xms512m -Xmx512m)

| item | outcome | detail |
| --- | --- | --- |
| memory idle (java) | info | median 479.0 MiB |
| memory idle (rust) | info | median 3.2 MiB |
| memory after sync (java/rust) | info | 506.5 / 3.8 MiB |
| memory under query load (java/rust) | info | peak 609.6 / 31.1 MiB; status {'java': {200: 1000}, 'rust': {200: 1000}} |

## Memory benchmark

Java opts: `-Xms512m -Xmx512m`; TZ `Asia/Shanghai`.

| stage | Java median/peak MiB | Rust median/peak MiB |
| --- | --- | --- |
| idle | 479.0 / 479.3 | 3.2 / 3.4 |
| after_sync | 506.5 / 506.5 | 3.8 / 3.8 |
| under_load | 609.4 / 609.6 | 31.1 / 31.1 |
| after_load | 609.2 / 609.2 | 30.1 / 30.1 |

Load: 1000 requests per service, concurrency 8, status counts {'java': {'200': 1000}, 'rust': {'200': 1000}}.

