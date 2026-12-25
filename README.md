# 企业微信智能机器人与会话内容存档

[![测试](https://github.com/ethynic/wecom-agent-examples/actions/workflows/checks.yml/badge.svg)](https://github.com/ethynic/wecom-agent-examples/actions/workflows/checks.yml) · [下载](https://github.com/ethynic/wecom-agent-examples/releases) · [配置模板](config.example.toml) · [MIT 许可证](LICENSE)

用企业微信官方接口，把员工的问题交给智能体回答，或把企业获准存档的对话同步到本地。两个功能可以独立运行。机器人使用出站长连接，无需公网回调地址。存档按进度拉取，不能代替员工给客户发消息。

| 想完成的事 | 从这里开始 | 成功时能看到什么 |
| --- | --- | --- |
| 让机器人在单聊、内部群中回复 | [机器人配置指南](docs/bot.md) | 单聊发 `ping`，收到 `pong` |
| 接入自己的智能体或模型 | [机器人对接智能体指南](docs/agent.md) | 在原会话收到智能体的回答 |
| 同步会话、下载附件、整理待办 | [会话归档配置指南](docs/archive.md) | 本地 SQLite 数据库、同步进度和可核对的消息 |
| 在电脑或服务器长期运行 | [部署手册](docs/guide.md) | 能查看日志、停止、重启和恢复进度 |

## 先试用，再接入企业

已装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 可以直接运行发布版。首次安装需要联网，演示只使用虚构数据，无需企微账号或模型密钥。

```bash
uvx --from https://github.com/ethynic/wecom-agent-examples/releases/download/v0.1.0/wecom_agent_examples-0.1.0-py3-none-any.whl wecom demo
```

看到 `pong` 和三条去重后的待办线索，说明本地环境能运行示例。要继续接入，请下载源码。后续命令都在含 `pyproject.toml` 的项目根目录执行。

```bash
git clone https://github.com/ethynic/wecom-agent-examples.git
cd wecom-agent-examples
uv sync --locked
```

也可以[下载 ZIP](https://github.com/ethynic/wecom-agent-examples/archive/refs/heads/main.zip) 解压进入目录，执行最后一行。没有 uv 或使用 Docker 请看[安装方式](docs/guide.md#install)。

<a id="bot"></a>
## 启动机器人

首次使用，运行 `uv run wecom init bot`，用手机企业微信扫码确认。二维码过期后重新运行即可。已有 Bot ID 和 Secret 可改用 `uv run wecom init bot --manual`，或[直接填写配置文件](docs/bot.md#file)。

```bash
uv run wecom doctor bot
uv run wecom bot
```

看到「已认证」后，保持终端运行。单聊机器人发送 `ping`，应收到 `pong · 企业微信长连接正常`。重启只运行最后一行。常规模式处理文本，群聊请在内部群里 @ 机器人。

<a id="ai"></a>
### 让智能体回答

先按[智能体指南](docs/agent.md)设置 `[ai]`，再按 Ctrl+C 停止原进程，用 `uv run wecom bot --ai` 启动。同一个机器人只运行一个实例。默认关闭模型调用，打开后会将收到的文本发到所配置的服务。

<a id="archive"></a>
## 启动会话内容存档

**首次开通请先读[管理员准备步骤](docs/archive.md#admin)。** 扫码只配置机器人。存档需要单独开通、确认成员范围和授权、配置可信 IP 与公钥。已有存档服务的企业请保留原密钥和版本号。

```bash
uv run wecom init archive
uv run wecom doctor archive --online
```

在线检查最多试拉一条，不入库。确认授权范围和存储位置后，运行以下命令同步并查看最近 30 条文本中的待办线索。

```bash
uv run wecom archive
uv run wecom report --limit 30
```

持续同步用 `uv run wecom archive --watch 30`。和机器人一起运行时，请开第二个终端。默认报告使用本地关键词，不调用模型。

## 配置和数据存放在哪里

默认目录是当前用户主目录下的 `.wecom-examples`，Docker 使用 `/data`。向导写入 `config.toml`，存档私钥和数据库也默认放在该目录。运行时可[指定其他目录或使用环境变量](docs/guide.md#env)。

**配置、私钥、数据库和导出可能包含明文敏感数据。** 请限制文件访问权限，使用加密存储。向 [Issues](https://github.com/ethynic/wecom-agent-examples/issues) 反馈时，只提供平台、命令、脱敏错误码和虚构样例。

本项目由社区维护，使用[企微机器人 Python SDK](https://github.com/WecomTeam/wecom-aibot-python-sdk)和[企微会话存档 SDK](https://developer.work.weixin.qq.com/document/path/91774)。项目代码使用 MIT 许可证。存档 SDK 由程序单独下载，适用其自身条款。
