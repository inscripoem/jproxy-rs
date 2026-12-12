# JProxy-RS

[English](README.md) · **简体中文** · [版本发布](https://github.com/inscripoem/jproxy-rs/releases) · [容器镜像](https://github.com/inscripoem/jproxy-rs/pkgs/container/jproxy-rs)

有些资源在索引站上只写了中文片名，Sonarr 和 Radarr 用英文原名搜索时很容易漏掉。
JProxy-RS 会用原名和译名向 Prowlarr 或 Jackett 发起搜索，再按你的规则整理结果，方便 Sonarr 和 Radarr 识别。

```mermaid
flowchart LR
    Sonarr --> JProxy["JProxy-RS"]
    Radarr --> JProxy
    JProxy --> Prowlarr
    JProxy --> Jackett
```

例如，Sonarr 搜索 **Jackie Chan Adventures** 时，JProxy-RS 可以根据从 TMDB 同步的译名，继续搜索 **成龙历险记** 和 **成龍小子**。原有的索引器和 API 密钥都可以沿用。

在这个 [Radarr 测试示例](tests/parity.rs#L329-L349)中，格式规则只保留片名和年份，未匹配的结果保持原样。

| 索引器返回的标题 | Radarr 收到的标题 |
| --- | --- |
| `第五元素.1997.1080p.BluRay.x264` | `第五元素 1997` |
| `Unrelated.Movie.2019.1080p.BluRay.x264` | `Unrelated.Movie.2019.1080p.BluRay.x264` |

标题格式化只影响搜索结果。需要修改下载任务或文件名时，可以另行[配置下载器](#自动重命名)。

## 使用 Docker Compose 部署

已在使用 Java 版 JProxy 的用户，请先阅读[迁移指南](docs/migration.md)，选择要保留的数据。直接使用旧库副本会一并带入下载器配置。

### 1. 启动代理

将 `jproxy` 服务和数据卷合并到现有的 `compose.yaml`。发布的镜像适用于 Linux x86-64。示例假设各服务位于同一个 Docker 网络，且 Prowlarr 的服务名为 `prowlarr`。
如果你使用 Jackett，请将 `PROWLARR_URL` 一行替换为 `JACKETT_URL: http://jackett:9117`。

```yaml
services:
  jproxy:
    image: ghcr.io/inscripoem/jproxy-rs:0.1.1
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

在 Bash 里输入首次登录的管理员密码，然后启动服务。后续执行 Compose 命令时仍需提供 `ADMIN_PASSWORD`。数据库初始化后，修改这个变量不会重置已有账号的密码。

```bash
read -rs -p "Admin password: " ADMIN_PASSWORD && echo
export ADMIN_PASSWORD
docker compose up -d jproxy
curl -fsS --retry 5 --retry-connrefused --retry-delay 1 http://127.0.0.1:8117/health
```

返回结果包含 `"status":"ok"`，说明服务和数据库可以正常访问。下一步再测试与 Prowlarr 或 Jackett 的连接。

### 2. 接入索引器

在 Sonarr 或 Radarr 的 **Settings → Indexers** 中添加 **Torznab** 索引器。
根据下表选择地址，将 `1` 替换为 Prowlarr 的索引器 ID，或将 `my-indexer` 替换为 Jackett 的 Torznab 订阅地址中的索引器 ID。

| 应用 | 索引器管理工具 | 完整 Torznab 地址 |
| --- | --- | --- |
| Sonarr | Prowlarr | `http://jproxy:8117/sonarr/prowlarr/1/api` |
| Radarr | Prowlarr | `http://jproxy:8117/radarr/prowlarr/1/api` |
| Sonarr | Jackett | `http://jproxy:8117/sonarr/jackett/my-indexer/api` |
| Radarr | Jackett | `http://jproxy:8117/radarr/jackett/my-indexer/api` |

如果表单单独提供 **API Path** 字段，请在这里填写 `/api`，并从 **URL** 末尾去掉 `/api`。
填入原来使用的 Prowlarr 或 Jackett API 密钥，点击 **Test**，测试通过后点击 **Save**。

示例只向 Docker 宿主机本机开放 8117 端口。同一网络中的容器使用 `jproxy:8117` 访问。
如果需要从局域网访问，请将端口绑定到受信任的局域网地址，并相应修改访问地址。Torznab 和 `/health` 接口无需管理员登录即可访问。

### 3. 配置译名搜索和标题格式化

在 Docker 宿主机上打开[管理后台](http://127.0.0.1:8117/)，使用账号 `jproxy` 和刚才设置的密码登录。

1. 在 **系统设置 → 基础配置** 中填写 Sonarr 或 Radarr 的地址和 API 密钥。需要搜索剧集译名时，再填写 TMDB API 密钥并保存。
2. 分别打开对应应用的标题页和规则页，点击 **同步**。使用 Sonarr 时，先同步 **剧集标题**，再同步 **TMDB** 译名。
3. 在 Sonarr 或 Radarr 中搜索一部熟悉的作品。如果同步后仍然看到旧结果，请[清除搜索结果缓存](docs/cli.md#cache)。

![JProxy-RS 管理后台示例数据](docs/images/admin-zh-CN.png)

## 自动重命名

只使用搜索和标题格式化功能时，下载器配置留空即可。
连接 qBittorrent 或 Transmission 后，JProxy-RS 会根据 Sonarr 和 Radarr 的下载历史自动修改种子名称。
对于 qBittorrent，还可以修改种子内的文件名。设置 `RENAME_FILE=false` 可保留原文件名，种子名称仍会修改。

> [!WARNING]
> JProxy-RS 每 30 秒检查一次 Sonarr 下载历史，每分钟检查一次 Radarr 下载历史。打开系统配置页面也会触发一次 Sonarr 重命名。
> 以下命令可以查看服务状态并预演一次重命名。预演期间，定时任务仍会正常执行。

```sh
docker compose exec jproxy jproxy-rs status
docker compose exec jproxy jproxy-rs rename --kind sonarr --dry-run
```

## 详细文档

以下文档为英文。

| 操作 | 文档 |
| --- | --- |
| 迁移 Java 数据库，或只导入规则和标题 | [迁移指南](docs/migration.md) |
| 设置语言、缓存、超时和下载器 | [配置参考](docs/configuration.md) |
| 同步数据、查看任务或恢复管理员账号 | [命令行](docs/cli.md) |
| 调用管理接口和本地控制接口 | [API](docs/api.md) |
| 了解搜索、同步和重命名的处理流程 | [工作原理](docs/internals.md) |
| 从源码构建并运行测试 | [开发指南](docs/development.md) |
| 查看与 Java 版的对比结果和待验证项目 | [兼容性与验收](PARITY.md#acceptance) · [发布记录](PARITY_REPORT.md#release-status) |

## 致谢与许可证

JProxy-RS 是 [JProxy](https://github.com/LuckyPuppy514/jproxy) 的独立 Rust 重写版本，采用 [MIT 许可证](LICENSE)。
管理后台基于 [jproxy-admin](https://github.com/LuckyPuppy514/jproxy-admin) 构建，修改了[项目名称和相关链接](admin-ui/README.md)。
另见[管理后台许可证](admin_dist/LICENSE.txt)和[版权声明](admin_dist/NOTICE)。
