# Admin and control APIs

[Quick start](../README.md) · [Configuration](configuration.md) · [CLI](cli.md)

The web UI is served from `/`. Its API uses camelCase JSON fields. Check
`GET /health` without logging in to see the local version, database status
and result-cache entry count. The four [Torznab endpoints](../README.md#2-connect-an-indexer)
also accept requests without an admin session.

## Sign in

1. Check `GET /api/system/user/isLoginEnabled`.
2. Send `POST /api/system/user/login` with a JSON object containing `username`
   and `password`. For Java compatibility, the password field holds the
   uppercase hexadecimal MD5 digest of the typed password. The server applies
   the second MD5 step. Use a protected connection.
3. The login response contains the JWT as plain text. Send it as a bearer
   token on subsequent admin requests.
   Protected endpoints return HTTP 403 if the session is missing or invalid.
   A wrong username or password on the login endpoint returns HTTP 400.
   Logout invalidates the session in this process.

Login is enabled by default. After more than ten failed attempts, login is blocked
for all users until restart. With `LOGIN_ENABLED=false`, the login endpoint issues an
anonymous JWT and user updates return HTTP 401. The CLI uses a separate
[local control channel](cli.md#socket-access).

## Routes

Append the operation to its base path. For example, use
`GET /api/radarr/title/query?current=1&pageSize=20` to list the first
20 movie titles.

| Base path | Operations |
| --- | --- |
| `/api/sonarr/rule`, `/api/radarr/rule` | `POST sync`, `GET query`, `POST save`, `POST remove`, `POST enable`, `POST disable`, `POST export`, `POST import`, `GET token/list` |
| `/api/sonarr/title`, `/api/radarr/title` | `POST sync`, `GET query`, `POST remove` |
| `/api/sonarr/example`, `/api/radarr/example` | `POST save`, `GET query`, `POST remove` |
| `/api/rule/test` | `GET` with `regex`, `replacement`, `offset`, `example` |
| `/api/tmdb/title` | `POST sync`, `GET query`, `POST remove`, `POST save` |
| `/api/system/config` | `GET version`, `GET query`, `POST update`, `GET author/list` |
| `/api/system/user` | `POST login`, `POST logout`, `GET info`, `POST update`, `GET isLoginEnabled` |
| `/api/system/cache` | `POST clear`, `POST clearAll` |

`POST /api/tmdb/title/save` updates the row matching `id` when it exists. When
`id` is supplied for a missing row, it inserts a new row with that id, matching
MyBatis-Plus `saveOrUpdate`. A new row requires `tvdbId`, `language` and
`title`; `tmdbId` may be copied from an existing title with the same `tvdbId`,
and `validStatus` defaults to 1. Saves without `id` use the next autoincrement
id.

> [!WARNING]
> `GET /api/system/config/query` starts a Sonarr rename pass before it returns
> the settings. This also happens when the UI loads or refreshes that form.
> The response can contain stored credentials. Keep it out of logs and
> use `/health` for availability checks.

## Pagination

Use positive integers for `current` and `pageSize`. They default to `1` and
`10`. Invalid values return HTTP 400. The maximum page size is 1,000.
A page past the last result returns HTTP 200 with the requested page
number, the actual `total` and an empty `list`.

## Sync responses

The admin routes can report success without adding any rows. Check the
relevant title or rule list to confirm that the expected data arrived.

- Title sync returns HTTP 400 with a frequency warning when the request is
  too recent, sync is disabled or the service is unconfigured.
- TMDB sync succeeds immediately if there are no missing translations.
  Otherwise the same interval and configuration checks apply.
- Rule sync can succeed with no configured source or when individual
  authors fail. An error that stops the whole operation returns HTTP 500.

## Saving settings

`POST /api/system/config/update` accepts a JSON array of configuration rows.
The handler checks the submitted values against the actual services. Avoid submitting production addresses during tests.

| Setting | Check |
| --- | --- |
| Sonarr and Radarr | Request `/api/v3/health`. An unauthorized response distinguishes a reachable URL from an invalid API key. |
| Indexer format | Sonarr needs `{title}`, `{season}` and `{episode}`. Radarr needs `{title}` and `{year}`. |
| qBittorrent and Transmission | Check the URL, normalize the Transmission RPC path and attempt login. |
| Jackett and Prowlarr | Any HTTP response establishes reachability. |
| TMDB | Test the service URL and API key. |
| `cleanTitleRegex` | Compile the regular expression. |

The service stores the validation status with the settings, then reloads
configuration and dependent caches. Environment overrides stay in effect.
Check each row's `validStatus` after saving. The result cache can still
contain older XML responses. See [cache controls](cli.md#cache).

`GET /api/system/config/version` compares the package version with the
latest release tag, ignoring a leading `v`. A difference adds a 🚨 marker.
If the release check fails, the endpoint returns the local version.

## Local control API

The following routes require a Unix socket connection authenticated by the
CLI. Sending a valid web session to these paths over TCP still returns 403.

| Base path | Operations |
| --- | --- |
| `/api/control` | UDS-only: `GET status`, `POST reload`, `POST sync`, `POST rename`, `POST login`, `GET/POST jobs`, `GET jobs/{id}`, `GET jobs/{id}/events` (SSE), `POST jobs/{id}/cancel` |

Start a job with `POST /api/control/sync?kind=sonarr` or preview a rename with
`POST /api/control/rename?kind=radarr&dry_run=true`. Follow the returned job ID
at `GET /api/control/jobs/{id}/events` for server-sent events. Jobs retain up
to 200 events each and report dropped events. Cancellation is cooperative.

For runnable examples, see [CLI jobs](cli.md#sync-login-and-rename).
