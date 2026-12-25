"""本机联调示例。默认启动演示服务，--check 用合成问题检查配置的端点。"""

import argparse
import asyncio
from pathlib import Path

from aiohttp import web

from wecom_examples import ai, config

QUESTION = "演示服务台几点下班？"


async def answer(question: str) -> str:
    """接入自己的智能体时，在这里调用其异步接口并返回一段文本。"""
    if "下班" in question:
        return "演示服务台工作日 18:00 下班。"
    return f"本机演示服务已连通。你可以问我「{QUESTION}」"


async def chat(request):
    try:
        data = await request.json()
        question = data["messages"][-1]["content"]
        if data["model"] != "demo-agent" or not isinstance(question, str):
            raise ValueError()
    except (ValueError, KeyError, IndexError, TypeError):
        raise web.HTTPBadRequest(text="请检查 model 和 messages。") from None
    text = await answer(question)
    return web.json_response({"choices": [{"message": {"role": "assistant", "content": text}}]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="向配置的智能体发送一条演示问题")
    parser.add_argument("--config", type=Path, default=config.DEFAULT)
    args = parser.parse_args()
    if args.check:
        try:
            options = config.read(args.config.expanduser()).get("ai", {})
            print(asyncio.run(ai.ask(options, "请用中文简短回答。", QUESTION)))
        except config.Problem as exc:
            raise SystemExit(str(exc)) from None
        return

    app = web.Application()
    app.router.add_post("/v1/chat/completions", chat)
    web.run_app(app, host="127.0.0.1", port=18765, access_log=None)


if __name__ == "__main__":
    main()
