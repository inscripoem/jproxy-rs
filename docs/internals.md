# How JProxy-RS works

[Quick start](../README.md) · [Configuration](configuration.md) · [Java compatibility report](../PARITY_REPORT.md)

## Searches

Both providers use `/{app}/{provider}/{indexer_id}/api`. The app is `sonarr`
or `radarr`. The proxy preserves the indexer API key and repeated values
of parameters it leaves untouched. It replaces `q`, `offset` and `limit`
for each search attempt. Prowlarr receives `/{indexer_id}/api` and Jackett
receives `/api/v2.0/indexers/{indexer_id}/results/torznab/api`.

A Torznab request without a nonblank `q`, such as `t=caps`, goes to the
indexer once. For a title search the proxy builds a list of queries.

1. Start with the original search text, removing a trailing ` 00`. For the
   SQLite lookup only, strip the episode suffix for Sonarr or year for Radarr.
2. **For Sonarr**, the proxy looks up TMDB translations for a matching
   main or slug row. It tries each translation, then repeats the first one.
   The order and repetition match Java.
3. **For Radarr**, it tries the title without a trailing year if that changes the
   query, even on a lookup miss. Folder and slug matches also add the main
   row's `clean_title` twice.
4. For plans with more than two queries, if the earlier queries returned fewer
   than `MIN_COUNT` items, omit `season` and `ep` on the final request.
   Setting `MIN_COUNT=0` keeps these parameters. It does **not** disable
   alternate-title searches.

The [Sonarr integration test](../tests/parity.rs) illustrates the sequence.
With `limit=100` and `MIN_COUNT=6`, the first two translations produce six
items in total. There is still room for the final query.

| Attempt | Query | Items returned |
| --- | --- | ---: |
| 1 | Jackie Chan Adventures | 0 |
| 2 | 成龙历险记 | 3 |
| 3 | 成龍小子 | 3 |
| 4 | 成龙历险记 | 3 |

The first request uses the caller's offset. Subsequent requests start at zero
and ask for the remaining page size. The proxy merges and trims responses
until it fills the requested limit (default 100) or runs out of titles.

### Formatting results

The title tables and TMDB rows supply search terms. Enabled rules format
titles in the resulting XML. Within each token, the service applies rules
in ascending priority order with the ID as a tie-breaker. Rules using
backreferences or look-around are skipped with a warning because Rust's
`regex` crate does not support them.

Only changed item titles are re-encoded. A response that needs no title
changes passes through the formatting step byte for byte.

## Upstream errors

The proxy runs up to `UPSTREAM_MAX_CONCURRENCY` indexer requests at a time.
It retries HTTP 408, 429 and 5xx responses, timeouts and transport failures
using the same request URL. A numeric `Retry-After` in seconds replaces
the exponential delay. The proxy caps that delay at `UPSTREAM_RETRY_MAX_MS`
and then adds up to 25% jitter.

For searches, clients receive the following HTTP statuses.

| Upstream result | Downstream status |
| --- | --- |
| `429` | `429` (original `Retry-After` forwarded) |
| HTTP `408` or `5xx` after retries, or a transport failure | `502` |
| Timeout | `504` |
| Missing provider URL | `503` |
| Invalid indexer ID | `400` |
| Non-retryable 4xx | `502` (single attempt) |

If an alternate query fails after the proxy has already received a page,
it returns that partial response with HTTP 200. A failure on the first
query uses the table above. Requests without a search term can pass through
the upstream response status directly.

## Caches

| Cached data | Expiry | What clears it |
| --- | --- | --- |
| Final XML containing `<channel>` | `INDEXER_RESULT_CACHE_EXPIRES` after creation | Expiry or clearing `indexer_result` |
| Title lookups, including misses | `CACHE_EXPIRES` after last access | Successful reference data sync or cache clear |
| Formatting rules and title candidates | `CACHE_EXPIRES` after last access | Successful reference data sync or cache clear |

