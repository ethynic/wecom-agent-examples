import base64
import sqlite3
import zipfile
from contextlib import closing
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives.asymmetric import padding

from wecom_examples import ai, archive, config, installer, native


@pytest.fixture
def keys(tmp_path):
    config.keygen(tmp_path)
    return config.load_keys(tmp_path, {"keys": {"4": "private.pem"}})


def encrypted(key, seq, msgid="id1"):
    wrapped = key.public_key().encrypt(b"sample-only", padding.PKCS1v15())
    return {
        "seq": seq,
        "msgid": msgid,
        "publickey_ver": 4,
        "encrypt_random_key": base64.b64encode(wrapped).decode().rstrip("="),
        "encrypt_chat_msg": "example-ciphertext",
    }


def test_resume_and_dedupe(tmp_path, keys):
    maximum = 2**64 - 1
    initial = [encrypted(keys["4"], maximum), encrypted(keys["4"], 2)]

    def sdk(action, *args):
        if action == "pull":
            return initial if args[0] == 0 else []
        assert action == "decrypt" and args == (b"sample-only", "example-ciphertext")
        return {"msgtype": "text", "text": {"content": "请安排发货"}, "action": "send"}

    client = Mock()
    client.call.side_effect = sdk
    with closing(archive.database(tmp_path, "demo")) as db:
        assert archive.batch(db, client, keys, 20) == 2
    with closing(archive.database(tmp_path, "demo")) as db:
        assert archive.position(db) == maximum
        assert archive.batch(db, client, keys, 20) == 0
        client.call.assert_called_with("pull", maximum, 20)
    rows = archive.recent(tmp_path, "demo", 10, True)
    assert len(rows) == 1
    assert archive.recent(tmp_path, "other", 10) == []
    result = ai.review(rows + rows)
    assert len(result) == 1
    assert result[0]["负责人"] == result[0]["截止时间"] == "待确认"


def test_missing_key_rolls_back(tmp_path, keys):
    a = encrypted(keys["4"], 1)
    client = Mock()
    client.call.side_effect = [[a, dict(a, publickey_ver=5, seq=2)], {"msgid": "id1"}]
    with closing(archive.database(tmp_path, "test")) as db:
        with pytest.raises(config.Problem, match="版本 5"):
            archive.batch(db, client, keys, 20)
        assert archive.position(db) == 0
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == 0


def test_storage_failure_rolls_back(tmp_path, keys):
    client = Mock()
    client.call.side_effect = [[encrypted(keys["4"], 1)], {"msgid": "id1"}]
    with closing(archive.database(tmp_path, "test")) as db:
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON messages BEGIN SELECT RAISE(ABORT,'disk'); END"
        )
        with pytest.raises(sqlite3.IntegrityError):
            archive.batch(db, client, keys, 20)
        assert archive.position(db) == 0


def test_key_no_overwrite(tmp_path, keys):
    before = (tmp_path / "private.pem").read_bytes()
    with pytest.raises(config.Problem):
        config.keygen(tmp_path)
    assert before == (tmp_path / "private.pem").read_bytes()


def test_media(tmp_path):
    client = Mock()
    dest = tmp_path / "photo"
    client.call.side_effect = [(b"a\0", b"i", False), (b"b", b"", True)]
    archive.media(client, "file", dest)
    assert dest.read_bytes() == b"a\0b"
    client.call.assert_called_with("media", b"i", "file")
    with pytest.raises(FileExistsError):
        archive.media(client, "file", dest)


def test_no_partial_media(tmp_path):
    client = Mock()
    client.call.return_value = (b"a", b"", False)
    with pytest.raises(config.Problem):
        archive.media(client, "id", tmp_path / "photo")
    assert not (tmp_path / "photo").exists()


def test_refuse_wrong_sdk(tmp_path, monkeypatch):
    package = tmp_path / "lib.zip"
    with zipfile.ZipFile(package, "w") as z:
        z.writestr("C_sdk/file.dll", b"invalid")
    monkeypatch.setattr(installer, "build", lambda: ("lib.zip", "C_sdk/file.dll", "bad"))
    with pytest.raises(config.Problem, match="摘要"):
        installer.install(tmp_path, package)
    assert not (tmp_path / "sdk/file.dll").exists()


def test_timeout_kills_native_worker():
    sdk = object.__new__(native.Finance)
    sdk.pipe = Mock()
    sdk.proc = Mock()
    sdk.pipe.poll.return_value = False
    with pytest.raises(config.Problem, match="超时"):
        sdk.call("decrypt", b"test", "test")
    sdk.proc.kill.assert_called_once()
