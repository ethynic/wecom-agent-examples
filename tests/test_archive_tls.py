"""用本地 CA 包和模拟 SDK 检查 Linux 和 Windows 的初始化，不访问企微。"""

import os
import platform
import shutil
import ssl
from unittest.mock import Mock

import certifi
import pytest

from wecom_examples import installer, native
from wecom_examples.config import Problem


@pytest.fixture
def linux(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    system = tmp_path / "system.pem"
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: Mock(cafile=str(system)))
    return system


def start_worker(monkeypatch):
    lib = Mock()
    lib.NewSdk.return_value = 42
    lib.Init.return_value = 0
    conn = Mock()
    conn.recv.return_value = None
    monkeypatch.setattr(native, "_bind", lambda _: lib)
    # 在测试进程中调用 worker 时，保留 pytest 的输出描述符。
    monkeypatch.setattr(native, "os", Mock(wraps=os, devnull=os.devnull, dup2=Mock()))
    native._worker(conn, "dummy", "corp", "sample")
    return lib, conn


def test_linux_passes_system_ca_to_sdk(linux, monkeypatch):
    shutil.copyfile(certifi.where(), linux)
    lib, conn = start_worker(monkeypatch)
    lib.Init.assert_called_once_with(42, b"corp", b"sample", os.fsencode(linux))
    conn.send.assert_called_once_with((True, None))


def test_linux_explicit_ca_wins(linux, monkeypatch, tmp_path):
    shutil.copyfile(certifi.where(), linux)
    bundle = tmp_path / "企业 CA.pem"
    shutil.copyfile(certifi.where(), bundle)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SSL_CERT_FILE", bundle.name)
    lib, _ = start_worker(monkeypatch)
    lib.Init.assert_called_once_with(42, b"corp", b"sample", os.fsencode(bundle))


@pytest.mark.parametrize("invalid", [None, False, True])
def test_linux_falls_back_to_certifi(linux, monkeypatch, invalid):
    if invalid is None:
        monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: Mock(cafile=None))
    elif invalid:
        linux.write_text("not a PEM file")
    lib, _ = start_worker(monkeypatch)
    lib.Init.assert_called_once_with(42, b"corp", b"sample", os.fsencode(certifi.where()))


def test_bad_override_stops_before_init_and_download(linux, tmp_path, monkeypatch):
    shutil.copyfile(certifi.where(), linux)
    bad = tmp_path / "bad.pem"
    bad.write_text("not a certificate")
    monkeypatch.setenv("SSL_CERT_FILE", str(bad))
    lib, conn = start_worker(monkeypatch)
    lib.Init.assert_not_called()
    ok, error = conn.send.call_args.args[0]
    assert not ok and "SSL_CERT_FILE" in error
    download = Mock()
    monkeypatch.setattr(installer, "urlopen", download)
    with pytest.raises(Problem, match="SSL_CERT_FILE"):
        installer.install(tmp_path)
    download.assert_not_called()


def test_no_usable_ca_fails_closed(linux, monkeypatch):
    monkeypatch.setattr(certifi, "where", lambda: str(linux))
    lib, conn = start_worker(monkeypatch)
    lib.Init.assert_not_called()
    ok, error = conn.send.call_args.args[0]
    assert not ok and "certifi" in error


def test_download_uses_verified_tls_when_system_bundle_missing(linux, monkeypatch, tmp_path):
    download = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(installer, "urlopen", download)
    with pytest.raises(Problem, match="无法获取 SDK"):
        installer.install(tmp_path)
    context = download.call_args.kwargs["context"]
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.cert_store_stats()["x509_ca"] > 0


def test_windows_keeps_sdk_default(monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setenv("SSL_CERT_FILE", "not-used-by-windows-sdk")
    lib, _ = start_worker(monkeypatch)
    lib.Init.assert_called_once_with(42, b"corp", b"sample", b"")


@pytest.mark.parametrize(("code", "hint"), [(10001, "网络"), (301052, "已过期")])
def test_sdk_error_hints(code, hint):
    with pytest.raises(Problem) as err:
        native._check(code, "GetChatData")
    assert all(value in str(err.value) for value in ("GetChatData", str(code), hint))
