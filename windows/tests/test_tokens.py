"""Only what was used today counts, and only once."""
import datetime
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from pokeroam.game_state import GameStore
from pokeroam.token_tracker import TokenTracker


def varint(value):
    return bytes([value]) if value < 128 else bytes([value & 127 | 128]) + varint(value >> 7)


def number(field, value):
    return varint(field << 3) + varint(value)


def message(field, body):
    return varint(field << 3 | 2) + varint(len(body)) + body


class TokenTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        home = patch.object(Path, "home", lambda: self.home)
        home.start()
        self.addCleanup(home.stop)
        self.today = int(datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())

    def write(self, name, *answers):
        folder = self.home / ".claude" / "projects" / "demo"
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / name, "w", encoding="utf-8") as f:
            for request, tokens, after in answers:
                stamp = datetime.datetime.fromtimestamp(self.today + after, datetime.timezone.utc).isoformat()
                f.write(json.dumps({"timestamp": stamp, "requestId": request,
                                    "message": {"usage": {"input_tokens": tokens}}}) + "\n")

    def conversation(self, name, steps, answers):
        folder = self.home / ".gemini" / "antigravity" / "conversations"
        folder.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(folder / name)) as con, con:
            con.execute("CREATE TABLE steps(idx integer primary key, metadata blob)")
            con.execute("CREATE TABLE gen_metadata(idx integer primary key, data blob)")
            con.executemany("INSERT INTO steps VALUES(?, ?)", [
                (i, message(1, number(1, self.today + after) + number(2, 5))) for i, after in enumerate(steps)])
            con.executemany("INSERT INTO gen_metadata VALUES(?, ?)", [
                (i, message(1, message(4, number(2, tokens) + number(3, 10) + number(5, 1000)))
                 + (message(2, b"".join(map(varint, wrote))) if wrote else b""))
                for i, (wrote, tokens) in enumerate(answers)])

    def test_resumed_claude_session(self):
        first, second = ("a", 100, 60), ("b", 20, 120)
        self.write("one.jsonl", ("old", 9000, -60), first, ("a", 150, 61), second)
        self.write("resumed.jsonl", first, second, ("c", 3, 180))
        tracker = TokenTracker()
        self.assertEqual(tracker.scan_today().claude_today, 173)
        self.write("resumed.jsonl", first, second, ("c", 3, 180), ("d", 1000, 200))
        self.assertEqual(tracker.scan_today().claude_today, 1173)

    def test_long_antigravity_conversation(self):
        old = [-86400] * 200
        self.conversation("long.db", old + [-1, 0, 50, 90], [
            ([1, 2], 50_000_000), ([198, 199], 70_000_000), ([200], 400), ([201, 202], 500), ([203], 600)])
        self.conversation("untouched.db", old, [([5], 30_000_000)])
        self.assertEqual(TokenTracker().scan_today().antigravity_today, 500 + 600 + 2 * 1010)

    def test_corrected_count_takes_nothing_away(self):
        store = GameStore(self.home / "state.json")
        count = lambda agy: store.apply_token_snapshot("day", 0, agy)
        count(0)
        count(100_000_000)
        egg, total = store.egg.current_ep, store.total_tokens_tracked
        count(10_000_000)
        self.assertEqual((store.egg.current_ep, store.total_tokens_tracked), (egg, total))
        count(12_000_000)
        self.assertAlmostEqual(store.egg.current_ep, egg + 900)
