"""隔离原生库，通过进程管道传输参数，不在命令行中暴露凭据。"""

import ctypes as c
import json
import multiprocessing
import os

from .archive_tls import archive_tls
from .config import Problem


def _bind(path):
    lib = c.CDLL(str(path))
    ptr, string, number = c.c_void_p, c.c_char_p, c.c_int
    specs = {
        "NewSdk": (ptr,),
        "Init": (number, ptr, string, string, string),
        "DestroySdk": (None, ptr),
        "GetChatData": (number, ptr, c.c_uint64, c.c_uint, string, string, number, ptr),
        "DecryptData": (number, string, string, ptr),
        "NewSlice": (ptr,),
        "FreeSlice": (None, ptr),
        "GetContentFromSlice": (ptr, ptr),
        "GetSliceLen": (number, ptr),
        "NewMediaData": (ptr,),
        "FreeMediaData": (None, ptr),
        "GetMediaData": (number, ptr, string, string, string, string, number, ptr),
        "GetOutIndexBuf": (ptr, ptr),
        "GetData": (ptr, ptr),
        "GetIndexLen": (c.c_uint64, ptr),
        "GetDataLen": (c.c_uint64, ptr),
        "IsMediaDataFinish": (number, ptr),
    }
    for name, (result, *args) in specs.items():
        func = getattr(lib, name)
        func.restype, func.argtypes = result, args
    return lib


def _check(code, method):
    if code == 10001:
        raise Problem(
            f"企微 {method} 返回网络错误 10001，请检查网络、代理和 CA 证书。Linux 下请核对 SSL_CERT_FILE。"
        )
    if code == 301052:
        raise Problem(f"企微 {method} 返回 301052，会话存档服务已过期，请联系管理员。")
    if code:
        raise Problem(f"企微 {method} 返回错误码 {code}，请检查凭据、可信 IP 和密钥版本。")


def _bytes(ptr, length):
    if length == 0:
        return b""
    if not ptr or length < 0 or length > 256 * 1024**2:
        raise Problem("SDK 返回的缓冲区无效。")
    return c.string_at(ptr, length)


def _request(lib, sdk, action, args):
    if action == "media":
        buf = lib.NewMediaData()
        if not buf:
            raise Problem("SDK 无法分配媒体缓冲区。")
        try:
            index, file_id = args
            _check(
                lib.GetMediaData(sdk, index, file_id.encode(), b"", b"", 25, buf), "GetMediaData"
            )
            return (
                _bytes(lib.GetData(buf), lib.GetDataLen(buf)),
                _bytes(lib.GetOutIndexBuf(buf), lib.GetIndexLen(buf)),
                bool(lib.IsMediaDataFinish(buf)),
            )
        finally:
            lib.FreeMediaData(buf)

    buf = lib.NewSlice()
    if not buf:
        raise Problem("SDK 无法分配消息缓冲区。")
    try:
        if action == "pull":
            seq, limit = args
            _check(lib.GetChatData(sdk, seq, limit, b"", b"", 25, buf), "GetChatData")
        elif action == "decrypt":
            key, body = args
            _check(lib.DecryptData(key, body.encode(), buf), "DecryptData")
        else:
            raise Problem("未知 SDK 操作。")
        data = json.loads(_bytes(lib.GetContentFromSlice(buf), lib.GetSliceLen(buf)).rstrip(b"\0"))
        if not isinstance(data, dict):
            raise Problem("SDK 消息格式异常。")
        if action == "pull":
            _check(int(data["errcode"]), "GetChatData")
            return data.get("chatdata", [])
        return data
    finally:
        lib.FreeSlice(buf)


def _worker(conn, path, corp_id, secret):
    try:
        with open(os.devnull, "wb") as sink:
            for fd in (1, 2):
                os.dup2(sink.fileno(), fd)
        cert_path, _ = archive_tls()
        lib = _bind(path)
        handle = lib.NewSdk()
        if not handle:
            raise Problem("NewSdk 初始化失败。")
        try:
            _check(lib.Init(handle, corp_id.encode(), secret.encode(), cert_path), "Init")
            conn.send((True, None))
            while (request := conn.recv()) is not None:
                conn.send((True, _request(lib, handle, *request)))
        finally:
            lib.DestroySdk(handle)
    except Problem as exc:
        conn.send((False, str(exc)))
    except (OSError, AttributeError):
        conn.send((False, "SDK 加载失败，请检查系统架构、运行库及 SDK 版本。"))
    except Exception:  # noqa: BLE001 - 不把原始异常送回父进程
        conn.send((False, "SDK 返回异常，请检查密钥版本和网络。"))
    finally:
        conn.close()


class Finance:
    def __init__(self, path, settings):
        ctx = multiprocessing.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.proc = ctx.Process(
            target=_worker, args=(child, path, settings["corp_id"], settings["secret"])
        )
        self.proc.start()
        child.close()

    def __enter__(self):
        try:
            self.call(None)
        except BaseException:
            self.close()
            raise
        return self

    def call(self, action, *args):
        try:
            if action:
                self.pipe.send((action, args))
            if not self.pipe.poll(35 if action in {"media", "pull"} else 10):
                self.proc.kill()
                raise Problem("SDK 超时，子进程已终止，请重试。本批游标未提交。")
            ok, result = self.pipe.recv()
        except (OSError, EOFError):
            raise Problem("SDK 子进程意外退出，请核对平台和 SDK 依赖。") from None
        if not ok:
            raise Problem(result)
        return result

    def close(self):
        try:
            self.pipe.send(None)
        except OSError:
            pass
        self.pipe.close()
        self.proc.join(1)
        if self.proc.is_alive():
            self.proc.kill()
            self.proc.join()

    def __exit__(self, *args):
        self.close()
