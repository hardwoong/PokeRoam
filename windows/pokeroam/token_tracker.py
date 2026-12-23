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
    codex_today: int = 0
    gemini_cli_today: int = 0
    opencode_today: int = 0
    cursor_today: int = 0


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
        self._claude_files: Dict[str, Tuple[float, int, str, Dict[str, int]]] = {}  # mtime, size, day, requests

    def scan_today(self) -> TokenScanResult:
        now = datetime.datetime.now().astimezone()
        start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        day_key = now.strftime("%Y-%m-%d")

        claude = self._scan_claude_today(start_of_today, day_key)
        agy = self._scan_antigravity_today(start_of_today, day_key)
        codex = self._scan_codex_today(start_of_today, day_key)
        gemini_cli = self._scan_gemini_cli_today(start_of_today, day_key)
        opencode = self._scan_opencode_today(start_of_today, day_key)
        cursor = self._scan_cursor_today(start_of_today, day_key)
        return TokenScanResult(
            day_key=day_key,
            claude_today=claude,
            antigravity_today=agy,
            codex_today=codex,
            gemini_cli_today=gemini_cli,
            opencode_today=opencode,
            cursor_today=cursor,
        )

    # MARK: - Claude Code JSONL

    def _scan_claude_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        root = Path.home() / ".claude" / "projects"
        if not root.is_dir():
            return 0

        today_epoch = start_of_today.timestamp()
        self._claude_files = {p: f for p, f in self._claude_files.items() if f[2] == day_key}
        # A resumed session copies its earlier answers into a new file, so each request counts once over all files
        requests: Dict[str, int] = {}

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

                cached = self._claude_files.get(fpath)
                if not cached or cached[:2] != (st.st_mtime, st.st_size):
                    cached = (st.st_mtime, st.st_size, day_key, self._parse_claude_jsonl_today(fpath, start_of_today))
                    self._claude_files[fpath] = cached
                for key, tokens in cached[3].items():
                    requests[key] = max(tokens, requests.get(key, 0))

        return sum(requests.values())

    @staticmethod
    def _parse_claude_jsonl_today(fpath: str, start_of_today: datetime.datetime) -> Dict[str, int]:
        """Today's tokens by request."""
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
                        key = f"{fpath}-{fallback}"

                    prev = per_req.get(key, 0)
                    if tokens > prev:
                        per_req[key] = tokens
        except OSError:
            return {}

        return per_req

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

                tokens = self._read_antigravity_db(fpath, today_epoch)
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
    def _read_antigravity_db(cls, fpath: str, since: float) -> int:
        """One database holds a whole conversation, which may go on for weeks. An answer has no time of its own,
        but it names the steps it wrote, and those have one."""
        # SQLite URI expects normal path without \\?\ prefix on standard paths
        clean = fpath[4:] if fpath.startswith("\\\\?\\") and not fpath.startswith("\\\\?\\UNC\\") else fpath
        uri_path = urllib.parse.quote(clean.replace("\\", "/"), safe="/:")
        if not uri_path.startswith("/"):
            uri_path = "/" + uri_path

        for suffix in ("mode=ro", "mode=ro&immutable=1"):
            con = None
            try:
                con = sqlite3.connect(f"file:{uri_path}?{suffix}", uri=True, timeout=0.5)
                first_today = None
                for index, metadata in con.execute("SELECT idx, metadata FROM steps ORDER BY idx DESC"):
                    created = _submessage(metadata, 1)
                    seconds = _first_varint(created, 1) if created else None
                    if seconds is None:
                        continue
                    if seconds < since:
                        break
                    first_today = index
                if first_today is None:
                    return 0
                total = 0
                for (blob,) in con.execute("SELECT data FROM gen_metadata ORDER BY idx DESC"):
                    step = _first_varint(blob, 2) if blob else None  # The packed list of the steps
                    if step is None:
                        continue
                    if step < first_today:
                        break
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

    # MARK: - OpenAI Codex CLI (~/.codex/sessions/**/*.jsonl)

    def _scan_codex_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        root = Path.home() / ".codex" / "sessions"
        if not root.is_dir():
            return 0
        today_epoch = start_of_today.timestamp()
        start_utc = start_of_today.astimezone(datetime.timezone.utc)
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
                if cached and cached.mtime == st.st_mtime and cached.size == st.st_size and cached.day_key == day_key:
                    total += cached.today_tokens
                    continue
                parsed = self._parse_codex_jsonl_today(fpath, start_utc)
                self._cache[fpath] = _FileCache(st.st_mtime, st.st_size, 0.0, 0, parsed, day_key)
                total += parsed
        return total

    @staticmethod
    def _extract_codex_tokens(d: object) -> int:
        if not isinstance(d, dict):
            return 0
        tot = int(d.get("total_tokens") or 0)
        if tot > 0:
            return tot
        return (
            int(d.get("input_tokens") or 0)
            + int(d.get("output_tokens") or 0)
            + int(d.get("cached_input_tokens") or 0)
        )

    @classmethod
    def _parse_codex_jsonl_today(cls, fpath: str, start_utc: datetime.datetime) -> int:
        total = 0
        prev_cum = -1
        try:
            with open(fpath, "rb") as f:
                for raw_line in f:
                    if b'"token_count"' not in raw_line:
                        continue
                    try:
                        obj = json.loads(raw_line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    payload = obj.get("payload")
                    if not isinstance(payload, dict) or payload.get("type") != "token_count":
                        continue
                    info = payload.get("info")
                    if not isinstance(info, dict):
                        continue
                    ts_str = obj.get("timestamp")
                    dt = _parse_iso8601(ts_str) if isinstance(ts_str, str) else None
                    ts_ok = (dt is None) or (dt >= start_utc)
                    cum = cls._extract_codex_tokens(info.get("total_token_usage"))
                    if ts_ok:
                        if cum > 0 and cum == prev_cum:
                            pass
                        elif isinstance(info.get("last_token_usage"), dict):
                            turn = cls._extract_codex_tokens(info.get("last_token_usage"))
                            if turn > 0:
                                total += turn
                        elif cum > 0:
                            total += max(0, cum - prev_cum) if prev_cum >= 0 else cum
                    if cum > 0:
                        prev_cum = cum
        except OSError:
            return 0
        return total

    # MARK: - Gemini CLI (~/.gemini/tmp/**/chats/session-*.json)

    def _scan_gemini_cli_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        root = Path.home() / ".gemini" / "tmp"
        if not root.is_dir():
            return 0
        today_epoch = start_of_today.timestamp()
        start_utc = start_of_today.astimezone(datetime.timezone.utc)
        total = 0

        for dirpath, _dirnames, filenames in os.walk(_win_long_path(root)):
            if os.path.basename(dirpath) != "chats":
                continue
            for fname in filenames:
                if not (fname.startswith("session-") and fname.endswith(".json")):
                    continue
                fpath = _win_long_path(os.path.join(dirpath, fname))
                try:
                    st = os.stat(fpath)
                except OSError:
                    continue
                if st.st_mtime < today_epoch:
                    continue
                cached = self._cache.get(fpath)
                if cached and cached.mtime == st.st_mtime and cached.size == st.st_size and cached.day_key == day_key:
                    total += cached.today_tokens
                    continue
                parsed = 0
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        obj = json.load(f)
                    for msg in (obj.get("messages") or []) if isinstance(obj, dict) else []:
                        if not isinstance(msg, dict):
                            continue
                        ts_str = msg.get("timestamp")
                        if isinstance(ts_str, str):
                            dt = _parse_iso8601(ts_str)
                            if dt is not None and dt < start_utc:
                                continue
                        tok = msg.get("tokens")
                        if isinstance(tok, dict):
                            t = int(tok.get("total") or 0)
                            if t > 0:
                                parsed += t
                            else:
                                parsed += (
                                    int(tok.get("input") or 0)
                                    + int(tok.get("output") or 0)
                                    + int(tok.get("cached") or 0)
                                    + int(tok.get("thoughts") or 0)
                                )
                except Exception:
                    parsed = 0
                self._cache[fpath] = _FileCache(st.st_mtime, st.st_size, 0.0, 0, parsed, day_key)
                total += parsed
        return total

    # MARK: - OpenCode (~/.local/share/opencode/storage/message/**/*.json)

    def _scan_opencode_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        root = Path.home() / ".local" / "share" / "opencode" / "storage" / "message"
        if not root.is_dir():
            return 0
        today_epoch = start_of_today.timestamp()
        total = 0

        for dirpath, _dirnames, filenames in os.walk(_win_long_path(root)):
            for fname in filenames:
                if not fname.endswith(".json"):
                    continue
                fpath = _win_long_path(os.path.join(dirpath, fname))
                try:
                    st = os.stat(fpath)
                except OSError:
                    continue
                if st.st_mtime < today_epoch:
                    continue
                cached = self._cache.get(fpath)
                if cached and cached.mtime == st.st_mtime and cached.size == st.st_size and cached.day_key == day_key:
                    total += cached.today_tokens
                    continue
                parsed = 0
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        obj = json.load(f)
                    if isinstance(obj, dict) and isinstance(obj.get("tokens"), dict):
                        ts_ok = True
                        t_obj = obj.get("time")
                        if isinstance(t_obj, dict) and t_obj.get("created") is not None:
                            sec = float(t_obj["created"])
                            if sec > 1_000_000_000_000:
                                sec /= 1000.0
                            ts_ok = sec >= today_epoch
                        if ts_ok:
                            tok = obj["tokens"]
                            c_obj = tok.get("cache") if isinstance(tok.get("cache"), dict) else {}
                            parsed = (
                                int(tok.get("input") or 0)
                                + int(tok.get("output") or 0)
                                + int(tok.get("reasoning") or 0)
                                + int(c_obj.get("read") or 0)
                                + int(c_obj.get("write") or 0)
                            )
                except Exception:
                    parsed = 0
                self._cache[fpath] = _FileCache(st.st_mtime, st.st_size, 0.0, 0, parsed, day_key)
                total += parsed
        return total

    # MARK: - Cursor (state.vscdb)

    def _scan_cursor_today(self, start_of_today: datetime.datetime, day_key: str) -> int:
        if sys.platform == "win32":
            base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
            db_path = Path(base) / "Cursor" / "User" / "globalStorage" / "state.vscdb"
        elif sys.platform == "darwin":
            db_path = Path.home() / "Library" / "Application Support" / "Cursor" / "User" / "globalStorage" / "state.vscdb"
        else:
            db_path = Path.home() / ".config" / "Cursor" / "User" / "globalStorage" / "state.vscdb"
        if not db_path.is_file():
            return 0
        fpath = str(db_path)
        try:
            st = os.stat(fpath)
        except OSError:
            return 0
        try:
            wst = os.stat(fpath + "-wal")
            wal_mtime, wal_size = wst.st_mtime, wst.st_size
        except OSError:
            wal_mtime, wal_size = 0.0, 0

        today_epoch = start_of_today.timestamp()
        if max(st.st_mtime, wal_mtime) < today_epoch:
            return 0

        cached = self._cache.get(fpath)
        if (
            cached
            and cached.mtime == st.st_mtime
            and cached.size == st.st_size
            and cached.wal_mtime == wal_mtime
            and cached.wal_size == wal_size
            and cached.day_key == day_key
        ):
            return cached.today_tokens

        start_utc = start_of_today.astimezone(datetime.timezone.utc)
        uri_path = urllib.parse.quote(fpath.replace("\\", "/"), safe="/:")
        if not uri_path.startswith("/"):
            uri_path = "/" + uri_path

        tokens = 0
        for suffix in ("mode=ro", "mode=ro&immutable=1"):
            con = None
            try:
                con = sqlite3.connect(f"file:{uri_path}?{suffix}", uri=True, timeout=0.4)
                cur = con.execute("SELECT value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'")
                for (val,) in cur:
                    if not val:
                        continue
                    if isinstance(val, (bytes, bytearray)) and len(val) > 2_000_000:
                        continue
                    if isinstance(val, str) and len(val) > 2_000_000:
                        continue
                    try:
                        obj = json.loads(val)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    is_today = False
                    created_str = obj.get("createdAt")
                    if isinstance(created_str, str):
                        dt = _parse_iso8601(created_str)
                        is_today = dt is not None and dt >= start_utc
                    elif isinstance(obj.get("timingInfo"), dict) and obj["timingInfo"].get("clientStartTime") is not None:
                        sec = float(obj["timingInfo"]["clientStartTime"])
                        if sec > 1_000_000_000_000:
                            sec /= 1000.0
                        is_today = sec >= today_epoch
                    if not is_today:
                        continue
                    tc = obj.get("tokenCount")
                    if isinstance(tc, dict):
                        s = int(tc.get("inputTokens") or 0) + int(tc.get("outputTokens") or 0)
                        if s > 0:
                            tokens += s
                            continue
                    txt = obj.get("text")
                    if isinstance(txt, str) and txt:
                        tokens += max(1, len(txt.encode("utf-8")) // 4)
                break
            except sqlite3.Error:
                continue
            finally:
                if con is not None:
                    try:
                        con.close()
                    except Exception:
                        pass

        self._cache[fpath] = _FileCache(st.st_mtime, st.st_size, wal_mtime, wal_size, tokens, day_key)
        return tokens


def _submessage(buf: Optional[bytes], field: int) -> Optional[memoryview]:
    return next((v for f, w, v in _iter_protobuf(buf or b"") if f == field and w == 2), None)


def _first_varint(buf: bytes | memoryview, field: int) -> Optional[int]:
    """The number in a field, or the first one if the field is a packed list."""
    for f, w, v in _iter_protobuf(buf):
        if f == field and w == 0:
            return v
        if f == field and w == 2 and len(v):
            number = 0
            for i, b in enumerate(v[:10]):
                number |= (b & 0x7F) << (7 * i)
                if not b & 0x80:
                    return number
    return None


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
