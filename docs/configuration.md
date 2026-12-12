# Configuration

[Quick start](../README.md) · [Migration](migration.md) · [CLI](cli.md)

Set the indexer address in Compose or under **System → Configure** in the web UI.
Add Sonarr, Radarr and TMDB there when you want to sync titles. You can leave
the downloader fields empty to use search without renaming downloads.

For settings available in both places, the service checks the **environment**
first, then the **SQLite database**, then the **built-in default**. If a change
in the UI appears to have no effect, check the environment of the running
container. Remove the corresponding variable from Compose and recreate the
container to let the UI manage it.

Saving the form tests the submitted addresses and credentials against the
actual services. A successful save or a cache clear for `system_config` reloads
the settings. Tasks skip values marked invalid. See [validation](api.md#saving-settings)
for the checks and [the schedule](internals.md#schedule) for when tasks run.

## Server and storage

The defaults below apply to the standalone binary. The published image sets
`DATABASE_PATH=/data/jproxy.db`, `CONTROL_SOCKET=/control/control.sock` and
`ADMIN_UI_DIR=/app/admin_dist`. Persist `/data`. The image runs as UID 65532,
which needs write access if you bind-mount a host directory.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LISTEN_ADDR` | `0.0.0.0:8117` | HTTP listen socket. |
| `CONTROL_SOCKET` | `/tmp/jproxy/control.sock` | Unix-domain socket for the CLI control channel. The parent directory is created `0700`. The socket and metadata are `0600`. |
| `DATABASE_PATH` | `./jproxy.db` | SQLite file. Missing tables are created. |
| `ADMIN_UI_DIR` | `admin_dist` | Directory containing the compiled admin UI (`index.html` and `assets/`). Missing files return 404. The UI is never fetched at runtime. |
| `VERSION_CHECK_URL` | `https://api.github.com/repos/inscripoem/jproxy-rs/releases/latest` | Release endpoint for `/api/system/config/version`. |

## Web login

Set `ADMIN_PASSWORD` before the first start. With no override the service
uses the upstream default account. The first-run settings apply only when
`system_user` is empty. Changing them later cannot change the login for an
existing database. Use [offline recovery](cli.md#recover-an-admin-account)
if you lose access.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LOGIN_ENABLED` | `true` | Require credentials for `/api/**` admin routes, matching Java's production default. When false, `/api/system/user/login` returns an Anonymous JWT. The UI still needs that token for admin calls. |
| `TOKEN_EXPIRES` | `10080` | Admin JWT lifetime in minutes (seven days). |
| `ADMIN_USERNAME` | `jproxy` | Username for the first-run admin row only. Ignored when `system_user` is non-empty. |
| `ADMIN_PASSWORD` | Java default | Initial password for a new database. Supply it through the environment. |

The login protects the web UI and admin API. The four Torznab routes and
`/health` are public. Keep the service on a trusted network.

## Indexers and media servers

Set at least one indexer address. A request for a provider with no URL
returns HTTP 503. Use addresses reachable from the JProxy-RS container.
For example, `http://sonarr:8989` works when both containers share a network
and the Sonarr service is named `sonarr`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PROWLARR_URL` | `system_config.prowlarrUrl` | Prowlarr base URL. |
| `JACKETT_URL` | `system_config.jackettUrl` | Jackett base URL. |
| `SONARR_URL` | `system_config.sonarrUrl` | Sonarr base URL for title sync. |
| `SONARR_API_KEY` | `system_config.sonarrApikey` | Sonarr API key for sync. Never logged. |
| `RADARR_URL` | `system_config.radarrUrl` | Radarr base URL for title sync. |
| `RADARR_API_KEY` | `system_config.radarrApikey` | Radarr API key for sync. Never logged. |
| `TMDB_URL` | `https://api.themoviedb.org` | TMDB base URL. |
| `TMDB_API_KEY` | `system_config.tmdbApikey` | TMDB API key. Never logged. |
| `SONARR_LANGUAGE_1` | `zh-CN` | First TMDB title language. |
| `SONARR_LANGUAGE_2` | `zh-TW` | Second TMDB title language. |

Sonarr and Radarr use their own API keys for library sync. Enter the Prowlarr
or Jackett key in the Torznab indexer in Sonarr or Radarr. JProxy-RS forwards
it with each request.

## Search and formatting

| Variable | Default | Purpose |
| --- | --- | --- |
| `CLEAN_TITLE_REGEX` | [Built-in pattern](../src/config.rs#L15-L17) | Clean-title punctuation regex. |
| `SONARR_INDEXER_FORMAT` | `{title} {season}{episode} {language}{subtitle}{resolution}{quality}{dynamic_range}{group}` | Sonarr item format. |
| `RADARR_INDEXER_FORMAT` | `{title} {year} {language}{subtitle}{resolution}{quality}{dynamic_range}{group}` | Radarr item format. |
| `MIN_COUNT` | `6` | When a search has more than two steps and earlier steps yield fewer items, omit `season` and `ep` on the last step. Set to `0` to keep those parameters. |

Alternate titles come from the title tables. Formatting rules change the
names in returned results. See [how searches work](internals.md#searches)
for the effect of `limit` and `MIN_COUNT`.

## Synchronization

| Variable | Default | Purpose |
| --- | --- | --- |
| `RULE_SYNC_AUTHORS` | `system_config.ruleSyncAuthors` (`ALL`) | Comma-separated authors or `ALL`. Blank disables rule sync. |
| `RULE_LOCATION` | [Upstream rule directory](../src/config.rs#L22-L23) | Base URL for `author.json` and rule files. Blank disables rule sync. |
| `RULE_LOCATION_BACKUP` | [Backup mirror](../src/config.rs#L24-L25) | Second base URL tried when the primary fails. Blank disables the backup. |
| `SYNC_ENABLED` | `true` | Enable scheduled and on-demand synchronization. |
| `SYNC_INTERVAL` | `3` | Minimum minutes between title sync attempts. A value of `0` disables automatic sync. |
| `ONDEMAND_SYNC_TIMEOUT_SECS` | `30` | Upper bound for one on-demand sync attempt. |

A positive interval limits repeated title and TMDB syncs. Rule sync follows
its own schedule. `SYNC_ENABLED=false` or `SYNC_INTERVAL=0` disables all
three in the server, including web and online CLI requests. The
[offline CLI](cli.md#configuration-and-diagnostics) can still run one pass.
Downloader login and rename tasks run independently.

## Downloaders and renaming

> [!WARNING]
> When a downloader is logged in, scheduled tasks can rename existing
> downloads. Opening the settings page also starts a Sonarr rename pass.
> `RENAME_FILE=false` still permits torrent renames. Leave downloader
> credentials unset if you only want to search.

| Variable | Default | Purpose |
| --- | --- | --- |
| `QBITTORRENT_URL` | `system_config.qbittorrentUrl` | qBittorrent base URL. The client appends `/api/v2/...`. |
| `QBITTORRENT_USERNAME` | `system_config.qbittorrentUsername` | qBittorrent username. Never logged. |
| `QBITTORRENT_PASSWORD` | `system_config.qbittorrentPassword` | qBittorrent password (blank allowed). Never logged. |
| `TRANSMISSION_URL` | `system_config.transmissionUrl` | Full Transmission JSON-RPC URL, normally `http://host:9091/transmission/rpc`. |
| `TRANSMISSION_USERNAME` | `system_config.transmissionUsername` | Transmission username. Never logged. |
| `TRANSMISSION_PASSWORD` | `system_config.transmissionPassword` | Transmission password (blank allowed). Never logged. |
| `SONARR_RENAME_FALLBACK_MINS` | `30` | Sonarr history lookback window in minutes. |
| `RADARR_RENAME_FALLBACK_MINS` | `30` | Radarr history lookback window in minutes. |
| `RENAME_FILE` | `true` | Also rename files inside a qBittorrent torrent after the torrent rename succeeds. Transmission has no file-level rename. |

See [rename behavior](internals.md#rename-tasks) for supported files,
history selection and differences between downloaders.

## Caches

| Variable | Default | Purpose |
| --- | --- | --- |
| `CACHE_EXPIRES` | `4320` | Minutes for title, rule, and formatting caches (after-access). |
| `INDEXER_RESULT_CACHE_EXPIRES` | `15` | Minutes for upstream Torznab XML results (after-create). |
| `CACHE_MAX_ENTRIES` | `1000` | Maximum title-cache entries. |
| `RESULT_CACHE_MAX_ENTRIES` | `1000` | Maximum cached Torznab responses. |

The result cache retains old XML after syncs and settings changes. If you change provider URLs, templates
or rules, clear `indexer_result` to see the new results immediately. Use the
UI or the [cache command](cli.md#cache).

## HTTP timeouts and retries

| Variable | Default | Purpose |
| --- | --- | --- |
| `REQUEST_TIMEOUT_SECS` | `30` | Upstream and sync HTTP timeout. |
| `PROBE_CONNECT_TIMEOUT_SECS` | `6` | Connect timeout for settings validation and offline `doctor` probes. |
| `PROBE_READ_TIMEOUT_SECS` | `12` | Whole-request timeout for live configuration probes. |
| `DOWNLOADER_REQUEST_TIMEOUT_SECS` | `30` | Timeout for qBittorrent and Transmission login, rename, and file calls. |
| `UPSTREAM_MAX_CONCURRENCY` | `8` | Maximum simultaneous indexer requests. A value of `0` uses 1. |
| `UPSTREAM_MAX_RETRIES` | `2` | Retries for 408/429/5xx and transport failures. |
| `UPSTREAM_RETRY_BASE_MS` | `250` | Base delay for exponential backoff. |
| `UPSTREAM_RETRY_MAX_MS` | `4000` | Caps the delay before jitter, including numeric `Retry-After` values. |

Probe and downloader timeouts must be positive integers. See
[upstream failures](internals.md#upstream-errors) for retry and status handling.

## Database settings

The database stores the following settings under their Java names. Use these
names with `jproxy-rs config`. Other settings above are environment-only.

`sonarrUrl`, `sonarrApikey`, `sonarrIndexerFormat`, `sonarrLanguage1`,
`sonarrLanguage2`, `radarrUrl`, `radarrApikey`, `radarrIndexerFormat`,
`jackettUrl`, `prowlarrUrl`, `tmdbUrl`, `tmdbApikey`, `cleanTitleRegex`,
`ruleSyncAuthors`, `ruleLocation`, `ruleLocationBackup`,
`qbittorrentUrl`, `qbittorrentUsername`, `qbittorrentPassword`,
`transmissionUrl`, `transmissionUsername`, `transmissionPassword`.
