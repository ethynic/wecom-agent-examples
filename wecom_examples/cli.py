import argparse
import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import config
from .config import Problem, required
from .installer import install
from .native import Finance


def parser():
    cli = argparse.ArgumentParser(prog="wecom", description="企业微信智能机器人与会话内容存档")
    cli.add_argument(
        "--config", type=Path, default=config.DEFAULT, help=f"配置文件（默认 {config.DEFAULT}）"
    )
    subs = cli.add_subparsers(dest="cmd", required=True, title="命令")
    subs.add_parser("demo", help="离线示例，无需账号")
    init = subs.add_parser("init", help="初始化一个功能")
    init.add_argument("section", choices=["bot", "archive"])
    init.add_argument("--manual", action="store_true", help="手填机器人凭据")
    subs.add_parser("keygen", help="在配置目录生成存档密钥对")
    sdk = subs.add_parser("sdk", help="安装并检查企微存档 SDK v4")
    sdk.add_argument("--file", type=Path, help="已下载的官方 v4 压缩包")
    doc = subs.add_parser("doctor", help="检查配置，不发送消息")
    doc.add_argument("section", choices=["bot", "archive"])
    doc.add_argument("--online", action="store_true", help="存档试拉一条密文，不入库")
    b = subs.add_parser("bot", help="启动机器人")
    b.add_argument("--ai", action="store_true", help="向配置的模型发送收到的文本")
    a = subs.add_parser("archive", help="从上次进度同步到没有新消息")
    a.add_argument("--limit", type=int, default=100, help="每批条数（1 到 1000）")
    a.add_argument("--watch", type=int, metavar="秒", help="持续同步，空闲时等待的秒数")
    export = subs.add_parser("export", help="以 JSON Lines 输出最近的明文")
    report = subs.add_parser("report", help="提取最近文本里的待办线索")
    for sub in (export, report):
        sub.add_argument("--limit", type=int, default=20)
    report.add_argument("--ai", action="store_true", help="将选中的文本交给配置的模型归纳")
    m = subs.add_parser("media", help="下载一条已存档消息的附件")
    m.add_argument("seq", type=int)
    m.add_argument("output", type=Path)
    return cli


def demo():
    from . import ai, bot

    print("机器人演示 · @小助手 ping →", bot.local_reply("@小助手 ping"))
    texts = ["请把新版报价单发给我。", "报价单已发送。", "能否确认交付日期？"]
    rows = [
        {
            "seq": i,
            "message": {
                "msgid": f"demo-{i}",
                "action": "send",
                "msgtype": "text",
                "text": {"content": t},
            },
        }
        for i, t in enumerate(texts, 1)
    ]
    print("虚构存档 · 重复输入两次，按 msgid 去重")
    print(json.dumps(ai.review(rows + rows), ensure_ascii=False, indent=2))


def run(args):
    path = args.config.expanduser().resolve()
    folder, cmd = path.parent, args.cmd
    if cmd == "demo":
        return demo()
    if cmd == "init":
        return config.initialize(path, args.section, args.manual)
    if cmd == "keygen":
        return config.keygen(folder)
    if cmd == "sdk":
        library = install(folder, args.file)
        with Finance(library, {"corp_id": "demo", "secret": "demo"}):
            print("SDK v4 校验、加载和本地初始化通过", library)
        return

    cfg = config.read(path)
    if cmd == "bot" or (cmd == "doctor" and args.section == "bot"):
        settings = required(cfg, "bot")
        if cmd == "doctor":
            if args.online:
                raise Problem("机器人请直接运行 bot 检查认证，避免占用已有连接。")
            print("机器人凭据已填写。运行 bot 后看到“已认证”才表示连接成功。")
            return
        from . import bot

        return asyncio.run(bot.run(settings, cfg.get("ai", {}) if args.ai else None))
    from . import archive

    if cmd in ("export", "report"):
        from . import ai

        corp = os.getenv("WECOM_CORP_ID") or cfg.get("archive", {}).get("corp_id")
        if not corp or not isinstance(corp, str) or not corp.strip():
            raise Problem("请先配置 archive.corp_id。")
        if args.limit <= 0:
            raise Problem("--limit 必须为正整数。")
        rows = archive.recent(folder, corp.strip(), args.limit, cmd == "report")
        if not rows:
            print("本地没有匹配的记录，请先运行 archive。", file=sys.stderr)
        elif cmd == "export":
            for row in rows:
                print(json.dumps(row, ensure_ascii=False))
        elif args.ai:
            asyncio.run(ai.summarize(rows, cfg.get("ai", {})))
        else:
            print(json.dumps(ai.review(rows), ensure_ascii=False, indent=2))
        return
    settings = required(cfg, "archive")
    if cmd == "doctor":
        keys = config.load_keys(folder, settings)
        with Finance(install(folder), settings) as sdk:
            print("存档凭据格式、私钥和 SDK 初始化通过，尚未校验企业权限。")
            if args.online:
                rows = sdk.call("pull", 0, 1)
                if rows:
                    archive.decode(sdk, keys, rows[0])
                    print("试拉和解密成功，未保存消息，未改变进度。")
                else:
                    print("试拉成功，无可用消息，尚未验证解密。")
    elif cmd == "media":
        archive.download(folder, settings, args.seq, args.output)
        print("已保存到", args.output)
    else:
        if not 1 <= args.limit <= 1000 or (args.watch is not None and args.watch < 1):
            raise Problem("每批 1 至 1000 条，轮询间隔至少 1 秒。")
        archive.sync(folder, settings, args.limit, args.watch)


def main():
    if os.name == "posix":
        os.umask(0o077)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        run(parser().parse_args())
    except KeyboardInterrupt:
        sys.exit(130)
    except Problem as exc:
        sys.exit(f"提示：{exc}")
    except FileExistsError:
        sys.exit("目标文件已存在，未覆盖。")
    except (OSError, sqlite3.Error, EOFError) as exc:
        sys.exit(f"读写失败（{type(exc).__name__}），请检查文件路径、权限、磁盘或终端。")
    except (KeyError, ValueError, TypeError, AttributeError):
        sys.exit("配置或上游数据格式异常，请检查配置类型和官方接口版本。")
