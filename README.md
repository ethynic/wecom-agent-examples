# 企业微信接入智能体

[![测试](https://github.com/ethynic/wecom-agent-examples/actions/workflows/checks.yml/badge.svg)](https://github.com/ethynic/wecom-agent-examples/actions/workflows/checks.yml) · [下载版本](https://github.com/ethynic/wecom-agent-examples/releases) · [配置模板](config.example.toml) · [常见问题](docs/guide.md)

通过企业微信官方接口跑通两件事。两个示例彼此独立，都可以先不接大模型。

| 你想做什么 | 选哪个示例 | 需要什么 |
| --- | --- | --- |
| 在单聊或内部群 @ 机器人，原会话收到回复 | [智能机器人](#bot) | 用企业微信扫码，或提供 Bot ID 和 Secret |
| 增量保存已获授权的客户单聊、群聊，整理待办 | [会话内容存档](#archive) | 管理员开通存档、配置可信 IP 和公钥 |

机器人只接收企微推给它的文本。存档只读取企业获准获取的消息，不能用它代替员工给客户发消息。本项目由社区维护，独立于企业微信和任何桌面客户端工具。

## 先跑一个离线示例

只想试用，且已装好 uv？一条命令即可运行发布版，无需克隆仓库。

```bash
uvx --from https://github.com/ethynic/wecom-agent-examples/releases/download/v0.1.0/wecom_agent_examples-0.1.0-py3-none-any.whl wecom demo
```

要继续配置和修改代码，已安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Git 的用户，运行下面三行。uv 会准备 Python 和依赖。

```bash
git clone https://github.com/ethynic/wecom-agent-examples.git
cd wecom-agent-examples
uv run wecom demo
```

看到 `pong` 和三条虚构的请求、处理反馈、待确认事项，说明安装成功。示例把同一批记录输入两次，只输出一份。首次安装需要联网，演示本身不访问企微或模型。

没有 Git 可以[下载 ZIP](https://github.com/ethynic/wecom-agent-examples/archive/refs/heads/main.zip) 解压，在项目目录运行最后一行。另见 [pip 和 Docker 安装](docs/guide.md#install)。

<a id="bot"></a>
## 1 · 扫码接入机器人

```bash
uv run wecom init bot
uv run wecom bot
```

1. 用手机企业微信扫描终端二维码，核对目标企业、机器人和可见范围后确认。凭据自动保存到当前用户主目录的 `.wecom-examples/config.toml`。二维码和临时链接也要保密。
2. 第二条命令显示「已认证」后保持终端运行。单聊发送 `ping`，再在测试内部群里 @ 机器人并发送 `ping`。两处均应收到 `pong`。群里发普通消息检查不会触发。按 Ctrl+C 停止。
3. 需要真正的问答时，按[模型配置](#ai)开启。默认只做本地连通性应答。

**已有机器人或无法扫码**　用 `uv run wecom init bot --manual` 输入 Bot ID 和 Secret，或按下方模板写配置。机器人须选择 API 模式和长连接。无需部署公网回调地址。扫码依照[企微官方插件安装工具](https://www.npmjs.com/package/@wecom/wecom-openclaw-cli)的流程实现，入口变化或企业权限受限时可直接手填。

<a id="archive"></a>
## 2 · 接入会话内容存档

支持 Windows x64、Linux x86-64 和 Linux ARM64。macOS 可用 Docker。**扫码不能开通企业存档，也不能替代管理员授权。**

1. 管理员在[企微管理后台](https://work.weixin.qq.com/)开通「会话内容存档」，选择成员，确认所购版本覆盖目标会话。按企业要求完成告知和授权，排除拒绝或未获授权的范围。配置运行机器的公网出口 IP，准备企业 ID 和存档专用 Secret。
2. 运行 `uv run wecom init archive`。首次开通可按回车生成密钥对。把提示路径下 `public.pem` 的完整内容填入后台，在终端输入后台显示的公钥版本号。**已有存档服务请直接使用原私钥和对应版本号**，先看[密钥管理](docs/guide.md#keys)。向导会自动下载、校验官方 SDK v4。
3. 运行以下命令。先确认能读，再决定是否落盘。没有可拉取消息时，在线检查无法验证私钥匹配情况。

```bash
uv run wecom doctor archive --online
uv run wecom archive
uv run wecom report --limit 30
```

`archive` 从上次进度拉到空批后退出。持续同步用 `uv run wecom archive --watch 30`，空闲时每 30 秒检查一次。企微[限制了可拉取的时间窗口](https://developer.work.weixin.qq.com/document/path/91774)，请及时同步并监控中断。程序按企业分库，按 msgid 去重，整批解密入库成功才推进 seq。

`report` 默认从最近的文本中按关键词摘录线索，保留原文、seq 和 msgid。它不能判定事项是否已闭环。`uv run wecom export --limit 10` 输出最近十条明文 JSON Lines。若某条消息的 seq 为 123 且含直接附件，可用 `uv run wecom media 123 photo.jpg` 下载。

> 存档数据库、导出和配置均为本地明文。请使用受控目录和加密磁盘，限制访问并设置留存、备份与销毁流程。不要把私钥、凭据、真实消息或日志贴到 Issue。示例不自动判定同意状态或清除历史数据。

## 直接填配置文件

按 [config.example.toml](config.example.toml) 建立 `~/.wecom-examples/config.toml`，只保留需要的小节。Windows 的 `~` 指用户主目录。也可给每条命令指定文件，例如 `uv run wecom --config ./config.toml doctor bot`。密钥相对路径、数据库和 SDK 都以配置所在目录为准。

```toml
[bot]
bot_id = ""
secret = ""

[archive]
corp_id = ""
secret = ""

[archive.keys]
"1" = "private.pem"
```

请替换空字段和实际版本号。需要生成新密钥可运行 `uv run wecom keygen`。运行 `uv run wecom doctor bot` 或 `uv run wecom doctor archive` 检查配置。两者均不发送消息。也支持[环境变量](docs/guide.md#env)。

<a id="ai"></a>
## 让模型回答问题或整理待办

在配置文件末尾添加下面的小节，填写企业允许使用的 Chat Completions 兼容端点和已部署模型名。需要鉴权时通过环境变量 `WECOM_AI_KEY` 提供令牌。

```toml
[ai]
endpoint = "http://127.0.0.1:11434/v1/chat/completions"
model = "替换为已部署的模型名"
```

| 命令 | 会传给模型的数据 |
| --- | --- |
| `uv run wecom bot --ai` | 当前发给机器人的文本，回复回到原会话 |
| `uv run wecom report --limit 30 --ai` | 最近 30 条发送类文本的内容、发送方标识、时间和 seq，按会话分开请求 |

默认不调用模型。启用前确认数据处理范围。报告只打印在本地，需人工核对，不自动发送给客户。模型只能看到本次提供的内容，可能遗漏或误判。

## 开发与反馈

```bash
uv run --locked pytest -q
uv run --locked ruff check
uv run --locked ruff format --check
```

从 [机器人处理函数](wecom_examples/bot.py)、[存档同步](wecom_examples/archive.py) 和 [模型适配](wecom_examples/ai.py) 开始修改。反馈时请提供平台、命令、错误码和虚构样例。

参考 [企业微信机器人 Python SDK](https://github.com/WecomTeam/wecom-aibot-python-sdk)、[接收消息](https://developer.work.weixin.qq.com/document/path/100719)、[会话内容存档](https://developer.work.weixin.qq.com/document/path/91360) 和 [获取会话内容](https://developer.work.weixin.qq.com/document/path/91774)。

项目代码采用 [MIT](LICENSE)。官方存档 SDK 在用户机器单独下载，适用其自身条款。