The result cache key includes the app, provider, indexer ID and normalized
query parameters, excluding `apikey`. Sync and settings reloads leave
cached XML intact. If you switch indexer servers or change a format, clear
[`indexer_result`](cli.md#cache) to avoid serving old results. All caches
are bounded and process-local.

## Schedule

The service uses local time. Scheduled work starts on the next matching
clock boundary. Only downloader login also runs at startup.

| Task | Java cron | Fire times |
| --- | --- | --- |
| Sonarr title sync + TMDB sync | `0 0 0/1 * * ?` | Hourly at `:00`. |
| Radarr title sync | `0 30 0/1 * * ?` | Hourly at `:30`. |
| Sonarr rule sync | `0 15 0 * * ?` | Daily at `00:15`. |
| Radarr rule sync | `0 45 1 * * ?` | Daily at `01:45`. |
| Sonarr rename | `0/30 * * * * ?` | Seconds `0` and `30` of every minute. |
| Radarr rename | `0 0/1 * * * ?` | Second `0` of every minute. |
| Downloader login | `0 */30 * * * ?` | Startup, then `:00` and `:30` of every hour. |

A positive `SYNC_INTERVAL` limits repeated title and TMDB attempts without
changing these clock times. Rule sync has no interval check. Setting the
interval to zero disables server sync entirely, as does `SYNC_ENABLED=false`.
See [manual sync behavior](cli.md#configuration-and-diagnostics) for the
offline exception. Downloader login and rename tasks run independently.

### Rule synchronization

The service downloads formatting rules from the configured rule directory.

1. Read `ruleSyncAuthors`. `ALL` fetches `{RULE_LOCATION}/author.json` and uses
   its JSON string array. Other values are split on commas.
2. For each author and kind, fetch `{RULE_LOCATION}/sonarr@{author}.json` or
   `{RULE_LOCATION}/radarr@{author}.json`.
3. If the primary location fails, retry the same path under
   `RULE_LOCATION_BACKUP`.
4. Upsert by `id`. Remote `validStatus: 1` is treated as "do not change" so a
   locally disabled rule stays disabled. A value of `0` disables it. Missing
   rule fields preserve existing values.

If one author fails, the remaining authors still sync. A blank `RULE_SYNC_AUTHORS` or `RULE_LOCATION` disables rule sync.

Author names can contain ASCII letters, digits, underscores, hyphens and
periods. Each failed fetch can use the backup location independently.

### TMDB translations

After a successful Sonarr title sync, the service selects main rows
(`sno = 0`) with no TMDB title for that TVDB ID. It looks up each configured
language. A failed lookup for one language or ID does not stop the other
lookups. Successful rows are committed together. If Radarr omits `cleanTitle`
during movie sync, JProxy-RS derives it from the folder name.

### On-demand synchronization

On a title lookup miss, the service attempts a title sync and, for Sonarr,
a TMDB sync. Only one attempt per app runs at a time. If the attempt fails
or reaches `ONDEMAND_SYNC_TIMEOUT_SECS`, the original search can still run.
The next successful sync clears cached misses.

## Downloader login

The service logs into each configured downloader at startup and then every
30 minutes. A failed login leaves search available. The next scheduled
attempt can restore the session.

- **qBittorrent** accepts a form POST at `/api/v2/auth/login`. JProxy-RS
  checks for a successful status and a session cookie.
- **Transmission** uses HTTP Basic authentication and the `session-get` RPC.
  The client takes the session ID from the initial HTTP 409 response. A
  later 409 triggers one new login and one retry.

## Rename tasks

Both apps have scheduled rename jobs. Reading system settings triggers an
extra Sonarr pass. The [CLI](cli.md#sync-login-and-rename) can start or
preview either job.

1. Return immediately unless at least one downloader is logged in.
2. Fetch `GET {sonarr|radarr}/api/v3/history/since?eventType=1&date=...&apikey=...`
   with `date` set to now minus the configured fallback window in UTC
   (`yyyy-MM-dd'T'HH:mm:ss.SSS'Z'`).
3. Read `sourceTitle`, `downloadId` (lowercased when non-blank), and
   `data.torrentInfoHash`/`data.downloadClient`. Sonarr deduplicates records by
   torrent hash. Radarr processes every record.
4. Send the rename to Transmission when `downloadClient` is `Transmission`
   (case-insensitive). Otherwise use qBittorrent.
5. When `RENAME_FILE=true` and the qBittorrent torrent rename succeeded, list
   the torrent files (`/api/v2/torrents/files`) and rename each one through
   `/api/v2/torrents/renameFile`.

Sonarr file names are formatted from the existing `season` and `episode` rules
(priority order, offset applied) with the Java token fallback. A file whose name
does not resolve to `SxxExx`/`Exx` keeps its original name. Radarr file names
become the source title. Plain subtitle extensions are numbered `.1.srt`,
`.2.srt`, and so on. A BCP-47 language-tagged subtitle extension is preserved
instead: `.zh-CN.srt`, `.zh-Hans-CN.srt`, `.es-419.srt`, `.en.srt` and similar
language/extlang/script/region/variant forms are kept as the extension so Emby
can recognize the subtitle language. Because the BCP-47 grammar allows 5–8
letter primary subtags, words such as `.forced.srt` or `.chinese.srt` are also
preserved. This is an accepted deviation from Java, which treats only the
trailing `.srt` and numbers every subtitle. BCP-47 extension/private-use
subtags are not matched, and two files carrying the same tag are not
re-numbered. If a file rename fails, that torrent's remaining file operations
stop. The job continues with the next history item. JProxy-RS sends requests
to the downloader and never edits the files directly.

Transmission renames preserve the existing extension (including a recognized
BCP-47 language-tagged subtitle extension), replace `:` with `_`, and skip the
RPC when the name is unchanged, the torrent name is unavailable, or the name
equals the torrent hash. Transmission exposes no file-level rename in Java, so
`RENAME_FILE` applies only to qBittorrent.

A blank source title skips that item. A non-2xx response from qBittorrent
fails the item. For Transmission, the client checks HTTP status only.
A JSON-RPC error inside a successful HTTP response can go undetected.
