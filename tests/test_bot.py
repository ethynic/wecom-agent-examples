import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest
import websockets
from websockets.protocol import State

from wecom_examples import ai, bot, config


def frame(chat="group"):
    return {
        "cmd": "aibot_msg_callback",
        "headers": {"req_id": "r1"},
        "body": {
            "msgid": "m1",
            "chattype": chat,
            "msgtype": "text",
            "text": {"content": "@助手 ping"},
        },
    }


def test_scan_preserves_archive(tmp_path, monkeypatch, capsys):
    path = tmp_path / "config.toml"
    path.write_text('[archive]\ncorp_id="example"')
    call = Mock(
        side_effect=[
            {"scode": "test", "auth_url": "https://work.weixin.qq.com/demo"},
            {"status": "pending"},
            {"status": "success", "bot_info": {"botid": "demo", "secret": "dummy_value"}},
        ]
    )
    monkeypatch.setattr(config, "qr_request", call)
    monkeypatch.setattr(config.time, "sleep", lambda _: None)
    config.initialize(path, "bot", False)
    assert config.read(path) == {
        "bot": {"bot_id": "demo", "secret": "dummy_value"},
        "archive": {"corp_id": "example"},
    }
    assert "dummy_value" not in capsys.readouterr().out
    call.assert_called_with("query_result", scode="test")


@pytest.mark.parametrize("status", ["expired", "cancelled"])
def test_abort_scan(monkeypatch, tmp_path, status):
    monkeypatch.setattr(
        config,
        "qr_request",
        Mock(
            side_effect=[
                {"scode": "test", "auth_url": "https://work.weixin.qq.com/demo"},
                {"status": status},
            ]
        ),
    )
    path = tmp_path / "config.toml"
    with pytest.raises(config.Problem):
        config.initialize(path, "bot", False)
    assert not path.exists()


def test_manual_and_override(monkeypatch, tmp_path):
    path = tmp_path / "config.toml"
    monkeypatch.setattr("builtins.input", lambda _: "bot1")
    monkeypatch.setattr(config.getpass, "getpass", lambda _: "example")
    config.initialize(path, "bot", True)
    monkeypatch.setenv("WECOM_BOT_SECRET", "override")
    assert config.required(config.read(path), "bot")["secret"] == "override"
    assert config.read(path)["bot"]["secret"] == "example"


def test_official_sdk_exchange(monkeypatch, capsys):
    # 只替换网络传输，走官方 SDK 的订阅、事件分发、回复及 ACK。
    async def exercise():
        queue, done = asyncio.Queue(), asyncio.Event()
        sent = []

        class Transport:
            state = State.OPEN

            async def send(self, raw):
                packet = json.loads(raw)
                sent.append(packet)
                await queue.put(json.dumps({"headers": packet["headers"], "errcode": 0}))
                if packet["cmd"] == "aibot_subscribe":
                    await queue.put(json.dumps(frame()))
                    await queue.put(json.dumps(frame()))
                else:
                    done.set()

            async def close(self, **kwargs):
                self.state = State.CLOSED

            def __aiter__(self):
                return self

            async def __anext__(self):
                return await queue.get()

        monkeypatch.setattr(websockets, "connect", AsyncMock(return_value=Transport()))
        task = asyncio.create_task(bot.run({"bot_id": "demo", "secret": "example_only"}))
        await asyncio.wait_for(done.wait(), 3)
        await asyncio.sleep(0.15)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert [p["cmd"] for p in sent] == ["aibot_subscribe", "aibot_respond_msg"]
        assert sent[1]["headers"] == frame()["headers"]
        assert sent[1]["body"]["stream"]["finish"]
        assert "pong" in sent[1]["body"]["stream"]["content"]

    asyncio.run(exercise())
    out = capsys.readouterr()
    assert "example_only" not in out.out + out.err
    assert "已确认" in out.out


def test_ai_stream(monkeypatch):
    client = AsyncMock()
    monkeypatch.setattr(ai, "ask", AsyncMock(return_value="完成"))
    asyncio.run(bot.Handler({"model": "demo"}).reply(client, frame("single")))
    start, finish = client.reply_stream.await_args_list
    assert start.args[1] == finish.args[1]
    assert start.args[-1] is False and finish.args[2:] == ("完成", True)


def test_skip_unrelated():
    client = AsyncMock()
    data = frame()
    data["body"]["msgtype"] = "image"
    asyncio.run(bot.Handler().reply(client, data))
    client.reply_stream.assert_not_called()


def test_remote_model_requires_https():
    with pytest.raises(config.Problem):
        ai.validate({"model": "demo", "endpoint": "http://example.org/v1/chat/completions"})
