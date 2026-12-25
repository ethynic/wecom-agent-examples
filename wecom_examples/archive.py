import base64
import hashlib
import json
import sqlite3
import time
from contextlib import closing

from cryptography.hazmat.primitives.asymmetric import padding

from .config import Problem, load_keys
from .installer import install
from .native import Finance


def database(folder, corp):
    # 定长十进制文本保留整个 uint64 范围，并能直接按字典序排序。
    name = hashlib.sha256(corp.encode()).hexdigest() + ".sqlite3"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(folder / name)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS messages (
            msgid TEXT PRIMARY KEY, seq TEXT NOT NULL, body TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS by_seq ON messages(seq);
        CREATE TABLE IF NOT EXISTS progress (
            id INTEGER PRIMARY KEY CHECK(id=1), seq TEXT NOT NULL
        );
        INSERT OR IGNORE INTO progress VALUES(1, '00000000000000000000');
    """)
    return db


def position(db):
    return int(db.execute("SELECT seq FROM progress").fetchone()[0])


def decode(sdk, keys, row):
    version = str(row["publickey_ver"])
    if version not in keys:
        if not version.isdecimal():
            raise Problem("无效的 publickey_ver。")
        raise Problem(f"缺少公钥版本 {version} 的私钥，请补充 [archive.keys] 后重试。")
    try:
        encoded = "".join(row["encrypt_random_key"].split())
        cipher = base64.b64decode(encoded + "=" * (-len(encoded) % 4), validate=True)
        random_key = keys[version].decrypt(cipher, padding.PKCS1v15())
        if not random_key or b"\0" in random_key:
            raise ValueError()
        plain = sdk.call("decrypt", random_key, row["encrypt_chat_msg"])
    except (ValueError, Problem) as exc:
        reason = str(exc) if isinstance(exc, Problem) else "请核对私钥。"
        raise Problem(f"seq={row['seq']} 解密失败（公钥版本 {version}）。{reason}") from None
    msgid = row.get("msgid") or plain.get("msgid")
    if not msgid or plain.get("msgid", msgid) != msgid:
        raise Problem("解密结果的 msgid 与外层记录不符，停止同步。")
    plain["msgid"] = msgid
    return plain


def batch(db, sdk, keys, limit):
    start = position(db)
    rows = sdk.call("pull", start, limit)
    if not isinstance(rows, list):
        raise Problem("返回数据缺少消息列表。")
    if not rows:
        return 0
    pending = []
    for row in rows:
        seq = row["seq"]
        if type(seq) is not int or not start < seq < 2**64:
            raise Problem("SDK 返回无效或未前进的 seq，已停止。")
        body = decode(sdk, keys, row)
        pending.append((body["msgid"], f"{seq:020d}", json.dumps(body, ensure_ascii=False)))
    last = max(item[1] for item in pending)
    with db:
        changed = db.execute(
            "UPDATE progress SET seq=? WHERE id=1 AND seq=?", (last, f"{start:020d}")
        )
        if not changed.rowcount:
            raise Problem("另一进程已同步，请只运行一个存档任务。")
        db.executemany("INSERT INTO messages VALUES(?,?,?) ON CONFLICT(msgid) DO NOTHING", pending)
    return len(rows)


def sync(folder, settings, limit, watch):
    keys = load_keys(folder, settings)
    library = install(folder)
    with closing(database(folder, settings["corp_id"])) as db:
        print("本地明文数据库", db.execute("PRAGMA database_list").fetchone()[2], flush=True)
        with Finance(library, settings) as sdk:
            while True:
                count = batch(db, sdk, keys, limit)
                print(f"本批处理 {count} 条，进度 seq={position(db)}", flush=True)
                if not count:
                    if not watch:
                        return
                    time.sleep(watch)


def recent(folder, corp, limit, text_only=False):
    where = (
        "WHERE json_extract(body,'$.msgtype')='text' AND json_extract(body,'$.action')='send'"
        if text_only
        else ""
    )
    with closing(database(folder, corp)) as db:
        rows = db.execute(
            f"SELECT seq,body FROM messages {where} ORDER BY seq DESC LIMIT ?", (limit,)
        )
        return [
            {"seq": int(seq), "message": json.loads(body)}
            for seq, body in reversed(rows.fetchall())
        ]


def media(sdk, file_id, dest):
    index = b""
    with dest.open("xb") as f:
        try:
            while True:
                data, next_index, done = sdk.call("media", index, file_id)
                f.write(data)
                if done:
                    return
                if not next_index or next_index == index:
                    raise Problem("媒体分片没有前进，请重试。")
                index = next_index
        except BaseException:
            f.close()
            dest.unlink(missing_ok=True)
            raise


def download(folder, settings, seq, dest):
    with closing(database(folder, settings["corp_id"])) as db:
        row = db.execute("SELECT body FROM messages WHERE seq=?", (f"{seq:020d}",)).fetchone()
    if row:
        body = json.loads(row[0])
        part = body.get(body.get("msgtype"))
        if isinstance(part, dict) and part.get("sdkfileid"):
            with Finance(install(folder), settings) as sdk:
                media(sdk, part["sdkfileid"], dest)
            return
    raise Problem("未找到该 seq 或对应消息无直接 sdkfileid。请用 export 核对。")
