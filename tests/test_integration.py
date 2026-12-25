"""只用临时目录、虚构凭据和本机服务。"""

import asyncio
import json

from aiohttp import web

from wecom_examples import ai, cli, config


def test_archive_init(monkeypatch, tmp_path, capsys):
    prompts = iter(["sample", "", "3"])
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    monkeypatch.setattr(config.getpass, "getpass", lambda _: "not-a-real-secret")
    monkeypatch.setattr("wecom_examples.installer.install", lambda folder: None)
    path = tmp_path / "config.toml"
    cli.run(cli.parser().parse_args(["--config", str(path), "init", "archive"]))
    cfg = config.read(path)
    assert cfg["archive"]["corp_id"] == "sample"
    assert list(config.load_keys(tmp_path, cfg["archive"])) == ["3"]
    assert (tmp_path / "public.pem").read_text().startswith("-----BEGIN PUBLIC KEY-----")
    assert "not-a-real-secret" not in capsys.readouterr().out


def test_report_separates_chats(monkeypatch, capsys):
    monkeypatch.setenv("WECOM_AI_KEY", "local-test-only")
    requests = []

    async def answer(request):
        assert request.headers["Authorization"] == "Bearer local-test-only"
        data = await request.json()
        requests.append(json.loads(data["messages"][1]["content"]))
        return web.json_response({"choices": [{"message": {"content": "待确认"}}]})

    async def scenario():
        app = web.Application()
        app.router.add_post("/v1/chat/completions", answer)
        runner = web.AppRunner(app)
        await runner.setup()
        try:
            await web.TCPSite(runner, "127.0.0.1", 0).start()
            port = runner.addresses[0][1]
            opts = {"endpoint": f"http://127.0.0.1:{port}/v1/chat/completions", "model": "demo"}
            rows = [
                {
                    "seq": n,
                    "message": {
                        "from": sender,
                        "tolist": [receiver],
                        "text": {"content": "测试"},
                        "msgid": "redacted",
                        "extra": "private",
                    },
                }
                for n, (sender, receiver) in enumerate([("A", "B"), ("B", "A"), ("A", "C")])
            ]
            await ai.summarize(rows, opts)
        finally:
            await runner.cleanup()

    asyncio.run(scenario())
    assert [[x["seq"] for x in batch] for batch in requests] == [[0, 1], [2]]
    assert "private" not in str(requests)
    assert "local-test-only" not in capsys.readouterr().out
