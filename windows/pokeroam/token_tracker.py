"""Fast, read-only local scanner for Claude Code JSONL and Antigravity SQLite token logs."""
from __future__ import annotations

import datetime
import json
import os
import sqlite3
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple


def _win_long_path(path: Path | str) -> str:
    """Adds Windows extended-length path prefix (\\\\?\\) so paths >260 chars (e.g. Claude subagents) are never skipped."""
    s = str(path)
    if sys.platform != "win32":
        return s
    abs_path = os.path.abspath(s)
    if abs_path.startswith("\\\\?\\"):
        return abs_path
    if abs_path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + abs_path[2:]
    return "\\\\?\\" + abs_path


@dataclass(frozen=True)
class TokenScanResult:
    day_key: str
    claude_today: int
    antigravity_today: int


@dataclass
class _FileCache:
    mtime: float
    size: int
    wal_mtime: float
    wal_size: int
    today_tokens: int
    day_key: str


class TokenTracker:
    def __init__(self) -> None:
        self._cache: Dict[str, _FileCache] = {}

    def scan_today(self) -> TokenScanResult:
        now = datetime.datetime.now().astimezone()
        start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        day_key = now.strftime("%Y-%m-%d")

        claude = self._scan_claude_today(start_of_today, day_key)
        agy = self._scan_antigravity_today(start_of_today, day_key)
        return TokenScanResult(day_key=day_key, claude_today=claude, antigravity_today=agy)

    # MARK: - Claude Code JSONL

    def _scan_claude_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        root = Path.home() / ".claude" / "projects"
        if not root.is_dir():
            return 0

        today_epoch = start_of_today.timestamp()
        total = 0

        for dirpath, _dirnames, filenames in os.walk(_win_long_path(root)):
            for fname in filenames:
                if not fname.endswith(".jsonl"):
                    continue
                fpath = _win_long_path(os.path.join(dirpath, fname))
                try:
                    st = os.stat(fpath)
                except OSError:
                    continue
                if st.st_mtime < today_epoch:
                    continue

                cached = self._cache.get(fpath)
                if (
                    cached
                    and cached.mtime == st.st_mtime
                    and cached.size == st.st_size
                    and cached.day_key == day_key
                ):
                    total += cached.today_tokens
                    continue

                parsed = self._parse_claude_jsonl_today(fpath, start_of_today)
                self._cache[fpath] = _FileCache(
                    mtime=st.st_mtime,
                    size=st.st_size,
                    wal_mtime=0.0,
                    wal_size=0,
                    today_tokens=parsed,
                    day_key=day_key,
                )
                total += parsed

        return total

    @staticmethod
    def _parse_claude_jsonl_today(fpath: str, start_of_today: datetime.datetime) -> int:
        per_req: Dict[str, int] = {}
        fallback = 0
        start_utc = start_of_today.astimezone(datetime.timezone.utc)

        try:
            with open(fpath, "rb") as f:
                for raw_line in f:
                    if b'"usage"' not in raw_line:
                        continue
                    try:
                        obj = json.loads(raw_line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    ts_str = obj.get("timestamp")
                    if not isinstance(ts_str, str):
                        continue
                    dt = _parse_iso8601(ts_str)
                    if dt is None or dt < start_utc:
                        continue

                    msg = obj.get("message")
                    if not isinstance(msg, dict):
                        continue
                    usage = msg.get("usage")
                    if not isinstance(usage, dict):
                        continue

                    tokens = (
                        int(usage.get("input_tokens") or 0)
                        + int(usage.get("output_tokens") or 0)
                        + int(usage.get("cache_creation_input_tokens") or 0)
                        + int(usage.get("cache_read_input_tokens") or 0)
                    )
                    if tokens <= 0:
                        continue

                    key = obj.get("requestId") or msg.get("id") or obj.get("uuid")
                    if not isinstance(key, str) or not key:
                        fallback += 1
                        key = f"line-{fallback}"

                    prev = per_req.get(key, 0)
                    if tokens > prev:
                        per_req[key] = tokens
        except OSError:
            return 0

        return sum(per_req.values())

    # MARK: - Antigravity SQLite + Protobuf

    def _scan_antigravity_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        home = Path.home()
        roots = [
            home / ".gemini" / "antigravity" / "conversations",
            home / ".gemini" / "antigravity-cli" / "conversations",
            home / ".gemini" / "antigravity-ide" / "conversations",
        ]
        today_epoch = start_of_today.timestamp()
        total = 0

        for root in roots:
            if not root.is_dir():
                continue
            try:
                entries = list(os.scandir(_win_long_path(root)))
            except OSError:
                continue

            for entry in entries:
                if not entry.is_file() or not entry.name.endswith(".db"):
                    continue
                fpath = _win_long_path(entry.path)
                try:
                    st = os.stat(fpath)
                except OSError:
                    continue

                wal_path = _win_long_path(fpath + "-wal")
                try:
                    wst = os.stat(wal_path)
                    wal_mtime, wal_size = wst.st_mtime, wst.st_size
                except OSError:
                    wal_mtime, wal_size = 0.0, 0

                if max(st.st_mtime, wal_mtime) < today_epoch:
                    continue

                cached = self._cache.get(fpath)
                if (
                    cached
                    and cached.mtime == st.st_mtime
                    and cached.size == st.st_size
                    and cached.wal_mtime == wal_mtime
                    and cached.wal_size == wal_size
                    and cached.day_key == day_key
                ):
                    total += cached.today_tokens
                    continue

                tokens = self._read_antigravity_db(fpath)
                self._cache[fpath] = _FileCache(
                    mtime=st.st_mtime,
                    size=st.st_size,
                    wal_mtime=wal_mtime,
                    wal_size=wal_size,
                    today_tokens=tokens,
                    day_key=day_key,
                )
                total += tokens

        return total

    @classmethod
    def _read_antigravity_db(cls, fpath: str) -> int:
        # SQLite URI expects normal path without \\?\ prefix on standard paths
        clean = fpath[4:] if fpath.startswith("\\\\?\\") and not fpath.startswith("\\\\?\\UNC\\") else fpath
        uri_path = urllib.parse.quote(clean.replace("\\", "/"), safe="/:")
        if not uri_path.startswith("/"):
            uri_path = "/" + uri_path

        for suffix in ("mode=ro", "mode=ro&immutable=1"):
            con = None
            try:
                con = sqlite3.connect(f"file:{uri_path}?{suffix}", uri=True, timeout=0.5)
                cur = con.execute("SELECT data FROM gen_metadata")
                total = 0
                for (blob,) in cur:
                    if blob:
                        total += cls._parse_gen_metadata_usage(blob)
                return total
            except sqlite3.Error:
                continue
            finally:
                if con is not None:
                    try:
                        con.close()
                    except Exception:
                        pass
        return 0

    @classmethod
    def _parse_gen_metadata_usage(cls, blob: bytes) -> int:
        total = 0
        for f1, w1, v1 in _iter_protobuf(blob):
            if f1 == 1 and w1 == 2 and isinstance(v1, (bytes, memoryview)):
                for f2, w2, v2 in _iter_protobuf(v1):
                    if f2 == 4 and w2 == 2 and isinstance(v2, (bytes, memoryview)):
                        for f3, w3, v3 in _iter_protobuf(v2):
                            if w3 == 0 and f3 in (2, 3, 5) and isinstance(v3, int):
                                total += v3
        return total


def _iter_protobuf(buf: bytes | memoryview) -> Iterator[Tuple[int, int, int | memoryview]]:
    mv = memoryview(buf)
    i = 0
    n = len(mv)
    while i < n:
        tag = 0
        shift = 0
        while i < n:
            b = mv[i]
            i += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
            if shift >= 64:
                return
        field_num = tag >> 3
        wire = tag & 7
        if wire == 0:
            val = 0
            shift = 0
            while i < n:
                b = mv[i]
                i += 1
                val |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
                if shift >= 64:
                    return
            yield field_num, wire, val
        elif wire == 1:
            i += 8
        elif wire == 2:
            length = 0
            shift = 0
            while i < n:
                b = mv[i]
                i += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
                if shift >= 64:
                    return
            if i + length > n:
                return
            yield field_num, wire, mv[i : i + length]
            i += length
        elif wire == 5:
            i += 4
        else:
            return


def _parse_iso8601(ts: str) -> Optional[datetime.datetime]:
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception:
        return None
