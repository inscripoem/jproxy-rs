# Migrate from Java JProxy

[Quick start](../README.md) · [Configuration](configuration.md) · [CLI](cli.md)

Choose what you want to keep before starting JProxy-RS.

| Goal | Method | Accounts and settings |
| --- | --- | --- |
| Keep the entire setup | Start with a separate copy of the Java database | Preserved, including downloader connections |
| Keep titles and rules only | Import five tables into a separate database | Uses the target's accounts and settings |

Review the [live comparison results](../PARITY.md#acceptance) before
switching. Search queries have been compared on live services. The recorded
admin and downloader checks used local test servers.

## Keep the entire setup

1. Create a consistent SQLite backup. Keep the original database untouched.
   Copying only the main file while Java is writing can omit recent changes.
2. Give JProxy-RS a **working copy** of the backup. Set `DATABASE_PATH` to its
   path. In Docker the default is `/data/jproxy.db`. The service needs write
   permission for the file and its directory.
3. Before starting the copy, isolate it from live downloaders. Existing settings
   can trigger downloader login at startup and automatic renames soon afterwards.
   `SYNC_ENABLED=false` does not disable those tasks. Even opening the
   settings page can trigger a Sonarr rename. To test search alone, use
   the five-table import below with a fresh target.
4. Sign in with the existing account. Check titles, rules and indexer addresses.
   A fresh container may need different hostnames than the Java service used.
5. Test one indexer with the new URL and compare a familiar search before
   switching the others. Ensure only one instance can rename live downloads.

The service creates missing tables and seeds missing settings. It keeps
existing users intact. First-run admin overrides have no effect on a database
that already contains a user.

## Import titles and rules only

Run the import offline with a backup as the source. Set `ADMIN_PASSWORD`
before importing into a new database. The importer initializes the target,
including its first admin account.

Use a separate target file. Do not rely on the path check to catch relative
paths or links to the same file. If the target already exists, back it up
first. The import **replaces all rows in the five target tables** in one
transaction.

```sh
jproxy-rs import --from ./java-backup.db --to ./jproxy.db
```

The tables are `sonarr_title`, `radarr_title`, `tmdb_title`, `sonarr_rule`
and `radarr_rule`. The import does not copy `system_user` or `system_config`
from Java. It preserves accounts and settings already in the target.
Configure your services separately when starting fresh.

## Differences worth checking

- The Rust regex engine skips rules with look-around or backreferences and
  logs a warning. Review custom rules before switching.
- BCP-47 language-tagged subtitle extensions are preserved by Rust during
  qBittorrent and Transmission renames (`...zh-CN.srt`, `...zh-Hans-CN.srt`,
  `...es-419.srt`, `....en.srt`), while Java treats only `.srt` as the
  extension and renames them to `...1.srt`. Emby recognizes these language
  tags. This is an accepted, documented deviation; see the
  [sandbox comparison](../PARITY_REPORT.md#sandbox-ab-comparison-2026-12-23).
- The result cache is local to the process. Restarting clears it. Eviction
  order can differ from Java's Caffeine cache.
- Out-of-range admin pages return an empty list with the requested page
  number. See [pagination](api.md#pagination).
- Downloader calls have a configurable timeout of 30 seconds by default.
  See [rename behavior](internals.md#rename-tasks) for file handling.
- Java removed the Charon downloader proxy in
  [v3.1.0](https://github.com/LuckyPuppy514/jproxy/commit/d3480bd).
  Both versions now call downloaders directly.

## Roll back

Stop the Rust instance and point your indexers back to the Java service
using the original database. Keep the two database files separate. Restoring
a database cannot undo renames already accepted by a downloader.
