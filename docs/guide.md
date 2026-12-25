# 安装、运维和故障排查

[返回快速上手](../README.md)

<a id="install"></a>
## 安装方式

**uv**　推荐在源码根目录运行 `uv run wecom --help`。使用锁定依赖运行 `uv sync --locked`，再用 `uv run --locked wecom demo` 验证。支持 Python 3.11 及以上，建议选用 3.12。

**已有 Python**　在源码目录安装到独立环境。后续把 README 中的 `uv run wecom` 换成对应的可执行文件路径。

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

**Docker Compose**　在仓库目录执行。数据保存在项目专用的 `wecom-data` 命名卷，容器内路径为 `/data`。删除卷会同时删除私钥和归档，请事先备份。服务不需要对外暴露端口。

```bash
docker compose build
docker compose run --rm wecom demo
docker compose run --rm wecom init bot
docker compose run --rm wecom bot
```

存档可执行 `docker compose run --rm wecom init archive`。当向导要求填写公钥时，保持终端开启，在第二个终端运行 `docker compose run --rm --entrypoint cat wecom /data/public.pem`。粘贴公钥后回到向导。再运行 `docker compose run --rm wecom doctor archive --online`，确认后执行 `docker compose run --rm wecom archive --watch 30`。容器的 127.0.0.1 指容器自身。

## 机器人设置

- 企业微信工作台进入「智能机器人」，选择创建机器人，选择 API 模式，使用长连接，填写名称、可见范围，保存并获取 Bot ID 和 Secret。若没有创建权限，请管理员操作。群 Webhook 地址不能填在这里。
- 扫码等待约五分钟。终端折行时可在自己电脑上打开提示的临时链接再扫码。若企微拒绝创建或接口有变，使用 `init bot --manual`。不要在共享终端或被录屏时扫码。
- `doctor bot` 仅检查必填项。`bot` 显示「已认证」才表示订阅成功。同一机器人只保留一个运行实例。连接建立后掉线会尝试重连，首次认证失败会退出。
- 只处理企微投递的普通文本回调。默认群消息触发由企微的 @ 机制决定。使用常规机器人接收设置，勿启用全量群消息推送。图片、文件、引用里的额外内容及智能助理代调不处理。
- 通过 msgid 在当前进程中保留最多一万条、十分钟的去重记录。进程重启后记录清空。若回执不明，不会主动重发。需要多实例或严格去重时请接入持久化队列。

<a id="keys"></a>
## 存档密钥和管理后台

1. 在「我的企业」查找企业 ID。会话内容存档配置处获取专用 Secret，按实际部署环境添加可信 IP。云主机可能经过 NAT，确认企微看到的公网出口地址。后台菜单可能因版本和权限不同而变化。
2. 有旧密钥时，用与后台公钥相配的 RSA 2048 位无口令 PEM 私钥。输入绝对路径最直观。企业私钥由企业保管，无法仅靠 Secret 恢复。不要为测试覆盖已上线的公钥。
3. 新建密钥时，程序会拒绝覆盖已有文件。上传公钥需包含 BEGIN PUBLIC KEY 和 END PUBLIC KEY 两行。私钥仅保存在受控机器。若向导中途退出，可重跑并填已有的 `private.pem`。
4. 轮换密钥时，先备份，另建目录生成新密钥，例如 `uv run wecom --config ./next/config.toml keygen`。添加公钥后按真实版本号配置，保留仍需使用的旧私钥。再次运行初始化会替换对应配置节，轮换请直接编辑文件。

```toml
[archive.keys]
"1" = "private.pem"
"2" = "next/private.pem"
```

向导保存后检查配置时，`doctor archive` 只加载密钥和运行 SDK 本地初始化。`doctor archive --online` 从 seq 0 尝试读取一条，若有数据会解密校验，不写入 SQLite。这只能验证该条涉及的密钥版本。正式同步会保存授权范围内所有返回的消息类型，包括非文本和事件。附件只按需下载，不自动打开。

<a id="env"></a>
## 环境变量

运行时非空环境变量优先于同名配置字段，适合由密钥管理服务注入。向导把输入值保存在配置文件中。完全依赖环境变量时可跳过向导，存档仍需配置 `[archive.keys]`。

| 变量 | 用途 |
| --- | --- |
| `WECOM_BOT_ID`、`WECOM_BOT_SECRET` | 机器人 ID 和 Secret |
| `WECOM_CORP_ID`、`WECOM_ARCHIVE_SECRET` | 企业 ID 和会话存档 Secret |
| `WECOM_AI_KEY` | 只在启用模型时作为 Bearer Token 提交 |

请从可信来源加载配置，特别是模型 endpoint。除回环地址外仅接受 HTTPS。不要把密钥作为命令行参数。指定配置路径请放在子命令之前，且在之后的每条命令中保持一致。

## 同步和排错

| 现象 | 怎么处理 |
| --- | --- |
| SDK 下载失败 | 从[企微开发文档](https://developer.work.weixin.qq.com/document/path/91774)下载本平台 v4 压缩包，无需解压，执行 `uv run wecom sdk --file 文件路径`。仅接受[已固定摘要的版本](../wecom_examples/installer.py)。 |
| SDK 加载失败 | 确认使用 64 位 Python。Windows 检查 x64 Visual C++ 运行库。Linux 建议使用 Ubuntu 或 Debian 等 glibc 环境，检查 CA 根证书和动态库依赖。 |
| 在线试拉报错 | 核对企业 ID、存档 Secret 和出口 IP。确认在配置的企业中已开通目标员工。记录错误码并查阅[官方错误说明](https://developer.work.weixin.qq.com/document/path/91551)。 |
| 试拉为空 | 检查开通时间、可拉取窗口、成员范围和客户授权。用已获授权的测试会话产生一条新的测试消息，再检查。 |
| 解密失败或版本缺失 | 按报错的公钥版本号核对私钥。修复后重新运行，失败批次的进度不会前移。不要删除数据库跳过错误。 |
| 数据没有更新 | 核对配置路径和企业 ID。同一企业只启动一个同步进程。`--limit` 在 archive 中表示每批条数，在 export/report 中表示最近记录数。 |
| 模型没有应答 | 检查完整 Chat Completions URL、模型名称、鉴权和网络。只使用受信任的模型端点。 |

`archive --watch 30` 是前台任务。网络、密钥或 SDK 错误会让进程非零退出，便于服务管理器报警和重启。部署时可用 systemd 的 `Restart=on-failure` 和 `RestartSec=60`，监控最后成功时间和磁盘空间。SDK 在子进程执行，单次解密超时会结束子进程，未提交的一批将重试。不要依赖企微长期保存待拉取的数据。

数据库文件名按企业 ID 的 SHA-256 区分。文件名不能保护数据库内容。使用专用系统账号，限制目录访问，配置磁盘加密，按实际授权、撤回与保留要求处理本地副本。导出和待办报告可能含敏感数据，避免写进持续集成日志或共享目录。离线摘录只匹配关键词，不对历史撤回、拒绝或跨批次闭环做判断。
