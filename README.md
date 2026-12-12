# JProxy-RS

**English** · [简体中文](README.zh-CN.md) · [Releases](https://github.com/inscripoem/jproxy-rs/releases) · [Container image](https://github.com/inscripoem/jproxy-rs/pkgs/container/jproxy-rs)

JProxy-RS helps Sonarr and Radarr find releases listed under Chinese titles.
It sends searches to Prowlarr or Jackett using the original title and its
translations, then formats the results for Sonarr and Radarr.

```mermaid
flowchart LR
    Sonarr --> JProxy["JProxy-RS"]
    Radarr --> JProxy
    JProxy --> Prowlarr
    JProxy --> Jackett
```

When Sonarr searches for **Jackie Chan Adventures**, for example, JProxy-RS
can also try **成龙历险记** and **成龍小子** using translations from TMDB. You keep the same indexers and API keys.

On the way back, JProxy-RS formats matching results. In this [Radarr example](tests/parity.rs#L329-L349),
the configured format keeps just the title and year. Unmatched results pass through unchanged.

| What the indexer returns | What Radarr receives |
| --- | --- |
| `第五元素.1997.1080p.BluRay.x264` | `第五元素 1997` |
| `Unrelated.Movie.2019.1080p.BluRay.x264` | `Unrelated.Movie.2019.1080p.BluRay.x264` |

Search formatting only changes the response. [Renaming downloads](#renaming-downloads)
is optional and requires a configured downloader.

## Quick start with Docker Compose

Already running Java JProxy? [Choose what to migrate](docs/migration.md)
before starting with an existing database. A copied database can contain
active downloader settings.

### 1. Start the proxy

Add the `jproxy` service and named volume to your existing `compose.yaml`.
The published image targets Linux x86-64. This example uses a shared Docker
network with a service named `prowlarr`. For Jackett, replace the entire
`PROWLARR_URL` line with `JACKETT_URL: http://jackett:9117`.

```yaml
services:
  jproxy:
    image: ghcr.io/inscripoem/jproxy-rs:0.1.2
    restart: unless-stopped
    ports:
      - "127.0.0.1:8117:8117"
    volumes:
      - jproxy-data:/data
    environment:
      PROWLARR_URL: http://prowlarr:9696
      ADMIN_PASSWORD: "${ADMIN_PASSWORD:?Set ADMIN_PASSWORD before starting}"

volumes:
  jproxy-data:
```

In Bash, choose the initial admin password and start the service.
Keep `ADMIN_PASSWORD` available to Compose for subsequent commands.
Changing it later will not reset an existing account.

```bash
read -rs -p "Admin password: " ADMIN_PASSWORD && echo
export ADMIN_PASSWORD
docker compose up -d jproxy
curl -fsS --retry 5 --retry-connrefused --retry-delay 1 http://127.0.0.1:8117/health
```

Look for `"status":"ok"`. This checks the service and database.
The indexer test below checks the connection to Prowlarr or Jackett.

### 2. Connect an indexer

In Sonarr or Radarr, open **Settings → Indexers** and add a **Torznab**
indexer. Use the matching endpoint below. Replace `1` with your Prowlarr
indexer ID or `my-indexer` with the ID from your Jackett Torznab feed.

| App | Provider | Full Torznab endpoint |
| --- | --- | --- |
| Sonarr | Prowlarr | `http://jproxy:8117/sonarr/prowlarr/1/api` |
| Radarr | Prowlarr | `http://jproxy:8117/radarr/prowlarr/1/api` |
| Sonarr | Jackett | `http://jproxy:8117/sonarr/jackett/my-indexer/api` |
| Radarr | Jackett | `http://jproxy:8117/radarr/jackett/my-indexer/api` |

If the form has a separate **API Path** field, put `/api` there and omit it
from **URL**. Enter the original provider's API key, then **Test** and **Save**.

The port mapping lets you open the UI on the Docker host. Containers on the
same network use `jproxy:8117`. For LAN access, replace `127.0.0.1` in the
port mapping and the browser URL with the host’s trusted LAN address.
The Torznab routes and `/health` are accessible without an admin login.

### 3. Set up translations and formatting

Open [the admin UI](http://127.0.0.1:8117/) on the Docker host. Sign in as
`jproxy` with the password you chose above.

1. Under **System → Configure**, enter the URL and API key for Sonarr or Radarr.
   For translated series titles, add a TMDB API key. Save the settings.
2. Open the title and rule pages for your app and click **Sync** on each.
   For Sonarr, sync **TMDB** after **Series Title**.
3. Search for a familiar title in Sonarr or Radarr. If you still see old
   results after a sync, [clear the result cache](docs/cli.md#cache).

![The JProxy-RS admin UI with sample data](docs/images/admin-en.png)

## Renaming downloads

Leave downloader settings empty if you only want search and formatting.
Connecting qBittorrent or Transmission enables automatic torrent renaming
based on Sonarr and Radarr history. JProxy-RS can also rename files inside
qBittorrent downloads. Set `RENAME_FILE=false` to keep their filenames.

> [!WARNING]
> JProxy-RS checks Sonarr history every 30 seconds and Radarr history every minute.
> Opening the settings page also triggers a Sonarr pass. A CLI dry run
> previews one pass without pausing the scheduled tasks.

```sh
docker compose exec jproxy jproxy-rs status
docker compose exec jproxy jproxy-rs rename --kind sonarr --dry-run
```

## Documentation

| I want to… | Guide |
| --- | --- |
| Bring over a Java database or just the rules and titles | [Migration](docs/migration.md) |
| Adjust languages, caches, timeouts or downloads | [Configuration](docs/configuration.md) |
| Sync data, inspect jobs or recover an account | [CLI](docs/cli.md) |
| Integrate with the admin or control API | [API](docs/api.md) |
| Understand search, sync and rename behavior | [How it works](docs/internals.md) |
| Build from source and run tests | [Development](docs/development.md) |
| Check what was compared with Java and what remains unverified | [Compatibility](PARITY.md#acceptance) · [Release evidence](PARITY_REPORT.md#release-status) |

## Credits and license

JProxy-RS is an independent Rust rewrite of [JProxy](https://github.com/LuckyPuppy514/jproxy)
under the [MIT license](LICENSE). The web UI is built from
[jproxy-admin](https://github.com/LuckyPuppy514/jproxy-admin) with a
[branding patch](admin-ui/README.md). See the [UI license](admin_dist/LICENSE.txt)
and [notice](admin_dist/NOTICE).
