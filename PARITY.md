# Java compatibility and acceptance

[Quick start](README.md) · [Evidence by phase](PARITY_REPORT.md) · [Build and test](docs/development.md)

The 0.1.x goal is to preserve the behavior of Java JProxy 3.4.7. The proxy,
sync jobs, downloaders, admin UI and command line shipped together in
[v0.1.0](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0).
[v0.1.1](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.1)
updated the admin UI branding. [v0.1.2](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.2)
fixes credential masking in CLI JSON listings.

**Live acceptance is partial.** The recorded query comparison passed all
12 cases. The project still lacks a live comparison of sync writes, admin
changes and downloader operations. See [Acceptance](#acceptance) before
using the release as a replacement for a running Java instance.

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
| Compare live Torznab queries | 12 of 12 matched in the [v0.1.0 comparison](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.0). |
| Compare sync writes | A [read-only source check](PARITY_REPORT.md#live-read-only-sync-check-2026-11-03) wrote to a local copy. A comparison of Java and Rust writes remains open. |
| Compare admin and downloader operations | Local tests cover login, edits, session handling and renames. Live comparisons remain open. |
| Run the Rust checks | [v0.1.2](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.2) passed formatting, Clippy with all targets and warnings denied, 179 tests and the release build. |
| Measure idle, post-sync and query memory | [Initial measurements](PARITY_REPORT.md#resource-measurements) cover all three. The [complete service](PARITY_REPORT.md#resource-measurements-4) used 11.8 MB idle and 21.5 MB under simulated query load. |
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
establish live acceptance.
