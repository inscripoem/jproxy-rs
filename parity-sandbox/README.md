# Parity sandbox

Isolated Java-vs-Rust comparison for JProxy. The harness runs:

- Java `luckypuppy514/jproxy:v3.4.7`
- Rust `ghcr.io/inscripoem/jproxy-rs:0.1.3`

on a dedicated Docker network (`jproxy-parity`) against a deterministic local
mock for Sonarr, Radarr, Prowlarr/Jackett Torznab, TMDB, qBittorrent,
Transmission and the rule source. No NAS endpoint, `/mnt/user` mount or real
credential is used. Configuration values and database rows are synthetic.

## Run

Requirements: local Docker with the two images pulled and `wget`-free test
dependencies (Python 3 standard library only). Generate `fixtures/base-jproxy.db`
first if it is missing (it is gitignored) by starting the Java image once with an
empty `/app/database` mount and copying `/app/database/jproxy.db`. The
`system_config` rows are then overridden per scenario by `harness.py`.

```sh
cd parity-sandbox
python3 run_parity.py
```

The runner writes:

- `reports/parity-results.json` — every comparison and raw detail
- `reports/parity-report.md` — readable summary and memory table
- `work/memory-results.json` — raw memory samples

The Radarr rename comparison waits for the next wall-clock minute tick for each
service, so a full run takes several minutes.

Override `JAVA_IMAGE` or `RUST_IMAGE` to test a local build. A Nix-built Rust
binary can replace `/usr/local/bin/jproxy-rs` in the base image and run with
`RUST_NEEDS_NIX=1` to bind-mount `/nix/store`:

```sh
RUST_IMAGE=jproxy-rs:parity-fix RUST_NEEDS_NIX=1 python3 run_parity.py
```

The pre-fix v0.1.2 baseline reports are kept in `reports/v0.1.2-baseline/`.

## Layout

- `harness.py` — Docker lifecycle, database seeding, HTTP helpers
- `mock_server.py` — deterministic upstream mock and request log
- `run_parity.py` — all comparison phases
- `fixtures/` — upstream responses and copied Java rule source files
- `reports/` — latest generated results and `v0.1.2-baseline/`
- `work/` — temporary databases and logs (gitignored)
