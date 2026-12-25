import asyncio
import logging
import re
import sys
import time
from collections import OrderedDict

from aibot import WSClient, WSClientOptions, generate_req_id

from . import ai
from .config import Problem

# SDK 调试日志包含完整消息，默认关闭，只输出本程序的状态。
quiet = logging.getLogger("wecom.sdk")
quiet.disabled = True


def local_reply(text):
    clean = re.sub(r"^@\S+\s*", "", text.strip()).strip().lower()
    if clean in {"ping", "测试", "在吗"}:
        return "pong · 企业微信长连接正常"
    return "已收到文本。发送 ping 测试连接。管理员可配置模型并用 bot --ai 开启智能问答。"


class Handler:
    def __init__(self, model=None):
        self.model = model
        self.seen = OrderedDict()

    async def reply(self, client, frame):
        body = frame.get("body", {})
        msgid = body.get("msgid")
        text = (body.get("text") or {}).get("content")
        if (
            not msgid
            or body.get("msgtype") != "text"
            or not isinstance(text, str)
            or not text.strip()
            or body.get("compat_info")
            or body.get("chattype") not in {"single", "group"}
        ):
            return
        now = time.monotonic()
        while self.seen and now - next(iter(self.seen.values())) > 600:
            self.seen.popitem(last=False)
        if msgid in self.seen:
            return
        self.seen[msgid] = now
        if len(self.seen) > 10000:
            self.seen.popitem(last=False)
        stream = generate_req_id("stream")
        try:
            if self.model is None:
                answer = local_reply(text)
            else:
                await client.reply_stream(frame, stream, "正在整理回答…", False)
                try:
                    answer = await ai.ask(
                        self.model, "你是企业内部问答助手。简洁回答，无法确认时明确说明。", text
                    )
                except Problem as exc:
                    print(exc, file=sys.stderr)
                    answer = "暂时无法连接问答服务，请稍后再试。"
            await client.reply_stream(
                frame, stream, answer.encode()[:16000].decode(errors="ignore"), True
            )
            print("企微已确认接收回复。", flush=True)
        except Exception:  # noqa: BLE001 - 不回显上游异常中的会话信息
            print("回复未获确认，为避免重复发送，不自动重试。", file=sys.stderr)


async def run(settings, model=None):
    if model is not None:
        ai.validate(model)
    handler = Handler(model)
    delay = 1
    was_ready = False
    while True:
        ready, failed = asyncio.Event(), asyncio.Event()
        client = WSClient(
            WSClientOptions(
                bot_id=settings["bot_id"],
                secret=settings["secret"],
                logger=quiet,
                max_reconnect_attempts=0,
            )
        )
        client.on("authenticated", ready.set)
        client.on("disconnected", lambda *_, event=failed: event.set())
        client.on("error", lambda *_, event=failed: event.set())

        @client.on("message.text")
        async def receive(frame, current=client):
            await handler.reply(current, frame)

        try:
            async with asyncio.timeout(25):
                await client.connect()
                while not ready.is_set() and not failed.is_set():
                    await asyncio.sleep(0.1)
            if not ready.is_set():
                raise Problem("未能认证。请检查 Bot ID、Secret、长连接模式及网络。")
            print("已认证，等待单聊或群内 @ 的文本。按 Ctrl+C 停止。", flush=True)
            was_ready = True
            delay = 1
            while client.is_connected and not failed.is_set():
                await asyncio.sleep(1)
        except (TimeoutError, Problem) as exc:
            if not was_ready:
                if isinstance(exc, Problem):
                    raise
                raise Problem("机器人连接超时，请核对网络和长连接配置。") from None
        finally:
            client.disconnect()
            await asyncio.sleep(0)
        print(f"连接断开，{delay} 秒后重连。", file=sys.stderr)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 30)
