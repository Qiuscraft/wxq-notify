import json

import pytest

from wxq_notify import chat


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "time_ns", lambda: 1_000_000_000)
    (tmp_path / "PrivateChatUnReadMsg11-100").write_text("[]")
    return chat.FriendChat(tmp_path), tmp_path / "11100200"


def event(seq, ts=1100, **fields):
    return {
        "ReceiverUID": 100,
        "SenderInfo": {"UID": 200, "BaseInfo": {"Name": "棋友"}},
        "TimeStamp": ts,
        "Nonce": seq,
        "MsgSeq": seq,
        "MsgType": 2,
        "MsgData": "一起玩吗",
        **fields,
    }


def save(file, *rows):
    file.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def test_new_messages_only_and_ignore_outgoing(cache):
    watcher, path = cache
    save(
        path,
        event(1, 900),
        event(2, ReceiverUID=200, SenderInfo={"UID": 100}),
        event(3),
    )
    assert watcher.poll(details=True) == ["棋友：一起玩吗"]
    assert watcher.poll(details=True) == []
    save(path, event(3), event(4), event(5, MsgData="第二条"))
    assert watcher.poll(details=True) == ["棋友：一起玩吗", "棋友：第二条"]


def test_retry_half_written_file_and_ignore_replay(cache):
    watcher, path = cache
    path.write_text("[")
    assert not watcher.poll(details=True) and watcher.retrying
    save(path, event(1))
    assert watcher.poll(details=False) == [""] and not watcher.retrying
    save(path, event(1), event(2, MsgType=3, MsgData="opaque"))
    assert watcher.poll(details=True) == ["棋友：收到一条新消息"]


def test_ignore_other_files_and_invalid_records(cache):
    watcher, path = cache
    save(path.with_name("777777"), event(1))
    save(path, {}, None, event(2, SenderInfo={"UID": 300}), event(3, TimeStamp=None))
    assert watcher.poll(details=True) == []


def test_wait_for_directory(tmp_path):
    watcher = chat.FriendChat(tmp_path / "missing")
    assert not watcher.poll(details=True)
    assert not watcher.ready
