# 部署手册

[返回首页](../README.md) · [机器人配置](bot.md) · [对接智能体](agent.md) · [会话归档](archive.md)

| 场景 | 建议方式 | 配置和数据 |
| --- | --- | --- |
| 本机试用、调试接口 | [uv 或 Python](#install) | 当前用户主目录下的 `.wecom-examples` |
| 服务器常驻、macOS 使用存档 | [Docker Compose](#docker) | Compose 项目的 `wecom-data` 命名卷，容器内为 `/data` |
| Linux 服务器已有 Python 环境 | [systemd 用户服务](#systemd) | 运行服务的用户主目录，或指定的配置目录 |

机器人需要能出站访问企微 HTTPS 和 WebSocket，模型模式还需访问指定端点。归档机需要稳定的公网出口 IP，管理员须把它加入存档可信 IP。程序不要求开放公网入站端口。请给配置、数据库和备份使用专用账号和受控存储。

<a id="install"></a>
## 1　下载安装

```bash
git clone https://github.com/ethynic/wecom-agent-examples.git
cd wecom-agent-examples
```

也可以[下载源码 ZIP](https://github.com/ethynic/wecom-agent-examples/archive/refs/heads/main.zip)，解压并进入含 `pyproject.toml` 的目录。可用 uv、pip 或 Docker 安装。使用 Docker 可直接跳至[第 3 节](#docker)。

### 用 uv 安装

[安装 uv](https://docs.astral.sh/uv/getting-started/installation/) 后重新打开终端。Windows 可用 `winget install --id astral-sh.uv -e`，macOS 已安装 Homebrew 时可用 `brew install uv`。执行

```bash
uv --version
uv sync --locked --python 3.12
uv run wecom demo
```

uv 会准备 Python 和锁定版本的依赖。出现 `pong` 和三条虚构的待办线索即可继续。实际启动命令见[机器人指南](bot.md)和[归档指南](archive.md)。在本机同时运行两个功能时各开一个终端，不要重复启动同一个机器人或同一企业的同步任务。

### 已有 Python，使用 pip

需要 Python 3.11 及以上，建议使用 3.12。下面在独立虚拟环境中安装。后续将指南中的 `uv run wecom` 替换为相应的可执行文件路径。若要运行 `examples/agent.py`，将 `uv run python` 换成虚拟环境的 Python。

Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\wecom.exe demo
```

Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/wecom demo
```

<a id="env"></a>
## 2　配置文件、环境变量和数据位置

宿主机默认使用 `~/.wecom-examples/config.toml`。Windows PowerShell 可用 `notepad "$HOME\.wecom-examples\config.toml"` 打开向导生成的文件。Linux 可用 `nano ~/.wecom-examples/config.toml`。只启用需要的配置节，见[模板](../config.example.toml)。

指定其他文件时，`--config` 写在子命令之前，并在以后每条命令中使用相同路径。

```bash
uv run wecom --config ./config.toml init bot
uv run wecom --config ./config.toml doctor bot
uv run wecom --config ./config.toml bot
```

相对私钥路径以配置文件所在目录为准。同目录下的 `sdk/` 存放自动下载的 SDK，`*.sqlite3` 存放明文消息和同步进度，每个企业一份。切换工作账号或配置目录可能会打开新的空库。不同企业建议分别使用独立目录。

| 非空环境变量 | 用途 |
| --- | --- |
| `WECOM_BOT_ID`、`WECOM_BOT_SECRET` | `[bot]` 的 `bot_id`、`secret` |
| `WECOM_CORP_ID`、`WECOM_ARCHIVE_SECRET` | `[archive]` 的 `corp_id`、`secret` |
| `WECOM_AI_KEY` | 模型服务 Bearer Token，仅在请求模型时使用 |
| `SSL_CERT_FILE` | Linux 下覆盖存档 SDK 和 SDK 下载所用的 CA 证书包，也可能影响同进程中的其他 HTTPS 客户端 |

向导会把填写的凭据保存到本地文件。只用环境变量注入凭据时可跳过向导，存档仍需 `[archive.keys]`，智能体仍需 `[ai]`。本机终端设置的变量不会自动传入 systemd 或容器。更换配置后重启对应服务。

<a id="archive-ca"></a>
### Linux 和容器中的 CA 证书

更新到包含本修复的源码后，重启归档进程。Docker 用户还需重新构建镜像。已发布的 v0.1.0 安装包不包含此修复。使用系统公共证书时通常无需配置，Windows 版 SDK 继续使用原有默认设置。

Linux 下下载 SDK、初始化归档和下载附件都使用相同的证书选择规则。

1. 如果显式设置了非空 `SSL_CERT_FILE`，只使用指定文件。文件不存在、不可读或无法解析时直接报错。
2. 未指定时，优先使用 Python/OpenSSL 找到的系统 CA 文件。找不到可加载的文件时使用 `certifi`。两者都不可用时停止并提示修复。
3. 如果文件可加载但服务端证书链校验失败，程序不会切换证书包或禁用 TLS 校验。请确认系统时间、代理和企业信任链。

**在部署账号下检查。** 第一行只读取本机证书包并打印路径，不访问网络。第二行会在缺少 SDK 时下载并校验官方库，随后使用示例参数初始化，不调用企业接口。通过这两项检查仍需另外验证实际网络连通性。

```bash
uv run python -c "import os; from wecom_examples.archive_tls import archive_tls; print(os.fsdecode(archive_tls()[0]))"
uv run wecom sdk
```

**需要企业根证书时**，向管理员取得包含所需公共根和企业根的可信 PEM 证书包，确保运行账号可读。请指定文件的绝对路径，不能指向目录、存档公钥或私钥。以下路径为示例。

```bash
export SSL_CERT_FILE=/etc/wecom/ca-bundle.pem
uv run wecom sdk
```

恢复自动选择时执行 `unset SSL_CERT_FILE`，再重启进程。系统证书包缺失时，可通过发行版包管理器安装或更新 `ca-certificates`。若 `certifi` 也缺失，请在项目目录运行 `uv sync --locked` 修复依赖。

**systemd 用户服务**　在[归档服务](#systemd)的 `[Service]` 下添加 `Environment=SSL_CERT_FILE=/etc/wecom/ca-bundle.pem`，执行 `systemctl --user daemon-reload` 和 `systemctl --user restart wecom-archive.service`。仅在终端 export 不会修改已运行的服务。

**Docker Compose**　需要自定义证书时，先完成[容器构建](#docker)，再用[证书挂载示例](../examples/compose.ca.yaml)。宿主机的 `WECOM_CA_BUNDLE` 指向真实文件，Compose 将其只读挂载到 `/etc/wecom-ca.pem`，并在容器内设置 `SSL_CERT_FILE`。确保 UID 10001 能读该文件。

```bash
export WECOM_CA_BUNDLE=/etc/wecom/ca-bundle.pem
docker compose -f compose.yaml -f examples/compose.ca.yaml run --rm wecom sdk
```

后续 `init archive`、`doctor archive` 和 `media` 等临时命令也要带上这两个 `-f` 参数。完成存档配置后，使用以下命令部署。更换证书后再次执行，确保容器读到新文件。

```bash
docker compose -f compose.yaml -f examples/compose.ca.yaml up -d --build --force-recreate archive
```

<a id="docker"></a>
## 3　Docker Compose 初始化

安装 Docker 和 Compose 插件，保持在同一项目目录运行以下命令。容器使用独立命名卷，宿主机上已有的配置不会自动导入。生产部署请固定项目目录名或始终指定同一个 Compose 项目名，防止意外切换到新卷。

```bash
docker compose version
docker compose build wecom
docker compose run --rm wecom demo
```

`wecom` 用于交互式命令。`run --rm` 退出后会移除临时容器，但保留数据卷。只运行 `docker compose up` 会执行演示，**常驻运行要显式指定服务名**。

### 扫码或手动配置机器人

```bash
docker compose run --rm wecom init bot
docker compose run --rm wecom doctor bot
docker compose run --rm wecom bot
```

已有凭据时把第一行换成 `docker compose run --rm wecom init bot --manual`。等「已认证」后完成[单聊和群聊验收](bot.md#verify)，然后按 Ctrl+C 结束前台实例。

### 配置会话存档

先按[管理员准备步骤](archive.md#admin)确认授权范围。首次开通时在容器生成密钥，第二条命令只显示公钥。

```bash
docker compose run --rm wecom keygen
docker compose run --rm --entrypoint cat wecom /data/public.pem
```

把公钥保存到后台并记录版本号。首次开通已生成私钥，向导询问私钥路径时填写 `private.pem`。已有存档服务时跳过生成步骤，可按下方迁移方法导入原配置及私钥。不要将宿主机路径直接填进容器。

```bash
docker compose run --rm wecom init archive
docker compose run --rm wecom doctor archive --online
```

确认检查正常且允许落盘后，执行 `docker compose run --rm wecom archive`。已有数据时可用 `docker compose run --rm wecom report --limit 20` 在受控终端查看待办线索。附件要写入持久化目录，例如 `docker compose run --rm wecom media 123 /data/photo.jpg`，用实际 seq 替换 123。

### 可选　从宿主机导入已有配置和密钥

只在**空卷**中操作。先停掉旧服务。把要迁移的 `config.toml`、引用的 PEM 文件和需要保留的 SQLite 数据库放在宿主机上的专用目录。确保私钥使用相对路径并保留目录结构，不要复制不同平台的 SDK 或无关文件。以下示例用 Linux / macOS 的 Bash，在项目目录执行。容器账号 UID 为 10001，需要对源文件有只读权限。

```bash
docker compose run --rm -v "$HOME/wecom-import:/import:ro" --entrypoint sh wecom -ec '
  test -f /import/config.toml
  test -z "$(ls -A /data)"
  umask 077
  cp -R /import/. /data/
'
```

之后按启用的功能运行 `doctor bot` 或 `doctor archive`。若因权限不足失败，请为部署账号单独授权，不要把私钥改成所有人可读。

<a id="services"></a>
## 4　后台运行和日志

[compose.yaml](../compose.yaml) 提供两个常驻服务。只启动已完成配置的服务。它们与向导共用数据卷，配置了 `restart: unless-stopped`。

| 操作 | 机器人 | 存档 |
| --- | --- | --- |
| 构建并启动 | `docker compose up -d --build bot` | `docker compose up -d --build archive` |
| 查看最近日志并跟踪 | `docker compose logs --tail 30 -f bot` | `docker compose logs --tail 30 -f archive` |
| 修改卷内配置后重启 | `docker compose restart bot` | `docker compose restart archive` |
| 停止 | `docker compose stop bot` | `docker compose stop archive` |

退出日志跟踪不会停止后台服务。两者都已配置时可以执行 `docker compose up -d --build bot archive`。机器人日志应出现「已认证」，再用测试会话核验收发。存档默认每次拉到空批后等待 30 秒。检查日志是否持续输出进度，长期没有新消息时 seq 可以不变。

### Docker 中启用智能体

先在宿主机准备包含 `[bot]` 和 `[ai]` 的完整配置文件，按[智能体指南](agent.md#connect)验证端点。容器中的 `127.0.0.1` 指容器本身，访问其他机器上的服务请使用容器可达的 HTTPS 地址。

[智能体覆盖文件](../examples/compose.ai.yaml)会把宿主机配置只读挂载到 `/etc/wecom.toml`，机器人使用它取代卷内配置。它同时把启动终端的 `WECOM_AI_KEY` 传给机器人。令牌按需设置，配置文件必须允许容器账号只读访问。

先指定宿主机配置文件的绝对路径。Bash 用 `export WECOM_CONFIG_FILE="$HOME/.wecom-examples/config.toml"`，PowerShell 用 `$env:WECOM_CONFIG_FILE = "$HOME\.wecom-examples\config.toml"`。然后执行

```bash
docker compose -f compose.yaml -f examples/compose.ai.yaml up -d --build --force-recreate bot
docker compose logs --tail 30 -f bot
```

更新密钥、替换宿主机配置或升级镜像时，重复第一行。恢复普通模式前先确认卷内有 `[bot]`，再运行 `docker compose up -d --force-recreate bot`。

<a id="systemd"></a>
## 5　Linux 不使用 Docker 时，用 systemd 常驻

以下为用户级服务，假设仓库位于 `~/wecom-agent-examples`。先用同一个 Linux 用户完成 uv 安装和前台验收，停掉前台进程。若实际目录不同，同时修改下面的工作目录和可执行文件路径。

创建目录 `mkdir -p ~/.config/systemd/user`，保存以下内容为 `~/.config/systemd/user/wecom-bot.service`。

```ini
[Unit]
Description=WeCom bot

[Service]
WorkingDirectory=%h/wecom-agent-examples
ExecStart=%h/wecom-agent-examples/.venv/bin/wecom bot
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=60
UMask=0077

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now wecom-bot.service
journalctl --user -u wecom-bot.service -n 30 -f
```

- 若需要常驻归档，另存一份为 `wecom-archive.service`，把描述换成 `WeCom archive`，把 `ExecStart` 末尾的 `bot` 换成 `archive --watch 30`，再用新服务名执行上面三条命令。
- 开启问答时将机器人命令末尾改为 `bot --ai`。若需令牌，可在 `[Service]` 中加入 `EnvironmentFile=%h/.config/wecom.env`，文件内填写 `WECOM_AI_KEY=实际令牌` 并限制权限为 600。修改单元后重新加载并执行 `systemctl --user restart wecom-bot.service`。
- 用户退出后仍需运行时，由管理员确认用户服务可以常驻，例如为部署用户启用 `loginctl enable-linger`。停用服务使用 `systemctl --user disable --now wecom-bot.service`。

<a id="backup"></a>
## 6　备份、更新和恢复

1. **先停写。** 停止机器人和归档服务，记录最后的 seq、当前版本和配置位置。确认没有其他进程写入 SQLite。
2. **备份到受控存储。** 保存完整配置目录、各版私钥、数据库、附件及额外引用的文件。宿主机配置和外部密钥需单独备份。Docker 请备份 `wecom-data` 卷，勿执行 `docker compose down -v`。下方为 Linux / macOS 示例，先准备有写权限的加密备份目录。
3. **更新。** Git 安装执行 `git pull --ff-only`，uv 安装再执行 `uv sync --locked`，pip 安装重新运行安装命令。Docker 按原模式执行含 `--build` 的启动命令。
4. **恢复。** 停止服务后还原原目录或恢复到新空卷，确保运行账号可读写。先执行对应的 `doctor`，再核对 `export --limit 1` 的已存记录。启动后确认归档从原进度继续，机器人能回复。若升级有误，使用此前版本和对应备份恢复。

Docker 卷备份示例。此命令只打包卷内数据，打包文件本身没有加密。请将示例中的路径换成实际受控目录，确保容器账号能写入。

```bash
docker compose run --rm -v "$HOME/wecom-backup:/backup" --entrypoint sh wecom -ec '
  umask 077
  tar -C /data -czf "/backup/wecom-$(date +%Y%m%d-%H%M%S).tgz" .
'
```

恢复前核对备份来源及内容，在受控的空目录解包，按上面的空卷导入步骤还原。定期演练恢复，监控容器反复重启、磁盘空间、最后成功同步时间及出站网络。

## 7　常见问题

| 现象 | 优先检查 |
| --- | --- |
| 机器人无法连接、只有固定回复 | [机器人验收表](bot.md#verify)和[智能体端点检查](agent.md#connect) |
| curl 77、`SSL_CACERT_BADFILE` 或 `10001` | 参见 [Linux CA 证书](#archive-ca)。`10001` 也可能由其他网络故障引起 |
| 归档解密失败、一直为 0 | [存档配置、密钥版本和故障排查](archive.md) |
| 服务启动后看不到之前配置 | 确认用户主目录、`--config`、容器卷和 Compose 项目名一致 |
| 容器不断重启 | 先停止对应服务，检查日志和凭据，再用 `docker compose run --rm wecom doctor bot` 或 `doctor archive` 定位 |
| 首次构建失败 | 确认能访问 Docker Hub、GHCR 和 PyPI，归档另需访问企微 SDK 下载站点。不要关闭 TLS 校验 |

开发者可在项目根目录执行 `uv run --locked pytest -q`、`uv run --locked ruff check` 和 `uv run --locked ruff format --check` 复核代码。
