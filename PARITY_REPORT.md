# Parity Report

[Acceptance criteria](PARITY.md#acceptance) · [Current behavior](docs/internals.md) · [Migration](docs/migration.md)

## Release status

Both implementation phases are included in `main`. The entries below
record the conditions at the time of each test. References to the feature
worktree, pending reviews, earlier defaults and test totals describe those
stages. Use this section for the released behavior.

| Release | What shipped | Evidence |
| --- | --- | --- |
| [v0.1.0](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0) | Proxy, synchronization, downloaders, admin UI, API and local CLI | `56bda5c`, 176 tests, 12 of 12 live query comparisons matched |
| [v0.1.1](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.1) | Updated admin branding, project links and attribution | `c40b382`, 176 tests, [UI comparison](admin-ui/README.md#pin-verification) |
| [v0.1.2](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.2) | CLI JSON credential masking, bilingual quick starts and operator guides | `51aa5b7`, `b5d74cd`, 179 tests, [masking checks](#cli-configuration-masking) |
| [v0.1.3](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.3) | Explicit-id TMDB title insert fix and BCP-47 subtitle tag preservation recorded as an accepted deviation | `c2ccc65`, 181 tests, [sandbox comparison](#sandbox-ab-comparison-2026-12-23) |

**Accepted evidence.** The live query comparison covered search queries.
The [sandbox A/B comparison](#sandbox-ab-comparison-2026-12-23) supplements it
with Java v3.4.7 comparisons of sync writes, admin operations and downloader
login/rename on synthetic mocks. It found two v0.1.2 differences, both closed
in v0.1.3: the explicit-id `POST /api/tmdb/title/save` insert bug is fixed
with a regression test, and language-tagged subtitle extensions are an
accepted, documented BCP-47 preservation deviation for Emby compatibility.
The remaining differences are the pagination, error-body, error-text and XML
serialization cases listed below. The [memory
figures](#resource-measurements-4) come from local mock services; the sandbox
section also records Java and Rust memory. No A/B was run against the NAS
services or real downloaders; production presence plus the sandbox comparison
is the accepted basis recorded in [PARITY.md](PARITY.md).

**Production status (checked 2026-12-25).** The NAS `servarr-jproxy`
container ran v0.1.1 from 2026-11-03 to 2026-12-23 with no restarts, then
v0.1.2, and was upgraded to v0.1.3 on 2026-12-25 after a timestamped SQLite
backup. `/health` reports `0.1.3` and `database: ok`; the container is healthy
with `RestartCount=0`, and scheduled syncs and qBittorrent logins continue. The
first scheduled Sonarr sync after the v0.1.2 upgrade succeeded (46 titles).

### Which findings still apply

| Earlier observation | Released behavior |
| --- | --- |
| Sync runs relative to process startup | [Clock-based schedules](docs/internals.md#schedule) replaced the initial timers. |
| Settings require a restart and only get syntax checks | [Saving settings](docs/api.md#saving-settings) probes services and reloads settings. Environment overrides keep precedence. |
| Version checks use the Java project and pages can restart at page one | The service checks its own release tag and [returns empty pages](docs/api.md#pagination) for valid out-of-range requests. |
| All CLI commands open SQLite | The [online CLI](docs/cli.md#connections-and-exit-codes) uses a Unix socket. Account recovery stays offline. |
| The v0.1.1 JSON listing can expose credentials | [v0.1.2](#cli-configuration-masking) masks the five sensitive fields in text and JSON output by default. |
| The early admin package was copied from Java | The [UI build](admin-ui/README.md) uses pinned Vue source and a branding patch. |

The [migration guide](docs/migration.md#differences-worth-checking) lists
remaining compatibility differences. The rest of this report preserves the
phase-specific observations, including deviations subsequently resolved.

## Sandbox A/B comparison (2026-12-23)

Method: `parity-sandbox/` runs Java `luckypuppy514/jproxy:v3.4.7` and Rust
`ghcr.io/inscripoem/jproxy-rs:0.1.2` (baseline) or a local `jproxy-rs:parity-fix`
image built from the working tree on the same base (`RUST_IMAGE` with
`RUST_NEEDS_NIX=1` for `/nix/store`) in an isolated Docker network
(`jproxy-parity`) against a deterministic local HTTP mock for Sonarr, Radarr,
Prowlarr/Jackett Torznab, TMDB, qBittorrent, Transmission and the rule source.
Each side started from a fresh SQLite database based on the Java Liquibase
schema and received identical synthetic configuration. No `/mnt/user` mount,
NAS endpoint or real credential was used. Reports are in
`parity-sandbox/reports/` (post-fix) and
`parity-sandbox/reports/v0.1.2-baseline/` (pre-fix).

**v0.1.2 baseline.** 66 matched, 6 known/expected differences, 5 difference
entries and 4 memory observations. Sync writes, Torznab proxy semantics and
most admin operations matched. The two findings were:

- **Downloader file rename:** Java's `VIDEO_AND_SUBTITLE_EXTENSION_REGEX`
  captures only `.srt`, so `...zh-CN.srt` / `...en.srt` become `.1.srt` / `.2.srt`.
  Rust captured the language tag as part of the extension. An undocumented
  deviation at v0.1.2; review found the code and tests intentionally preserved
  language tags, but no parity record stated that.
- **TMDB explicit-id save:** `POST /api/tmdb/title/save` with an explicit `id`
  absent from the table returned HTTP 200 but affected zero rows; Java
  `saveOrUpdate` inserts the row with that id.

An independent Codex `gpt-6.3-astra` (`xhigh`) review confirmed the subtitle
behavior was intentional but undocumented at v0.1.2, and that the TMDB save was
a bug rather than an intended API contract.

The known/expected differences were: invalid `pageSize=0`/`current=0` returning
HTTP 400 on Rust versus HTTP 200 on Java (documented pagination validation);
protected routes returning 403 with a Spring JSON error body on Java versus an
empty body on Rust; invalid rule regex returning 500 with engine-specific error
text; and XML whitespace/attribute serialization differences with equal
semantic XML.

**v0.1.3 (released).** 67 matched, 8 known/expected
differences, 2 differences (XML serialization only) and 4 memory observations.
Changes verified against the local build:

- **BCP-47 subtitle tags recorded as accepted deviation.** The Rust regex now
  accepts BCP-47 language/extlang/script/region/variant forms such as
  `zh-CN`, `zh-Hans-CN`, `zh-TW`, `es-419`, `en`, `eng`, `sr-Latn-RS` and
  `de-CH-1901`, and preserves them during qBittorrent and Transmission renames
  so Emby can label subtitle languages. Plain `.srt`/`.ass` extensions remain
  numbered `.1.srt`/`.2.ass`. This is deliberate and documented in
  `docs/internals.md`, `docs/migration.md` and `PARITY.md`; it is classified as
  a known-difference in the sandbox rerun (Sonarr config-query rename and
  scheduled Radarr rename). BCP-47 extension/private-use subtags are not
  matched, and duplicate identical tags are not renumbered. Tests:
  `src/downloader.rs`, `src/rename.rs`, `tests/rename.rs`,
  `tests/downloaders.rs`.
- **TMDB explicit-id save fixed.** `save_tmdb_title` inserts with the supplied
  id when `UPDATE ... WHERE id = ?` affects zero rows, matching MyBatis-Plus
  `saveOrUpdate`; missing required fields fail with HTTP 500. The baseline
  difference is now a match. Tests:
  `tests/admin.rs::tmdb_save_with_new_explicit_id_inserts_and_updates`.
- **Other categories unchanged:** sync writes, on-demand TMDB/proxy rows and
  upstream request logs matched; admin auth/config probes/cache/CRUD matched;
  known pagination, 403-body, regex-text and XML serialization differences
  remained. Paged query comparisons use full-result pages and sort list items
  after timestamp normalization because `update_time` ties can differ around a
  one-second boundary in either service.
- **Memory (same mock workload, `JAVA_OPTS=-Xms512m -Xmx512m`).** Java:
  460.9 MiB idle, 473.4 MiB after sync, 586.2 MiB peak during 1,000 Torznab
  queries at concurrency 8. Rust: 4.3 MiB idle, 3.6 MiB after sync, 29.6 MiB
  peak under the same load. All 1,000 requests per service returned HTTP 200.

## Charon downloader routes are not a parity gap

Java v3.1.0 (commit `d3480bd`, 2023-04-11) removed the Charon reverse-proxy
integration and replaced it with direct qBittorrent rename. The changelog
states "Remove the proxy of qBittorrent" and "Add qBittorrent rename function,
support Sonarr and Radarr". The commit deleted the Charon dependency,
`CharonConfig`, the downloader filters, and the downloader proxy services, and
added the Sonarr/Radarr rename tasks.

The legacy routes `/sonarr|radarr/qbittorrent|transmission` are therefore not
part of current Java behavior and return 404 in the current build. Only unused
`CHARON_*` and downloader filter path constants remain in `Common.java`.
JProxy-RS calls the downloader APIs directly for login and rename, matching
Java since v3.1.0.

## Commits

The initial proxy and synchronization work landed in these commits.

- `8b976fa` — `jproxy-rs: baseline core proxy parity` (core proxy, 12/12 live
  query parity).
- `6f5bedb` — `jproxy-rs: baseline sync parity` (synchronization layer).
- `cce9c99` — `jproxy-rs: baseline parity report`.
- `e73d373` — `jproxy-rs: record live sync check`.

The following work was developed in the `features/full-parity` worktree
and was still awaiting review when the feature report was written.
These commits are now in the release history.

- `a343ba9` — `jproxy-rs: downloader login and rename parity`.
- `17c9d1f` — `jproxy-rs: admin ui api auth parity`.
- `817e37b` — `jproxy-rs: finalize parity report`.
- `7fa1c1e` — `jproxy-rs: strict java parity fixes`.
- `0c38902` — Java 3.4.7 version comparison, later superseded.
- `c14c001` — final admin policy, CLI, pagination, timeouts and version check.
- `de3e873` — Unix control channel and expanded CLI.
- `56bda5c` — sanitized reference data and v0.1.0 release metadata.
- `280c3c8` — container publishing workflow.
- `5630a4f`, `7c9c3b7` and `412a566` — UI branding, links and display name.
- `c40b382` — v0.1.1 release metadata.
- `51aa5b7` and `b5d74cd` — CLI masking fix and documentation for v0.1.2.
- `c2ccc65` — BCP-47 subtitle tag documentation and explicit-id TMDB insert fix.
- `3ab7d0f` — parity close-out records and 0.1.3 release metadata.

## Historical test records

The test count increased from 175 in the control channel phase to 176 in
v0.1.0 when the [reference-data tests](tests/real_data.rs) added a check
for sanitized titles. Earlier test totals and workload measurements below
belong to their respective builds.

## Implemented baseline

- Sonarr/Radarr title synchronization, hourly from process start.
- Sonarr and Radarr rule synchronization, daily from process start.
- TMDB title synchronization for Sonarr `sno = 0` rows missing TMDB titles,
  using both configured languages.
- On-demand title synchronization on lookup misses, gated by
  `SYNC_INTERVAL`, serialized per kind, bounded by a timeout, degrading to the
  normal proxy response on failure.
- Java author-directory rule source: `author.json`,
  `sonarr@{author}.json`, `radarr@{author}.json`, backup-location retry, and
  per-author failure isolation.
- Title/formatting caches with `CACHE_EXPIRES` after-access; indexer-result
  cache with `INDEXER_RESULT_CACHE_EXPIRES` after-create.
- Configuration precedence: environment > `system_config` > default, limited
  to the baseline whitelist. Downloader credentials and `system_user` are not
  read.
- Java-compatible upsert semantics (no stale-row deletion, nullable insert
  defaults, update preservation).
- Radarr unknown-title year-less retry now matches Java (added after the
  subagent report).

## Verification

- `cargo fmt --check`: pass.
- `cargo clippy --all-targets -- -D warnings`: pass.
- `cargo test`: **91 passed, 0 failed** — 58 unit, 10 parity, 3 real-data,
  14 sync, 6 upstream-error.
- `cargo build --release`: pass; binary 8.5 MB.

## Resource measurements

Method: release binary, temporary SQLite database, local mock
Sonarr/Radarr/TMDB/rule/Torznab endpoints; `VmRSS` from
`/proc/<pid>/status`; idle and post-sync are medians of three runs.

| Phase | Workload | RSS |
|---|---|---|
| Idle | sync disabled, no requests | 9.5 MB |
| After one sync pass | 360 Sonarr title rows, 3,000 Radarr rows, 240 TMDB rows, 10 rules | 12.5 MB |
| Proxy load | 2,000 queries, concurrency 16, 500 distinct `q` | 25.6 MB |
| Proxy load, full cache | 2,000 distinct `q`, one run | 28.0 MB |

Baseline target was 30-45 MB RSS; measured values are below it. Java jproxy
currently uses about 737 MB. Caveats: `VmRSS`, not peak `VmHWM`; SQLite page
cache and allocator retention included; corpus is synthetic and smaller than a
live library in some dimensions.

## Live read-only sync check (2026-11-03)

Method: a local SQLite backup of the live jproxy database was used; the release
binary ran locally for 240 seconds with `SYNC_ENABLED=true`, with
`SONARR_URL`/`RADARR_URL` overridden to the LAN addresses. API keys and TMDB
settings came from the copied `system_config` at runtime. No `/mnt/user` writes
and no NAS service changes were made; the copy was deleted afterwards.

Results:

- Sonarr titles synced: 46.
- Radarr titles synced: 1,402 source rows.
- Sonarr rules synced: 90 across authors `LuckyPuppy514` (85), `grc` (1),
  `haha` (4).
- Radarr rules synced: 38 from `LuckyPuppy514`; `grc`/`haha` fetches failed and
  were skipped per-author, as designed.
- TMDB rows: no new rows; the existing 20 rows satisfied the need-sync query.
- DB counts after the run: 46 / 1535 / 20 / 90 / 38 / 20 (titles, rules, config),
  unchanged because the sync is upsert-only.
- The process was stopped by the 240-second bound; this is expected for a
  long-running server.

## Deviations from Java

- Hourly/daily sync starts from process start rather than Java's fixed
  `:00`/`:30` and `00:15`/`01:45` cron times.
- Rule backup location is retried per fetch; Java selects it globally at
  startup.
- TMDB per-item failures are isolated; Java aborts the transaction.
- Missing Sonarr `titleSlug`/alternate fields are skipped; missing Radarr
  `cleanTitle` is derived from the folder title. Java would fail on nulls.
- Rule author names are restricted to a conservative character set before URL
  construction.
- Configuration is resolved at startup; restart to apply changes.
- On-demand sync has a timeout and degrades; Java can propagate the failure.

## Feature phase: downloader login and rename

Commit `a343ba9` added downloader sessions and history-based renaming.

- qBittorrent login via `POST /api/v2/auth/login` with a form body, a
  `Set-Cookie` session, verbatim `Cookie` reuse, and torrent
  `rename`/`files`/`renameFile` calls.
- Transmission login via JSON-RPC `session-get`, HTTP Basic auth, the
  `409 Conflict` + `X-Transmission-Session-Id` handshake, one re-login and retry
  on later 409 responses, and `torrent-get`/`torrent-rename-path`.
- Startup login plus scheduled re-login every 30 minutes
  (`DOWNLOADER_LOGIN_INTERVAL_SECS`). Login failures are debug-level,
  non-fatal, and retried on the next pass.
- Sonarr rename every 30 seconds and Radarr rename every minute
  (`SONARR_RENAME_INTERVAL_SECS`/`RADARR_RENAME_INTERVAL_SECS`), from process
  start, with the first cron tick skipped. History lookback is 30 minutes for
  both (`*_RENAME_FALLBACK_MINS`).
- Sonarr/Radarr `history/since?eventType=1` parsing, `downloadId` lowercasing,
  `data.torrentInfoHash` fallback, download-client selection, Sonarr hash
  deduplication, and per-item failure isolation.
- `RENAME_FILE=true`: qBittorrent torrent file renaming with the Java path
  construction, video/subtitle extension matching, subtitle numbering, and
  Sonarr `season`/`episode` rule formatting. Radarr file names use the source
  title. Transmission file renaming remains a no-op, as in Java.
- Downloader keys added to the configuration whitelist:
  `qbittorrentUrl`, `qbittorrentUsername`, `qbittorrentPassword`,
  `transmissionUrl`, `transmissionUsername`, `transmissionPassword`. Precedence
  is environment > `system_config` > default. Values are never logged.
- No media is deleted or moved by the service; only downloader rename APIs are
  called.

### Verification

- `nix develop --command cargo fmt --check`: pass.
- `nix develop --command cargo clippy --all-targets -- -D warnings`: pass.
- `nix develop --command cargo test`: **111 passed, 0 failed** — 66 unit, 10
  parity, 3 real-data, 14 sync, 5 downloader, 7 rename, 6 upstream-error.
- `nix develop --command cargo build --release`: pass; binary 8.3 MB.
- All downloader/rename tests use local mock HTTP servers and synthetic
  credentials. No test contacts a real downloader, Sonarr, Radarr, NAS, or the
  network.

### Resource measurements

Method: release binary, temporary SQLite database, local mock
Sonarr/qBittorrent/Torznab endpoints, `VmRSS` from `/proc/<pid>/status`, median
of three independent runs with five samples per phase. The Sonarr rename
interval was shortened to 10 seconds so a pass could be observed; the
2,000-query load used concurrency 16 and 500 distinct `q` values.

| Phase | Workload | RSS |
| --- | --- | --- |
| Idle with downloaders configured | Initial qBittorrent login, no rename pass, no queries | 9.8 MB (10,028–10,300 KB) |
| After one login/rename pass | qBittorrent login, Sonarr history, torrent rename, one file rename | 10.3 MB (10,572–10,848 KB) |
| Under proxy load | 2,000 queries, 16 concurrent, 500 distinct `q`, 500 cached results | 13.9 MB (14,140–14,596 KB) |

The measured application log contained zero occurrences of the synthetic
password, cookie, or API-key values. The feature profile stays below the 30–45
MB baseline target and the 100 MB full-parity target.

### Deviations and assumptions for this phase

- Login and rename tickers count from process start rather than from fixed
  wall-clock cron seconds.
- Timing variables are environment extensions because Java keeps them in
  `application-prod.yml` rather than `system_config`.
- qBittorrent is configured as a base URL; Transmission as the full JSON-RPC
  URL.
- Java debug-logs the qBittorrent cookie; this implementation never logs
  cookies, session ids, passwords, or API keys.
- Blank history source titles are skipped and counted as per-item errors instead
  of attempting a null rename.
- Non-2xx qBittorrent rename responses fail that item, matching RestTemplate's
  exception behavior. Transmission only checks HTTP status and ignores the
  JSON-RPC `result`, matching Java.
- A history item addressed to Transmission while only qBittorrent is logged in
  fails in isolation; Java would likewise fail inside the item loop.
- No live A/B was performed against a real downloader or NAS. The feature tests
  are mock-only by design; activation requires a user-run deployment check.

## Admin UI, API and authentication phase

Commit `17c9d1f` added the first admin implementation. The subsequent
source review revised the settings, schedule and pagination behavior.

### Implemented admin surface

All paths, methods, camelCase JSON fields, and `current`/`pageSize` pagination
follow the Java controllers:

- `/api/sonarr/rule`, `/api/radarr/rule`: `sync`, `query`, `save`, `remove`,
  `enable`, `disable`, `export`, multipart `import`, `token/list`.
- `/api/sonarr/title`, `/api/radarr/title`: `sync`, `query`, `remove`.
- `/api/sonarr/example`, `/api/radarr/example`: `save`, `query`, `remove`,
  including Java's recomputed `formatText`/`validStatus` and the
  `validStatus`-filtered manual pagination path.
- `/api/rule/test`: regex replacement plus numeric offset.
- `/api/tmdb/title`: `sync`, `query` with computed `cleanTitle`, `remove`,
  `save` (including copying `tmdbId` from an existing `tvdbId` row).
- `/api/system/config`: `version`, `query` (runs the Sonarr rename pass first,
  like Java), `update`, `author/list`.
- `/api/system/user`: `login`, `logout`, `info`, `update`, `isLoginEnabled`.
- `/api/system/cache`: `clearAll`, `clear` by Java cache name.
- Rule save/import preserves MyBatis `NOT_NULL` update semantics, protects the
  primary rule ID, rejects invalid regexes, and generates the Java UUID shape.
- Admin CRUD clears the formatting/title caches at the same points as Java.

### Authentication

- `LOGIN_ENABLED=false` returns an Anonymous JWT from `login`; `update` then
  returns `401`. All `/api/**` routes except `login` and `isLoginEnabled`
  still require a valid bearer token, matching `LoginInterceptor`.
- The default first-run account is `jproxy` / `jproxy@2023`, seeded with the
  upstream hash. The compiled UI hashes the typed password with MD5 before
  sending it and the service hashes it once more, so non-UI clients must send
  uppercase MD5.
- HS256 JWT with a random per-process secret, claims `id`, `username`,
  `password`, `role`, `valid_status`, `exp`, `iat`; `TOKEN_EXPIRES` defaults to
  10080 minutes. Logout blacklists the raw `Authorization` header. More than
  ten wrong logins block login globally until restart.
- `/health` and all four Torznab proxy routes remain public.
- Passwords, password hashes, tokens, cookies, API keys, and
  `system_config` values are never logged.

### Admin UI and database

- The Java `src/main/resources/dist` directory was copied to `admin_dist/`
  (101 files plus the upstream MIT `LICENSE.txt`). It is served from disk at
  `/` with SPA fallback.
- Reserved prefixes are matched before the UI fallback: `/health`, the Torznab
  routes, and `/api/**` cannot be shadowed. Unknown `/api/**` paths require
  auth and return `403`/`404`; unknown `/sonarr|radarr/**` paths return `404`.
- `migrations/0002_admin_seed.sql` adds the upstream first-run `system_user`
  (`jproxy`) and the 20 final `system_config` rows with `INSERT OR IGNORE`.
  Reference tables and existing values are preserved.

### Verification

- `cargo fmt --check`: pass.
- `cargo clippy --all-targets -- -D warnings`: pass.
- `cargo test`: **133 passed, 0 failed** — 72 unit, 16 admin, 5 downloader,
  10 parity, 3 real-data, 7 rename, 14 sync, 6 upstream-error. All admin tests
  use synthetic users and credentials.
- `cargo build --release`: pass; binary 8.8 MB. Vendored UI 3.1 MB.

### Resource measurements

Method: release binary, temporary SQLite database, `admin_dist/` served from
disk, local mock Torznab upstream, `SYNC_ENABLED=false`, `MIN_COUNT=0`,
`LOGIN_ENABLED=true`, and a synthetic admin user. Seeded data: 200 Sonarr
titles, 200 Radarr titles, 200 rules, 100 examples, 100 TMDB rows. Five
`VmRSS` samples 0.3 seconds apart per phase. Admin calls covered login, user
info, config query, rule/title/example/TMDB queries, a rule save, UI root and
JS asset, and cache clear-all. The load phase used 2,000 Torznab queries,
concurrency 16, 500 distinct `q` values. No live service or real credential
was used, and the synthetic password never appeared in the logs.

| Phase | Workload | RSS |
| --- | --- | --- |
| Idle, admin UI enabled | Seeded database, no admin/proxy requests | 10,468 KB (10.2 MB) |
| After representative admin calls | Login, CRUD/format queries, static UI, cache clear | 13,184 KB (12.9 MB) |
| Under proxy load | 2,000 queries, concurrency 16, 500 distinct `q` | 20,532 KB (20.1 MB) |

Samples were stable within each phase. Values are current `VmRSS`, not peak
`VmHWM`, and include SQLite page cache and allocator retention.

### Deviations

- `/api/system/config/update` validates syntax (URL shape, required format
  tokens, regex compilation, credential presence) instead of probing
  Sonarr/Radarr/TMDB and both downloaders over HTTP. UI validity icons can
  differ from Java until a live login succeeds.
- Config updates persist immediately but runtime behaviour uses the startup
  configuration; restart to apply. Java reloads through its config cache.
- `config/version` reports the Rust package version without the GitHub release
  check.
- Cache clear operations map Java cache names onto this service's caches; the
  exact Caffeine eviction/expiry internals are not reproduced.
- The static UI is served from disk rather than embedded in the binary.
- Example pagination clamps a page beyond the end to an empty slice where Java
  could throw on `subList`.

### Remaining gaps

- No live A/B or deployment test of admin login/CRUD against the NAS service.
  Tests use the in-process router, temporary databases, and synthetic users.
- No live validation probes during config updates, and no config hot reload.
- No Java distributed/persistent cache backend.

No `/mnt/user` writes, no NAS service changes, and no real secrets were printed,
logged, or committed. All measurements used temporary files outside the NAS.

## Not covered by this phase

- Full live A/B for synchronization writes. A read-only live sync check was
  performed (see above); the remaining synchronization tests use local mocks and
  synthetic values.
- Exact Java cron alignment.
- Live config-update probes and config hot reload.
- A live deployment check of admin login/CRUD against the NAS service.

## Review questions

These questions were recorded before the source review. The project kept
the direct downloader integration and later implemented live configuration
checks and reload. See [release status](#release-status) for current limits.

1. Accept the admin feature profile (10.2-20.1 MB RSS) and the documented
   deviations?
2. Confirm that the Charon downloader routes need no follow-up because Java
   v3.1.0 removed them (see the Charon note above)?
3. Accept syntactic config validation and restart-to-apply as the shipped
   behaviour, or require live probes/hot reload in a later phase?

## Strict Java-source alignment phase (2026-11-03)

Commit `7fa1c1e` addressed the earlier deviations for live config
validation, hot reload, exact cron timing, the version endpoint, and
example pagination.

### Implemented

- `/api/system/config/update` now reproduces Java
  `SystemConfigServiceImpl.updateSystemConfig` and `CheckUtil`:
  - Sonarr/Radarr `GET {url}/api/v3/health?apikey=...` with 6 s connect and
    12 s read timeouts. A 401, or a 2xx body containing `Unauthorized`, marks
    only the URL valid; other non-2xx responses (except the Java-rest-template
    special case 409) mark both invalid.
  - Sonarr format must contain `{title}`, `{season}`, `{episode}`; Radarr
    format must contain `{title}`, `{year}`.
  - qBittorrent: URL check followed by a real login with the submitted
    credentials; URL, username and password each get a `validStatus`.
  - Transmission: one trailing slash is removed, `/transmission/web` is
    stripped, `/transmission/rpc` is appended, then the same URL-check and
    login sequence runs.
  - Jackett/Prowlarr: any HTTP response proves reachability; transport
    failures do not.
  - TMDB `GET {url}/3/movie/550?api_key=...`: an `Invalid API key` body or 401
    marks only the URL valid.
  - `cleanTitleRegex` is compiled before persisting.
  - Rows are persisted with the existing Java-compatible upsert semantics.
- Configuration is now a shared, atomically replaced snapshot
  (`ConfigStore`), the equivalent of `@Cacheable(SYSTEM_CONFIG)` plus the
  update-time eviction. Successful updates and
  `cache/clear` with `cacheName=system_config` re-read the database. New
  Sonarr/Radarr/TMDB URLs, API keys, languages, rule locations, indexer
  formats, clean-title regex, Prowlarr/Jackett URLs, and downloader
  credentials apply without restart.
- Environment values still take precedence, including when the environment
  value happens to equal the built-in default. Rows with
  `validStatus = INVALID` are never applied.
- `queryValueByKey`-equivalent reads return
  `ConfigLookupError::Invalid(key)` for invalid rows. Callers degrade
  deliberately: title/rule/directory/downloader tasks skip with a debug log;
  indexer formatting returns the upstream XML unchanged; admin previews
  return HTTP 500 like Java's `SystemConfigException` handler. No path panics.
- Exact cron scheduling in process-local time:
  - Sonarr titles `0 0 0/1 * * ?` (hourly at `:00`) followed by the TMDB pass.
  - Radarr titles `0 30 0/1 * * ?` (hourly at `:30`).
  - Sonarr rules `0 15 0 * * ?` (daily `00:15`).
  - Radarr rules `0 45 1 * * ?` (daily `01:45`).
  - Sonarr rename `0/30 * * * * ?` (seconds `0`/`30`).
  - Radarr rename `0 0/1 * * * ?` (second `0` each minute).
  - Downloader login `0 */30 * * * ?` (startup plus `:00`/`:30`).
  Cron tasks do not run at process start; only downloader login has the Java
  `CommandLineRunner` startup run. The 3-minute `SYNC_INTERVAL` gate remains
  for title sync only. Next-run calculation is unit-tested without sleeps.
- `/api/system/config/version` queries the Java GitHub `releases/latest`
  endpoint with a bounded 5 s timeout, parses `tag_name`, strips `v`, compares
  with the local package version, and appends ` 🚨` on a mismatch. Any failure
  returns the local version. `VERSION_CHECK_URL` lets tests use a local mock.
- `/api/system/config/query` keeps Java's behaviour: one Sonarr rename pass
  runs synchronously before the config rows are returned.
- Example pagination: unfiltered queries now follow MyBatis-Plus
  `overflow: true` and restart an out-of-range page at one (including its SQL
  offset). The Java `validStatus` manual-pagination block can throw
  `IndexOutOfBoundsException` from `subList` when the requested page is past
  the filtered end; this service intentionally returns an empty page instead
  and documents the deviation.

### Verification

- `cargo fmt --check`: pass.
- `cargo clippy --all-targets -- -D warnings`: pass.
- `cargo test`: **149 passed, 0 failed** — 83 unit, 21 admin, 5 downloader,
  10 parity, 3 real-data, 7 rename, 14 sync, 6 upstream-error. The new tests
  cover probe codes, invalid-status reads, config-update hot reload, Java
  upsert with an unknown id, cron next-run calculations, the version endpoint,
  query-triggered rename, and the pagination edge.
- `cargo build --release`: pass; binary 9.0 MB.

### Resource measurements

Method: release binary, temporary SQLite database, one local Python mock for
all probes and Torznab responses, `SYNC_ENABLED=false`, `MIN_COUNT=0`,
`LOGIN_ENABLED=false`, synthetic credentials only. `VmRSS` read from
`/proc/<pid>/status`, five samples per phase, three independent runs; the value
below is the median with the observed range.

| Phase | Workload | RSS |
| --- | --- | --- |
| Idle | No requests | 10.5 MB (10,672–10,756 KB) |
| After config probes with mocks | Sonarr/Radarr/TMDB health, qBittorrent and Transmission login, Jackett/Prowlarr checks | 11.6 MB (11,428–11,832 KB) |
| Under proxy load | 2,000 Torznab queries, concurrency 16, 2,000 distinct `q` values | 16.6 MB (16,652–17,224 KB) |

The application logs contained none of the synthetic API keys, usernames,
passwords, cookies, or session ids. No real credential, live service, NAS path,
or `/mnt/user` write was used.

### Remaining deviations

- The GitHub version comparison uses the Java Maven project version `3.4.7`
  being replaced, matching the Java build's own comparison.
- The Java `validStatus` example pagination path returns an empty page instead
  of throwing `subList` (deliberate safety deviation).
- Java's Caffeine cache internals remain out of scope. The Charon downloader
  routes are not a deviation: Java v3.1.0 removed them (see the Charon note
  above).
- Probe/login timeouts for the shared downloader clients are bounded by
  `REQUEST_TIMEOUT_SECS` (30 s) rather than Java's 15-minute RestTemplate.
- No live A/B was performed against a real Sonarr/Radarr/TMDB/downloader or the
  NAS service; all probes and loads used local mocks.

## Final admin, CLI, pagination, timeout and version phase (2026-11-03)

Commit `c14c001` fixes the admin credential policy, adds the
operator CLI, makes pagination non-destructive, exposes bounded timeouts, and
points the version check at this repository. It supersedes the corresponding
earlier deviations above.

### Admin credentials (final policy)

- A fresh database with no `system_user` rows receives `jproxy` /
  `jproxy@2023`, enabled, matching Java. `ADMIN_USERNAME` / `ADMIN_PASSWORD`
  override the defaults for that first insert only.
- The stored value is uppercase `MD5(MD5(password))`, the format Java uses for
  a value hashed once by the compiled UI and once by the service.
  `ADMIN_PASSWORD` and CLI stdin are interpreted as the plaintext password;
  callers that already hold the UI-submitted MD5 must hash it once before
  providing it.
- Existing `system_user` rows are preserved exactly. A migrated Java database
  whose account is `inscripoem` is never renamed, reset, or duplicated, and the
  default `jproxy` row is not added beside it. The SQL seed no longer contains
  a user insert; `db::seed_first_run_admin` performs one conditional insert.
- `LOGIN_ENABLED` now defaults to `true`, matching
  `application-prod.yml` (`${LOGIN_ENABLED:true}`). The admin UI/API remain
  LAN-accessible and require login; the Torznab routes and `/health` remain
  public.
- There is no setup wizard, setup token, secret file, or forced first-login
  change.
- Startup logs one warning when the default credential hash is still stored
  and the listener is bound to a non-loopback address. It never logs the
  password, hash, or environment value.

### Operator CLI

`jproxy-rs admin|config|sync|doctor|version` runs without starting the HTTP
server and opens `DATABASE_PATH` directly, so it works through `docker exec` or
SSH. All failures are explicit and non-zero.

- `admin set-password [--username <name>] --stdin` creates or updates an
  account and stores the Java-compatible hash; the value is never printed. With
  no explicit name it uses `ADMIN_USERNAME`, the sole existing account, then
  `jproxy`.
- `admin reset-password --stdin` resets the sole existing account and refuses
  an empty or ambiguous user table. This is the supported path for a migrated
  `inscripoem` account.
- `config get|set|list` reads and writes `system_config`. Secret values
  (`sonarrApikey`, `radarrApikey`, `tmdbApikey`, `qbittorrentPassword`,
  `transmissionPassword`) are masked unless `--reveal` is passed. `set`
  accepts `--stdin` or `--file` and only whitelisted keys.
- `sync --kind sonarr|radarr|tmdb|rules|all` runs one pass, bypassing the
  daemon `SYNC_ENABLED`/`SYNC_INTERVAL` gates.
- `doctor` checks the database, invalid non-empty config rows, format tokens,
  the clean-title regex, and configured upstream reachability. It prints key
  names and statuses only and exits non-zero on problems.
- `version` prints the crate version.

### Pagination

- `current` or `pageSize` below 1, and non-numeric values, return HTTP 400.
- A valid page beyond the end returns HTTP 200 with the requested
  `current`/`pageSize`, the real `total`, and an empty `list`, for both filtered
  and unfiltered queries. It never resets to page one.
- The Java filtered example path can throw `IndexOutOfBoundsException` from
  `subList`; this service returns the empty page instead (deliberate safety
  deviation). MyBatis-Plus `overflow: true` page-one restart is also not
  reproduced.
- `pageSize` above 1000 is capped, matching the MyBatis limit.

### Timeouts

- `PROBE_CONNECT_TIMEOUT_SECS` (default 6) and `PROBE_READ_TIMEOUT_SECS`
  (default 12) configure the live configuration probe client.
- `DOWNLOADER_REQUEST_TIMEOUT_SECS` (default 30) configures qBittorrent and
  Transmission login/rename calls. Downloader clients no longer share the
  indexer request timeout.
- Zero, negative, and non-numeric values are rejected at startup. Retry and
  backoff for indexer requests remain bounded.

### Version

- `/api/system/config/version` reports `CARGO_PKG_VERSION`. The package
  version was `0.1.0` at `c14c001` and became `0.1.1` at `c40b382`.
  Earlier builds used the Java version `3.4.7`.
- `VERSION_CHECK_URL` defaults to
  `https://api.github.com/repos/inscripoem/jproxy-rs/releases/latest`. A
  missing release (404), failed request, timeout, or unparseable response
  returns the local version. No repository or release was created for this
  phase.

### Verification

- `nix develop --command cargo fmt --check`: pass.
- `nix develop --command cargo clippy --all-targets -- -D warnings`: pass.
- `nix develop --command cargo test`: **165 passed, 0 failed** — 89 unit, 22
  admin, 9 CLI, 5 downloader, 10 parity, 3 real-data, 7 rename, 14 sync, 6
  upstream-error. New coverage: first-run seed and explicit/environment
  override, existing-user preservation, CLI admin/config/sync/doctor behavior,
  secret masking, malformed page parameters, out-of-range pages across rule/
  title/TMDB/example endpoints, timeout parsing, probe read timeout, and the
  own-repo version endpoint.
- `nix develop --command cargo build --release`: pass; binary 9.1 MB.

### Remaining deviations

- The Charon downloader routes are absent by design, not a missing feature:
  Java v3.1.0 removed them and replaced them with direct qBittorrent rename
  (see the Charon note above).
- No live A/B of admin login/CRUD, CLI commands, pagination, or timeouts was
  performed against the Java service or the NAS database. Verification used
  the in-process router, temporary SQLite databases, child-process CLI runs,
  and local mock upstreams.
- The page-one overflow restart and the `subList` exception are intentionally
  not reproduced, as documented above.
- Java's Caffeine cache internals remain out of scope.

## UDS control channel and full admin CLI phase (2026-11-03)

Commit `de3e873` extended the earlier offline CLI. See the [CLI guide](docs/cli.md)
for current usage and the limitations of configuration output.

This phase adds an operator control plane; the Java reference has no Unix
socket or job API, so nothing here replaces or removes a Java behavior. The
existing TCP router, Web UI login/JWT rules, admin handlers, proxy routes,
sync/rename tasks, and response shapes are unchanged.

### Implemented

- `src/control.rs` serves the same Axum router on a Unix-domain socket.
  - `CONTROL_SOCKET` defaults to `/tmp/jproxy/control.sock`. The parent
    directory is created `0700` when absent; the socket, `token`,
    `runtime.json`, and `control.lock` are `0600`.
  - A 32-byte random token is base64url-encoded into `<socket-dir>/token`.
    `runtime.json` records `socket`, `pid`, `version`, `token_file`,
    `started_at`, and the peer policy, never the token.
  - Startup takes an exclusive `flock` on `control.lock`. A pre-existing socket
    is removed only after a failed connect probe; a live listener is never
    unlinked. Graceful shutdown removes the socket, token, and runtime file.
  - Linux `SO_PEERCRED` (and `getpeereid` on other Unix systems) restricts
    access to the service UID and root. Missing peer credentials are rejected.
  - Socket paths of 107 bytes or more are rejected before binding.
- UDS authentication middleware maps `X-Control-Token` or
  `Authorization: Bearer <control token>` to an admin principal
  (`auth::ControlPrincipal`) and strips the credential headers. The TCP
  listener never inserts that principal, so the control token cannot
  authenticate an admin route there, and `/api/control/**` returns `403` over
  TCP even with a valid Web UI JWT.
- Control endpoints: `GET /api/control/status`, `POST /api/control/reload`,
  `POST /api/control/sync?kind=sonarr|radarr|tmdb|rules|all`,
  `POST /api/control/rename?kind=sonarr|radarr[&dry_run=true]`,
  `POST /api/control/login?client=qbittorrent|transmission`, and
  `GET|POST /api/control/jobs`, `GET /api/control/jobs/{id}`,
  `GET /api/control/jobs/{id}/events` (SSE), `POST /api/control/jobs/{id}/cancel`.
  Sync, rename, and login return a job id; jobs retain at most 200 events and
  report dropped events.
- Status reports version, PID, uptime, config validity (key names only),
  sync gates, downloader configuration/login state, cache entries, job counts,
  and control metadata without secrets.
- Rename dry-run is read-only: it fetches history and, when file renaming is
  enabled, lists qBittorrent files to report planned torrent/file counts. No
  rename endpoint is called. A real pass was refactored onto the same file
  planning helpers without changing behavior.
- `src/cli.rs` now covers the admin UI surface over UDS: `status`,
  `healthcheck`, `version`, `config get|set|list`, `rules`, `titles`,
  `examples`, `tmdb`, `cache`, `sync`, `rename`, `login`, `jobs`, and `doctor`.
  Global options are `--socket`, `--token-file`, `--runtime-file`, `--timeout`,
  `--json`, `--no-color`, and `--offline`. Exit codes are `0` success, `2`
  usage, `3` connection, `4` authentication, `5` server, and `6` version
  mismatch. Results go to stdout; progress/logs go to stderr.
- Secrets are read from stdin or `--file`, never argv. `config get|list` mask
  the five credential keys in text mode unless `--reveal` is specified.
  The original checks missed the [JSON output exception](#documentation-audit).
  Removal and cache clearing require `--yes`.
- `admin` remains the explicit offline recovery path and refuses to run while a
  control socket is live unless `--offline` is passed. `config`, `sync`, and
  `doctor` fall back to direct database access with a stderr notice when
  no socket exists. A reachable socket with invalid authentication is an
  error. The explicit `--offline` option selects direct access.
- `Dockerfile` creates `/control` (`0700`, UID 65532), sets
  `CONTROL_SOCKET=/control/control.sock`, and declares it a volume. The image
  remains non-root.

### Verification

All verification used release/debug binaries built from this worktree,
temporary SQLite databases, temporary sockets, child-process CLI runs, and
loopback mocks. No NAS, Java service, or real downloader was contacted.

- `nix develop --command cargo fmt --check`: pass.
- `nix develop --command cargo clippy --all-targets -- -D warnings`: pass.
- `nix develop --command cargo test`: **175 passed, 0 failed** — 89 unit, 22
  admin, 9 CLI, 5 downloader, 10 parity, 3 real-data, 7 rename, 14 sync, 6
  upstream-error, and 10 control. New control coverage: token auth on UDS,
  TCP rejecting the control token and control endpoints, stale-socket cleanup
  and live-lock refusal, status/reload, admin rule CRUD through the control
  token, sync job + SSE, job cancellation, downloader login and rename dry-run
  with no downloader mutation, CLI exit codes (0/2/3/4/5/6), the online
  command surface, examples/rules writes over stdin, and the explicit offline
  config fallback.
- `nix develop --command cargo build --release`: pass.

### Resource measurements

Measured on this host with the release binary (`strip`, `opt-level=z`), a
temporary database, a local Python Torznab mock, and `SYNC_ENABLED=false`:

| Phase | RSS |
| --- | ---: |
| Idle after startup | 11.8 MB |
| After 600 control `status` requests at concurrency 8 | 13.1 MB |
| After 1,200 proxy queries at concurrency 16, 1,000 result-cache entries | 21.5 MB |

These are synthetic, local-mock measurements; no live A/B or NAS measurement
was performed.

### Deviations and assumptions for this phase

- The UDS control channel, `/api/control/**`, job ids, SSE, and the expanded
  CLI are project extensions. They are not Java parity behavior and do not
  change any Java-compatible endpoint.
- The TCP Web UI listener does not serve the control endpoints. This is
  deliberate: the control token must not become a second Web UI authentication
  mechanism.
- Job cancellation is cooperative. Cancelling drops the running Rust future;
  an HTTP request already accepted by a downloader may still take effect
  remotely. Job status becomes `cancelled` locally.
- Rename dry-run reports planned counts, not a downloader-validated rename. It
  avoids all mutating qBittorrent/Transmission calls.
- Peer-credential checking is native to Unix. Non-Linux Unix uses
  `getpeereid`; if the platform cannot report peer credentials, control
  requests are rejected rather than allowed.
- The parent directory is forced to `0700` only when the service creates it or
  when it is the default `/tmp/jproxy`; a caller-supplied existing shared
  directory is left with its own mode.
- `CONTROL_RUNTIME_FILE` is CLI-only. The server always writes
  `runtime.json`, `token`, and `control.lock` beside the configured socket.
- The CLI compares `runtime.json`'s version with its own crate version and
  exits `6` on mismatch. An explicit `--socket` without readable runtime
  metadata skips that check.

## Documentation audit

On 2026-12-13 the documentation was checked against `v0.1.1` (`c40b382`).
The following checks used a fresh Cargo target directory, temporary SQLite
databases, synthetic settings and loopback servers. No production service
or NAS was involved.

- Formatting, Clippy with `--all-targets -- -D warnings` and the release
  build passed. All 176 tests passed.
- The four Torznab examples in each README forwarded `t=caps` to the expected
  Prowlarr or Jackett path on a local mock. The Compose examples passed
  `docker compose config --quiet`. This did not deploy a container.
- The release binary accepted a 106-byte Unix socket path and rejected a
  107-byte path. With `SYNC_INTERVAL=0`, it reported synchronization disabled.
- **Open issue in v0.1.1.** With a synthetic sensitive setting, the text
  form of `config list` masked the value. The JSON form returned it without
  `--reveal` in both online and offline modes. See the
  [follow-up fix and tests](#cli-configuration-masking).

The audit itself covered documentation only. The live comparisons listed
under [release status](#release-status) were later addressed by the sandbox
comparison and the v0.1.3 fixes; that section records the current state.

## CLI configuration masking

**Released in v0.1.2.** In [commit `51aa5b7`](https://github.com/inscripoem/jproxy-rs/commit/51aa5b76565cbe85394aae9c7e57f746a5d30d56),
the [CLI](src/cli.rs#L1073-L1112) applies the same masking policy to rows received over the Unix socket
and rows read from SQLite before formatting text or JSON. Only `--reveal`
opts out. This change affects CLI output only. It leaves the admin API and
stored values unchanged. The published v0.1.1 binary still has the issue.

[Offline tests](tests/cli.rs#L260-L291) and the
[online test](tests/control.rs#L915-L934) cover the five sensitive settings,
normal fields, missing and empty values, row order, metadata and explicit
disclosure. The tests use synthetic data. Separate checks against a temporary
database also exercise automatic offline fallback, both positions of
`--json`, and unchanged stored rows.

The pinned Nix shell passed formatting, Clippy for all targets with
warnings denied, all 179 tests (three new) and the release build. The
independent checks above passed with both debug and release binaries.
