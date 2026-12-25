# 机器人对接智能体指南

[返回首页](../README.md) · [机器人配置](bot.md) · [部署手册](guide.md)

机器人通过 **HTTP POST** 把本次文本交给智能体，再把回答发回原会话。只需运行一个机器人实例。对接前先用普通模式测通[单聊 ping](bot.md#verify)，按 Ctrl+C 停止。智能体服务可以单独测试，无需机器人凭据。

| 你现在有什么 | 从哪里开始 |
| --- | --- |
| 想先看完整效果，还没有模型或 API Key | [本机演示](#demo) |
| 已有兼容 Chat Completions 的智能体网关或模型 | [填写端点并检查](#connect) |
| 只有自建 HTTP 服务、业务函数或工作流 | [适配已有智能体](#adapter) |

<a id="demo"></a>
## 1　用固定答案跑通一次

以下示例使用源码中的 [examples/agent.py](../examples/agent.py)。它只监听本机，按关键词回答虚构的服务台问题，不需要下载模型。请在两个终端中进入同一项目目录。使用独立终端环境，确保没有设置 `WECOM_AI_KEY`，避免把已有令牌交给演示服务。

**终端 A**　启动示例服务并保持运行。

```bash
uv run python examples/agent.py
```

**终端 B**　在机器人使用的 `~/.wecom-examples/config.toml` 中添加下列配置，保留已有的 `[bot]`。如果已有 `[ai]`，请备份后编辑该节，避免重复声明。

```toml
[ai]
endpoint = "http://127.0.0.1:18765/v1/chat/completions"
model = "demo-agent"
```

先单独检查智能体。此命令只把固定问题「演示服务台几点下班？」发给所配置的端点，不会连接企微或读取归档。

```bash
uv run python examples/agent.py --check
```

看到「演示服务台工作日 18:00 下班。」后，运行 `uv run wecom bot --ai`。等终端显示「已认证」，在企微单聊问同一个问题。应先看到「正在整理回答…」，再收到演示答案。完成后在两个终端各按 Ctrl+C。要恢复固定的 `ping` 应答，运行 `uv run wecom bot`。

<a id="connect"></a>
## 2　换成自己的智能体

向服务提供方确认完整 URL、模型或智能体标识，以及鉴权方式。仅支持返回普通 JSON 的 Chat Completions 兼容端点。请先确认企业允许把问题发往该地址。

```toml
[ai]
endpoint = "https://agent.example.com/v1/chat/completions"
model = "替换为服务端接受的标识"
```

这里的域名是占位示例。`endpoint` 必须包含完整路径，程序不会自动拼接路径或跟随重定向。本机 `localhost`、`127.0.0.1` 和 `::1` 可用 HTTP，其他主机须用 HTTPS。服务无需鉴权时跳过下一步。

**需要 Bearer Token 时**，在即将运行检查和机器人的同一个终端设置 `WECOM_AI_KEY`。不要把令牌写进仓库。程序不会自动加载 `.env`。

Windows PowerShell

```powershell
$env:WECOM_AI_KEY = [System.Net.NetworkCredential]::new('', (Read-Host '智能体令牌' -AsSecureString)).Password
```

Linux / macOS 的 Bash

```bash
read -rsp '智能体令牌 ' WECOM_AI_KEY
echo
export WECOM_AI_KEY
```

**先检查，再启动**。检查会调用真实服务，可能计费。确认得到非空回答后执行第二行。若使用自定义配置，两条命令都要指定同一份文件。

```bash
uv run python examples/agent.py --check
uv run wecom bot --ai
```

自定义路径示例

```bash
uv run python examples/agent.py --config ./config.toml --check
uv run wecom --config ./config.toml bot --ai
```

在企微里问一个只有你的智能体能回答的测试问题，核对原会话中的答案。开启 `--ai` 后 `ping` 也会发送给智能体。配置或环境变量修改后需重启机器人。

<a id="adapter"></a>
## 3　适配已有智能体

客户端实现见 [ai.ask](../wecom_examples/ai.py)。收到普通文本后，机器人发送 `Content-Type: application/json`。如果设置了令牌，还会带上 `Authorization: Bearer …`。请求形如

```json
{
  "model": "demo-agent",
  "messages": [
    {"role": "system", "content": "你是企业内部问答助手。简洁回答，无法确认时明确说明。"},
    {"role": "user", "content": "演示服务台几点下班？"}
  ]
}
```

接口须在 50 秒内返回 HTTP 200 和 JSON，`choices[0].message.content` 为非空字符串。下面是最小响应。

```json
{"choices":[{"message":{"role":"assistant","content":"演示服务台工作日 18:00 下班。"}}]}
```

如果现有平台使用不同的请求格式、鉴权头或流式事件，可以复用示例服务的 `chat` 函数，只改 `answer(question)`。

1. 用平台的客户端把 `question` 映射到工作流输入，平台私钥留在适配服务中。
2. 等待工作流完成并返回最终文字。若上游是 SSE 流，先合并文字再返回。机器人会将等待提示和最终答案分两次更新到同一条企微回复。
3. 用 `--check` 验证后再接入企微。示例服务没有访问控制，只用于本机演示，不能直接暴露到公网。

**会话和权限边界**　每次请求只带系统提示和当前文本，可能含 @ 名称。默认不传员工 ID、群 ID、历史消息、附件或存档数据库。不要把所有员工映射到同一个有记忆的会话。若需要多轮记忆、身份鉴权或工具执行权限，应在[机器人处理函数](../wecom_examples/bot.py)中按可信身份和会话隔离后再接入。机器人最终答案最多保留 16,000 个 UTF-8 字节。

## 故障排查

| 现象 | 检查方法 |
| --- | --- |
| 仍是固定回复 | 确认原进程已停止，当前命令带 `--ai`，且只有一个机器人实例 |
| HTTP 401 或 403 | 确认令牌在启动进程中生效，服务接受 Bearer 鉴权且有模型访问权限 |
| HTTP 404 或 400 | 核对完整端点、模型标识和请求结构，网页聊天地址不能直接使用 |
| 检查失败或超时 | 检查 DNS、证书、50 秒时限及返回结构。Docker 内的回环地址指容器自身 |
| 只看到等待提示或临时失败 | 在终端查看脱敏错误，单独跑 `--check`。不要把用户问题、令牌或完整请求日志发到公开 Issue |

`report --ai` 也会使用同一端点，但它会提交已存档的文本及部分元数据。启用机器人问答不会自动开启归档或报告。详见[归档报告的数据范围](archive.md#report)。
