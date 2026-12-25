# Java compatibility and acceptance

[Quick start](README.md) · [Evidence by phase](PARITY_REPORT.md) · [Build and test](docs/development.md)

The 0.1.x goal is to preserve the behavior of Java JProxy 3.4.7. The proxy,
sync jobs, downloaders, admin UI and command line shipped together in
[v0.1.0](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0).
[v0.1.1](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.1)
updated the admin UI branding. [v0.1.2](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.2)
fixed credential masking in CLI JSON listings.
[v0.1.3](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.3) closed
the parity work: it fixes the explicit-id TMDB insert and records BCP-47
subtitle tag preservation as an accepted deviation.

**Project closed on 2026-12-25.** Acceptance rests on three records:

- All 12 live query comparisons matched in the
  [v0.1.0 comparison](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0).
- The [sandbox A/B comparison](PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23)
  against Java v3.4.7 matched sync writes, admin operations and Torznab
  proxying on synthetic mocks. Its two findings are closed in v0.1.3; the
  remaining differences are documented pagination, error-body, error-text and
  XML serialization cases.
- The NAS ran jproxy-rs in production from 2026-11-03: v0.1.1 without
  restarts until 2026-12-23, then v0.1.2 and v0.1.3. The v0.1.3 upgrade on
  2026-12-25 followed a timestamped SQLite backup; `/health` reports `0.1.3`
  and `database: ok`, with `RestartCount=0` and scheduled syncs continuing.

No A/B ran against the NAS services or real downloaders. Running both
implementations side by side against the live library would duplicate renames
and database writes without adding evidence, so production presence plus the
sandbox comparison is the accepted basis. See [Acceptance](#acceptance).

## Scope

The project was built in two stages. Both stages are included in the release.
The original memory budgets were 30–45 MB of resident memory for the proxy
and sync jobs, and less than 100 MB for the complete service.

| Area | Behavior to preserve | Evidence |
| --- | --- | --- |
| Torznab proxy | Four Sonarr and Radarr routes, query parameters, alternate titles, merged pages and formatted XML | [Search tests](tests/parity.rs) |
| Upstream requests | Concurrency limit, backoff, failure handling and partial results | [Upstream tests](tests/upstream_errors.rs) |
| Synchronization | Scheduled and on-demand title sync, TMDB translations, rule sources and cache invalidation | [Sync tests](tests/sync.rs) and [reference data](tests/real_data.rs) |
| Downloaders | qBittorrent and Transmission sessions, history-based torrent renames and optional qBittorrent file renames | [Login tests](tests/downloaders.rs) and [rename tests](tests/rename.rs) |
| Administration | Web UI, login, rule and title management, live settings validation, reload and cache controls | [Admin tests](tests/admin.rs) |
| Local operations | Offline administration, Unix socket, queued jobs, progress, cancellation and rename previews | [CLI tests](tests/cli.rs) and [control tests](tests/control.rs) |

The local CLI and control socket extend the Java feature set. Java removed
the Charon reverse proxy in [v3.1.0](https://github.com/LuckyPuppy514/jproxy/commit/d3480bd).
Both implementations now contact downloaders directly.

## Current behavior

- [Search and formatting](docs/internals.md#searches) follow the Java query
  order, including repeated titles. `MIN_COUNT` controls the last request's
  season and episode parameters. It does not limit the number of queries.
- [Scheduled tasks](docs/internals.md#schedule) run at fixed local clock
  times. The title sync interval limits repeated attempts. Downloader
  login and rename jobs run independently of the sync settings.
- [Configuration](docs/configuration.md) uses environment overrides, then
  stored settings, then built-in defaults. Saving settings or clearing
  `system_config` reloads them while the service is running.
- [Migration differences](docs/migration.md#differences-worth-checking)
  include regex support, pagination, timeouts and cache eviction.
  [Upstream errors](docs/internals.md#upstream-errors) and
  [sync failures](docs/internals.md#on-demand-synchronization) can leave
  partial results available to the caller.

## Acceptance

| Criterion | Recorded result |
| --- | --- |
| Compare the feature set with the Java source | [Source review](PARITY_REPORT.md#strict-java-source-alignment-phase-2026-11-03) and subsequent fixes are recorded. |
| Compare live Torznab queries | 12 of 12 matched in the [v0.1.0 comparison](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0). The [2026-12-23 sandbox comparison](PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23) also matched Sonarr and Radarr responses semantically on synthetic mocks. |
| Compare sync writes | A [read-only source check](PARITY_REPORT.md#live-read-only-sync-check-2026-11-03) wrote to a local copy. The [sandbox A/B](PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23) matched initial and upsert title/rule sync, TMDB lookup, upstream requests and stored rows between Java and Rust. |
| Compare admin and downloader operations | The [sandbox A/B](PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23) matched admin auth, config validation probes, cache and CRUD after fixing explicit-id TMDB inserts; downloader login and rename matched except BCP-47 subtitle-tag preservation, now an accepted documented deviation. |
| Run in production on the NAS | `servarr-jproxy` ran v0.1.1 from 2026-11-03 to 2026-12-23 with zero restarts, then v0.1.2 and v0.1.3. The v0.1.3 upgrade on 2026-12-25 followed a timestamped backup; `/health` reports `0.1.3` and `database: ok`, `RestartCount=0`, and scheduled syncs continue. |
| Run the Rust checks | [v0.1.3](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.3) passed formatting, Clippy with all targets and warnings denied, 181 tests and the release build. [v0.1.2](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.2) passed the same gates with 179 tests. |
| Measure idle, post-sync and query memory | [Initial measurements](PARITY_REPORT.md#resource-measurements) cover all three. The [complete service](PARITY_REPORT.md#resource-measurements-4) used 11.8 MB idle and 21.5 MB under simulated query load. The [sandbox benchmark](PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23) measured Java and Rust under the same load (`JAVA_OPTS=-Xms512m -Xmx512m`); see the report for per-stage MiB figures. |
| Keep credentials out of logs, fixtures and test output | Use synthetic data and the [CLI precautions](docs/cli.md#configuration-and-diagnostics). The [JSON masking fix](PARITY_REPORT.md#cli-configuration-masking) shipped in v0.1.2. |
| Record changes and review the report before merging extra features | The [report](PARITY_REPORT.md) records the implementation and tests. Release tags establish what shipped. They do not establish who reviewed it. |

## Process

The original split between `main` and `features/full-parity` is historical.
For follow-up work, preserve Java behavior unless a deviation is documented
and covered by a test. Run the [verification commands](docs/development.md#build-and-test)
and add the commit, results and any new or resolved differences to the
[report](PARITY_REPORT.md). Keep previous measurements and mark the test
environment for each result.

Seek explicit operator approval before merging or publishing. Live checks
that could change a library, settings or downloads require a separate,
approved environment. A release or passing local tests alone cannot
establish live acceptance. The 2026-12-25 close-out, the v0.1.3 release and
the NAS upgrade were explicitly approved by the operator.
