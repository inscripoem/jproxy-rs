# Command line

[Quick start](../README.md) · [Configuration](configuration.md) · [API](api.md)

Run the CLI in the same container as the server. From the directory with
your Compose file, check the service and inspect recent jobs with these commands.

```sh
docker compose exec jproxy jproxy-rs status
docker compose exec jproxy jproxy-rs healthcheck
docker compose exec jproxy jproxy-rs jobs list
```

The examples below use the binary directly. In Compose, prefix each online
command with `docker compose exec jproxy`. Files and paths must be accessible
inside the container. Use `docker compose exec -T` when piping data to stdin.

## Configuration and diagnostics

```sh
jproxy-rs version
jproxy-rs doctor
jproxy-rs config list
jproxy-rs config get sonarrUrl
jproxy-rs config set cleanTitleRegex --file ./clean-title-regex.txt
```

Use the [database setting names](configuration.md#database-settings) with
`config`. Supply values via `--stdin` or `--file`. The commands read stored
rows. An environment variable can override the value the server actually uses.

In builds containing the masking fix, `config list` and `config list --json`
both replace nonempty Sonarr, Radarr and TMDB API keys and qBittorrent and
Transmission passwords with `********`. This applies online and offline.
Empty strings stay empty and missing values stay omitted. Use `--reveal`
only when you intend to display the stored values. Keep that output private.

> [!WARNING]
> The published `v0.1.1` CLI predates this fix. Its JSON listing can expose
> credentials even without `--reveal`. Use plain `config list` with that
> release. Masking is performed by the CLI, so check the binary you run.

Online `config get`, `list` and `set` read the same settings as the web UI.
That read can trigger a Sonarr rename. Online `config set` sends the full
settings list for validation, which can contact the configured services.

| Command | Connected to the running server | Offline |
| --- | --- | --- |
| `doctor` | Checks the control channel, server health and invalid settings | Opens SQLite, checks formats and tests configured service addresses |
| `config set` | Saves through the admin API and reloads settings | Writes the selected database row directly |
| `sync` | Submits a job subject to the server's sync settings | Explicitly enables one pass, even if automatic sync is disabled |

## Sync, login and rename

```sh
jproxy-rs sync --kind sonarr
jproxy-rs sync --kind rules --no-wait
jproxy-rs login --client qbittorrent
jproxy-rs rename --kind sonarr --dry-run
```

| Command | Choices |
| --- | --- |
| `sync --kind` | `sonarr`, `radarr`, `tmdb`, `rules`, `all` |
| `login --client` | `qbittorrent`, `transmission` |
| `rename --kind` | `sonarr`, `radarr` |

A completed sync job can report a skipped step when sync is disabled, the
service is unconfigured or a previous attempt was too recent. Check the
job events for the number of rows processed.

A dry run reads download history and can list qBittorrent files. It reports
planned counts without sending rename requests. Omitting `--dry-run` applies
renames immediately. A dry run does not suspend scheduled tasks.

Online jobs report progress until they finish. Add `--no-wait` to get the
job ID immediately. Use that ID in place of `<id>` below. Cancelling a job
cannot undo requests a downloader has already accepted.

```text
jproxy-rs jobs list
jproxy-rs jobs show <id>
jproxy-rs jobs watch <id>
jproxy-rs jobs cancel <id>
```

## Rules, titles and examples

Replace `sonarr` with `radarr` to work with movies. Use `list` to find an
ID before editing an entry. Commands with `--yes` apply destructive changes.

```text
jproxy-rs rules sonarr list
jproxy-rs rules sonarr get <id>
jproxy-rs rules sonarr add --file ./rule.json
jproxy-rs rules sonarr update <id> --file ./rule.json
jproxy-rs rules sonarr remove <id> --yes
jproxy-rs rules sonarr enable <id>
jproxy-rs rules sonarr disable <id>
jproxy-rs rules sonarr export --file ./sonarr-rules.json
jproxy-rs rules sonarr import --file ./sonarr-rules.json
jproxy-rs titles sonarr list
jproxy-rs titles sonarr remove <id> --yes
jproxy-rs titles sonarr sync
jproxy-rs examples sonarr list
printf '%s\n' "Synthetic Show S01E01" | jproxy-rs examples sonarr add --stdin
jproxy-rs examples sonarr remove <hash> --yes
jproxy-rs tmdb list
jproxy-rs tmdb add --file ./tmdb-title.json
jproxy-rs tmdb remove <id> --yes
jproxy-rs tmdb sync
```

## Cache

```sh
jproxy-rs cache list
jproxy-rs cache clear indexer_result --yes
```

Clearing `indexer_result` discards cached Torznab responses. Clearing
`system_config` reloads the database settings, keeping environment overrides.

## Recover an admin account

Stop the server and point `DATABASE_PATH` at the database you want to edit.
Both commands read the new password from standard input. Pipe it from a
trusted source. Avoid putting it on the command line.

```text
jproxy-rs admin reset-password --stdin
jproxy-rs admin set-password --username <name> --stdin
```

`reset-password` updates the sole existing account and fails on an empty or
ambiguous user table. `set-password` can create or update the named account.
Without `--username` it uses `ADMIN_USERNAME`, then the sole existing account,
then `jproxy`. For Compose, stop the service first and run the recovery command
against the same volume. The image already uses `jproxy-rs` as its entrypoint.

```text
docker compose run --rm -T jproxy admin reset-password --stdin
```

## Connections and exit codes

Online commands use the server's Unix socket and the same handlers as the
admin UI. `admin` always opens the database and refuses to edit it while a
live control socket exists unless you explicitly pass `--offline`.

If no control socket exists, `config`, `sync` and `doctor` can use the
database directly. The CLI announces this on stderr. A reachable socket
with invalid credentials or permissions results in an error.

Set `DATABASE_PATH` before an offline command. Opening a missing database
can create a new one. Do not run offline writes against a running service.

| Global option | Purpose |
| --- | --- |
| `--socket <path>` | Select a socket. Defaults to `CONTROL_SOCKET` when set. |
| `--runtime-file <path>` | Locate server metadata. Also settable with `CONTROL_RUNTIME_FILE`. |
| `--token-file <path>` | Supply the path to the server's control token. |
| `--timeout <seconds>` | Set a positive request timeout. Defaults to 30 seconds. |
| `--json` | Request machine-readable output where supported. See the [configuration warning](#configuration-and-diagnostics). |
| `--no-color` | Disable terminal coloring. |
| `--offline` | Select offline access for commands that support it. |

Results go to stdout. Progress and logs go to stderr. Exit codes are
`0` success, `2` usage error, `3` connection failure, `4` authentication
failure, `5` server error and `6` CLI/server version mismatch.

## Socket access

The standalone server listens on `/tmp/jproxy/control.sock` by default.
The Docker image uses `/control/control.sock`. The socket, control token,
`runtime.json` and `control.lock` have mode `0600`. New socket directories
have mode `0700`. The runtime file identifies the socket, process, version,
start time and token file path.

The server accepts the service UID or root. It checks peer credentials with
`SO_PEERCRED` on Linux or `getpeereid` on other supported Unix systems.
Use the container's default user (UID 65532) for `docker exec`. The TCP
listener rejects local control requests even with an admin session.

If startup fails, check the socket path length (fewer than 107 bytes) and
whether another process holds `control.lock`. On restart the server probes
any leftover socket and removes it only when no listener answers.
