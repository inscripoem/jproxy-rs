# Development

[Quick start](../README.md) · [CLI](cli.md) · [How it works](internals.md)

## Build and test

From the repository root, use the pinned Nix development shell for Rust
commands. It includes Cargo, Rust, Clippy, rustfmt, pkg-config and SQLite.

```sh
nix develop --command cargo fmt --check
nix develop --command cargo clippy --all-targets -- -D warnings
nix develop --command cargo test
nix develop --command cargo build --release
```

The release executable is `target/release/jproxy-rs`. For a focused test,
run `nix develop --command cargo test --test parity`. The integration tests
use temporary databases, local HTTP servers and Unix sockets.

| Area | Code | Tests |
| --- | --- | --- |
| Proxy routing, search and XML | `src/app.rs`, `src/query.rs`, `src/search.rs`, `src/torznab.rs` | [Parity](../tests/parity.rs) |
| Formatting and rule matching | `src/formatting.rs`, `src/rules.rs`, `src/text.rs` | [Reference data](../tests/real_data.rs) |
| Configuration and admin UI | `src/admin.rs`, `src/admin_db.rs`, `src/config.rs`, `src/probe.rs` | [Admin](../tests/admin.rs) |
| Sync and scheduling | `src/sync.rs`, `src/schedule.rs` | [Sync](../tests/sync.rs) |
| Downloads | `src/downloader.rs`, `src/rename.rs` | [Downloaders](../tests/downloaders.rs), [rename](../tests/rename.rs) |
| Upstream HTTP and cache | `src/upstream.rs`, `src/cache.rs` | [Upstream errors](../tests/upstream_errors.rs) |
| CLI and Unix socket | `src/main.rs`, `src/cli.rs`, `src/control.rs` | [CLI](../tests/cli.rs), [control](../tests/control.rs) |

## Run from source

Choose a Prowlarr or Jackett address reachable from the host. The following
example uses a local database and listens on loopback. Set `ADMIN_PASSWORD`
in the environment before starting with an empty database.

```sh
export PROWLARR_URL=http://127.0.0.1:9696
export DATABASE_PATH=./local-dev.db
export LISTEN_ADDR=127.0.0.1:9117
export SYNC_ENABLED=false
target/release/jproxy-rs
```

The binary reads `admin_dist/` relative to the working directory unless you
set `ADMIN_UI_DIR`. To rebuild the UI, run `scripts/build-admin-ui.sh`. It
uses its own devenv shell. Follow the [UI build notes](../admin-ui/README.md)
and keep the license and notice alongside the compiled files.

## Local integration

`scripts/run-local.sh` builds the release binary if needed and uses the
local defaults shown above. Set `PROWLARR_URL` or `JACKETT_URL` before
running it. Pass `--build` to rebuild.

To compare Java and Rust, point both at the same Prowlarr instance and
use separate database copies with identical reference data. Set
`PROWLARR_API_KEY` in the environment, then run
[`scripts/compare.sh`](../scripts/compare.sh). It compares HTTP status,
the count of extracted item titles and the sorted titles for each Sonarr
and Radarr query. Changes to result order or other XML fields can go
undetected. Any detected difference produces a nonzero exit code. Override
`JAVA_URL`, `RUST_URL`, `INDEXER_ID` or `QUERIES_FILE` to change the comparison. Without the key, the script
makes no live request.

### Test data

[Parity tests](../tests/parity.rs) replay synthetic Torznab responses from
`fixtures/torznab/`. The reference database in `fixtures/jproxy-live.db`
was produced by [the export script](../scripts/export-fixtures.sh)
using `sqlite3 -readonly`. Running the test suite needs no live export.
The export command contacts the specified SSH host and writes a local
database. Use a separate output path when reviewing a new export.

```text
nix develop --command scripts/export-fixtures.sh [user@host] [remote.db] [output]
```

The fixture contains no `system_config`/`system_user` tables. Its row counts
match the live `SELECT count(*)` values recorded at export time
(`sonarr_title` 46, `radarr_title` 1535, `sonarr_rule` 90, `radarr_rule` 38,
`tmdb_title` 20). `tests/real_data.rs` asserts them. Library titles are
replaced with synthetic placeholders during export. The only real titles
retained are the public works asserted by that test (`Jackie Chan Adventures`
and `The Fifth Element`, plus their TMDB alternates).

## Container image

Run `docker build -t jproxy-rs .` to build a local image. The
[Dockerfile](../Dockerfile) copies the release binary and compiled UI into
a non-root distroless image. The Linux x86-64 [container workflow](../.github/workflows/container.yml)
publishes to GHCR on version tags and manual runs. Stable releases have
`X.Y.Z`, `X.Y`, `latest` and `sha-<short>` tags.

To update a pinned deployment, change the tag in your Compose file, then run
`docker compose pull jproxy` and `docker compose up -d jproxy`. The `latest`
tag can move between releases.

## Measurements and compatibility

The [baseline measurements](../PARITY_REPORT.md#resource-measurements)
and [later control-channel measurements](../PARITY_REPORT.md#resource-measurements-4)
use local mock services. Read the workload and cache size alongside each
memory figure. The figures capture resident memory at sample time. Peaks can be higher.

See the [milestone criteria](../PARITY.md#acceptance) and
[chronological report](../PARITY_REPORT.md) for the Java comparison.
Later entries supersede earlier observations where the implementation changed.
