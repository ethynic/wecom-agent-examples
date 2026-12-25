import getpass
import json
import os
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

import qrcode
import tomli_w

DEFAULT = Path.home() / ".wecom-examples" / "config.toml"
QR = "https://work.weixin.qq.com/ai/qc/"


class Problem(Exception):
    """可直接显示给用户的错误，禁止拼入凭据或消息内容。"""


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def read(path):
    if not path.exists():
        return {}
    try:
        cfg = tomllib.loads(path.read_text("utf-8-sig"))
    except (tomllib.TOMLDecodeError, UnicodeError):
        raise Problem("配置格式错误，请与 config.example.toml 对照，Windows 路径可用 /。") from None
    if not all(isinstance(value, dict) for value in cfg.values()):
        raise Problem("配置应分为 [bot]、[archive]、[ai] 等小节。")
    return cfg


def required(cfg, section):
    settings = cfg.get(section, {}).copy()
    names = {
        "bot": {"bot_id": "WECOM_BOT_ID", "secret": "WECOM_BOT_SECRET"},
        "archive": {"corp_id": "WECOM_CORP_ID", "secret": "WECOM_ARCHIVE_SECRET"},
    }
    for key, env in names[section].items():
        value = os.getenv(env) or settings.get(key)
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise Problem(f"请运行 init {section} 或填写 [{section}].{key}（也可设置 {env}）。")
        settings[key] = value.strip()
    return settings


def qr_request(action, **params):
    try:
        with urlopen(QR + action + "?" + urlencode(params), timeout=12) as r:
            data = json.load(r)["data"]
        if isinstance(data, dict):
            return data
    except (KeyError, TypeError, OSError, ValueError):
        pass
    raise Problem("无法访问企微扫码服务，请检查网络，或运行 init bot --manual。")


def scan():
    platform = {"darwin": 1, "win32": 2, "linux": 3}.get(sys.platform, 0)
    auth = qr_request("generate", source="wecom-cli", plat=platform)
    code, url = auth.get("scode"), auth.get("auth_url", "")
    if (
        not code
        or not url
        or urlsplit(url).netloc != "work.weixin.qq.com"
        or not url.startswith("https://")
    ):
        raise Problem("扫码地址异常，请使用 init bot --manual。")
    print("用企业微信扫码并在手机上确认机器人和企业。二维码和链接请勿分享。")
    qr = qrcode.QRCode(border=3)
    qr.add_data(url)
    try:
        qr.print_ascii(invert=True, tty=False)
    except UnicodeEncodeError:
        pass
    print(
        "终端显示不全时，在本机浏览器打开",
        QR + "gen?" + urlencode({"source": "wecom-cli", "scode": code}),
    )
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        status = qr_request("query_result", scode=code)
        if status.get("status") == "success":
            info = status.get("bot_info") or {}
            return {"bot_id": info.get("botid"), "secret": info.get("secret")}
        if status.get("status") in ("expired", "cancelled", "canceled"):
            break
        time.sleep(3)
    raise Problem("扫码取消或超时。重新运行 init bot 获取新二维码。")


def keygen(folder):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    private = folder / "private.pem"
    public = folder / "public.pem"
    if private.exists() or public.exists():
        raise Problem("已有 private.pem 或 public.pem，未覆盖。请核对原密钥，或换新目录生成。")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with private.open("xb") as f:
        private.chmod(0o600)
        f.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    with public.open("xb") as f:
        f.write(
            key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )
    print(f"请离线备份 {private}，只将 {public} 的完整内容粘贴到企微后台。")
    return private


def load_keys(folder, settings):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    paths = settings.get("keys")
    if not isinstance(paths, dict) or not paths:
        raise Problem("请在 [archive.keys] 配置公钥版本号与私钥路径。")
    keys = {}
    for version, path in paths.items():
        if not version.isdecimal() or not isinstance(path, str):
            raise Problem("请检查 [archive.keys]，左侧为数字版本号，右侧为路径。")
        try:
            key = serialization.load_pem_private_key((folder / path).read_bytes(), password=None)
            if not isinstance(key, rsa.RSAPrivateKey) or key.key_size != 2048:
                raise ValueError()
        except (OSError, ValueError, TypeError):
            raise Problem(
                f"无法读取版本 {version} 的私钥，请检查路径和 RSA 2048 位无口令 PEM 格式。"
            ) from None
        keys[version] = key
    return keys


def initialize(path, section, manual):
    cfg = read(path)
    if cfg.get(section) and input(f"将替换 [{section}] 整节，确认请输入 yes > ") != "yes":
        raise Problem("已取消，配置未变。")
    if section == "bot":
        if manual:
            print("在智能机器人中选择 API 模式，使用长连接。")
            values = {
                "bot_id": input("Bot ID > ").strip(),
                "secret": getpass.getpass("Bot Secret > ").strip(),
            }
        else:
            values = scan()
    else:
        print("请先开通会话内容存档，确认授权范围，配置服务器出口 IP。")
        values = {
            "corp_id": input("企业 ID > ").strip(),
            "secret": getpass.getpass("存档 Secret > ").strip(),
        }
        existing = input("已有私钥请填 PEM 路径，首次开通按回车生成密钥 > ").strip()
        if not existing:
            keygen(path.parent)
        version = input("后台显示的公钥版本号 > ").strip()
        values["keys"] = {version: existing or "private.pem"}
        load_keys(path.parent, values)
    if not all(values.values()):
        raise Problem("凭据不完整，未写入配置。请重试或手工填写。")
    cfg[section] = values
    save(path, tomli_w.dumps(cfg).encode())
    print(f"已写入 {path}，请妥善保管。")
    if section == "archive":
        from .installer import install

        install(path.parent)
    print(f"下一步运行 uv run wecom doctor {section}，再运行 uv run wecom {section}。")
