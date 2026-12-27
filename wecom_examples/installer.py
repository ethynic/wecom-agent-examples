"""只从企微 CDN 获取已固定摘要的 v4 库，不解压任意归档路径。"""

import hashlib
import io
import platform
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

from .archive_tls import archive_tls
from .config import Problem, save

BASE = "https://wwcdn.weixin.qq.com/node/wwcomm/"
BUILDS = {
    ("Windows", "x86_64"): (
        "sdk_win_v4.c01a82f8.zip",
        "C_sdk/FinanceSdkDemo/WeWorkFinanceSdk.dll",
        "20e85b03a82059afae90d4597f2f7fcd1e9f55997155ef3be3811f512d31f579",
    ),
    ("Linux", "x86_64"): (
        "sdk_x86_v4_20261022.113b0111.tgz",
        "C_sdk/libWeWorkFinanceSdk_C.so",
        "d6738cc1c0182d7c89ddad8fd492fac1a6fac111a8efb32d65f9778917501cc2",
    ),
    ("Linux", "aarch64"): (
        "sdk_arm_v4_20261022.4ce4e9d4.tgz",
        "C_sdk/libWeWorkFinanceSdk_C.so",
        "30f2a637d6bc0e47a81ec49d6f5d15dbe009ac5682a3c3a44d68024665f74655",
    ),
}


def build():
    machine = platform.machine().lower()
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    target = (platform.system(), arch)
    if target not in BUILDS or sys.maxsize < 2**32:
        raise Problem(
            "存档请使用 Windows x64 或 Linux x86_64/arm64 和 64 位 Python。macOS 可用 Docker。"
        )
    return BUILDS[target]


def install(folder, package=None):
    name, member, digest = build()
    dest = folder / "sdk" / Path(member).name
    if not package and dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
        return dest
    try:
        if package:
            raw = package.read_bytes()
        else:
            print("正在下载企业微信会话存档 SDK v4 …", file=sys.stderr)
            _, context = archive_tls()
            with urlopen(BASE + name, timeout=60, context=context) as r:
                raw = r.read(100 * 1024**2)
        data = io.BytesIO(raw)
        if name.endswith(".zip"):
            with zipfile.ZipFile(data) as archive:
                blob = archive.read(member)
        else:
            with tarfile.open(fileobj=data, mode="r:gz") as archive:
                blob = archive.extractfile(member).read()
    except (OSError, KeyError, zipfile.BadZipFile, tarfile.TarError, EOFError):
        raise Problem(
            f"无法获取 SDK。请下载 {BASE + name} 后运行 sdk --file 压缩包路径。"
        ) from None
    if hashlib.sha256(blob).hexdigest() != digest:
        raise Problem("SDK 摘要不匹配，已停止安装。请核对官方 v4 版本。")
    save(dest, blob)
    return dest
