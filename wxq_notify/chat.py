"""Read new incoming records from WXQ's local FriendChat cache."""

import json
import re
from pathlib import Path
from time import time_ns

CHAT_DIR = Path.home() / "AppData/LocalLow/Tencent/osgameCNOfficial/Cache/FriendChat"
ACCOUNT = re.compile(r"PrivateChatUnReadMsg([0-9]+)-([0-9]+)")


def incoming(row: dict, prefix: str, owner: str, filename: str) -> bool:
    sender = row.get("SenderInfo")
    if not isinstance(sender, dict):
        return False
    peer = str(sender.get("UID"))
    return (
        str(row.get("ReceiverUID")) == owner
        and peer != owner
        and filename == prefix + peer
    )


def preview(row: dict) -> str:
    sender = row["SenderInfo"].get("BaseInfo")
    name = sender.get("Name") if isinstance(sender, dict) else None
    data = row.get("MsgData")
    text = data.strip() if row.get("MsgType") == 2 and isinstance(data, str) else ""
    text = text or "收到一条新消息"
    return f"{name}：{text}" if isinstance(name, str) and name else text


class FriendChat:
    def __init__(self, directory: Path = CHAT_DIR):
        self.directory = directory
        self.ready = False
        self.retrying = False
        self._since = time_ns() // 1_000_000
        self._files = {}
        self._seen = {}

    def poll(self, *, details: bool) -> list[str]:
        """Only open changed conversations. Do not store names or bodies."""
        self.retrying = False
        try:
            paths = list(self.directory.iterdir())
        except FileNotFoundError:
            self.ready = False
            return []
        # PrivateChatUnReadMsg<zone>-<owner> identifies the prefix of
        # conversation files named <zone><owner><friend>.
        accounts = {
            match[1] + match[2]: match[2]
            for path in paths
            if (match := ACCOUNT.fullmatch(path.name))
        }
        self.ready = bool(accounts)
        events = []
        for path in paths:
            if not path.name.isascii() or not path.name.isdigit() or path.is_symlink():
                continue
            prefixes = [p for p in accounts if path.name.startswith(p)]
            if not prefixes:
                continue
            try:
                stat = path.stat()
                stamp = (stat.st_mtime_ns, stat.st_size)
                if stamp == self._files.get(path.name):
                    continue
                if stat.st_mtime_ns // 1_000_000 < self._since:
                    self._files[path.name] = stamp
                    continue
                rows = json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(rows, list):
                    self.retrying = True
                    continue
            except (OSError, ValueError):
                # The client can truncate a file before writing the next snapshot.
                self.retrying = True
                continue
            self._files[path.name] = stamp
            seen = self._seen.setdefault(path.name, set())
            for row in rows:
                if not isinstance(row, dict):
                    continue
                ts = row.get("TimeStamp")
                if type(ts) is not int or ts < self._since:
                    continue
                if not any(incoming(row, p, accounts[p], path.name) for p in prefixes):
                    continue
                key = (ts, str(row.get("MsgSeq")), str(row.get("Nonce")))
                if key in seen:
                    continue
                seen.add(key)
                events.append((ts, preview(row) if details else ""))
        events.sort(key=lambda item: item[0])
        return [body for _, body in events]
