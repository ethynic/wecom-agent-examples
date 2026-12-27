"""为 Linux 版存档 SDK 和安装包下载选择同一份可信 CA 证书。"""

import os
import platform
import ssl

import certifi

from .config import Problem


def _bundle(path: str) -> tuple[bytes, ssl.SSLContext]:
    absolute = os.path.abspath(path)
    if not os.path.isfile(absolute):
        raise FileNotFoundError()
    # SDK Init 只保存路径。先加载 PEM，让本地检查也能发现缺失或损坏的文件。
    context = ssl.create_default_context(cafile=absolute)
    return os.fsencode(absolute), context


def archive_tls() -> tuple[bytes, ssl.SSLContext | None]:
    """分别返回 SDK Init 的 cert_path 和 urllib 使用的 TLS 上下文。"""
    if platform.system() != "Linux":
        return b"", None

    override = os.getenv("SSL_CERT_FILE")
    if override:
        try:
            return _bundle(override)
        except (OSError, ValueError):
            raise Problem(
                "无法加载 SSL_CERT_FILE，请指定可读的 PEM 格式 CA 证书包，或取消该变量。"
            ) from None

    system = ssl.get_default_verify_paths().cafile
    if system:
        try:
            return _bundle(system)
        except (OSError, ValueError):
            pass
    try:
        return _bundle(certifi.where())
    except (OSError, ValueError):
        raise Problem(
            "无法加载 Linux CA 证书，请检查 ca-certificates、certifi 或设置 SSL_CERT_FILE。"
        ) from None
