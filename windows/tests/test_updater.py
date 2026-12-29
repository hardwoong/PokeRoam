"""The update button on throwaway files, with a server on this computer. tests/update_exe.py does it with the real exe."""
import functools
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from pokeroam import updater


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.web, home = Path(tmp.name)/"web", Path(tmp.name)/"내 게임"
        (self.web/"tags").mkdir(parents=True)
        home.mkdir()
        self.exe = home/"PokeRoam-v2.0.2-Windows-x64.exe"
        self.exe.write_bytes(b"old")
        self.new = os.urandom(700_000)
        (self.web/"new.exe").write_bytes(self.new)
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(self.web)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.release()

    def release(self, **changes):
        asset = {"name": "PokeRoam-v9.9.9-Windows-x64.exe", "size": len(self.new),
                 "digest": "sha256:"+hashlib.sha256(self.new).hexdigest(), "browser_download_url": self.url+"/new.exe"}
        (self.web/"tags"/"v9.9.9").write_text(json.dumps({"assets": [{**asset, **changes}]}))

    def install(self, version="9.9.9", progress=lambda percent: None):
        return updater.install(version, progress, self.url+"/tags", self.exe)

    def files(self):
        return {p.suffix: p.read_bytes() for p in self.exe.parent.iterdir()}

    def test_new_file_takes_the_place(self):
        shown = []
        self.assertEqual(self.install(progress=shown.append), self.exe)
        self.assertEqual(self.files(), {".exe": self.new, ".old": b"old"})
        self.assertEqual((shown, shown[-1]), (sorted(set(shown)), 99))
        # A leftover of an earlier update is no obstacle
        self.install()
        self.assertEqual(self.files(), {".exe": self.new, ".old": self.new})

    def test_download_waits_next_to_the_app(self):
        updater.download("9.9.9", api=self.url+"/tags", exe=self.exe)
        self.assertEqual(self.files(), {".exe": b"old", ".new": self.new})
        updater.discard(self.exe)
        updater.discard(self.exe)
        self.assertEqual(self.files(), {".exe": b"old"})
        self.assertRaises(OSError, updater.swap, self.exe)  # Nothing there to swap in
        self.assertEqual(self.files(), {".exe": b"old"})
        updater.download("9.9.9", api=self.url+"/tags", exe=self.exe)
        self.assertEqual(updater.swap(self.exe), self.exe)
        self.assertEqual(self.files(), {".exe": self.new, ".old": b"old"})

    def test_bad_releases_change_nothing(self):
        for changes in ({"digest": "sha256:"+"0"*64}, {"digest": None}, {"name": "PokeRoam-v9.9.9-macOS-arm64.zip"},
                        {"browser_download_url": self.url.replace("127.0.0.1", "localhost")+"/new.exe"},
                        {"browser_download_url": self.url+"/missing.exe"}):
            self.release(**changes)
            with self.subTest(changes), self.assertRaises(Exception):
                self.install()
            self.assertEqual(self.files(), {".exe": b"old"})
        with self.assertRaises(Exception):
            self.install("9.9.8")
        self.assertEqual(self.files(), {".exe": b"old"})

    def test_github_files_only(self):
        answer = {"assets": [{"name": "a-Windows-x64.exe", "size": 1, "digest": "sha256:0", "browser_download_url": ""}]}
        for url, fine in (("https://github.com/x.exe", True), ("http://github.com/x.exe", False),
                          ("https://github.com.example.com/x.exe", False), ("https://example.com/github.com", False)):
            answer["assets"][0]["browser_download_url"] = url
            (self.web/"asked").write_text(json.dumps(answer))
            with patch.object(updater, "_open", lambda *a: open(self.web/"asked", "rb")):
                if fine:
                    self.assertEqual(updater._asset("1", updater.API)["browser_download_url"], url)
                else:
                    self.assertRaises(updater.UpdateError, updater._asset, "1", updater.API)

    def test_failed_swap_and_failed_start_bring_the_old_app_back(self):
        rename = os.rename

        def locked(a, b):
            if Path(a).suffix == ".new":
                raise PermissionError("in use")
            rename(a, b)

        with patch("os.rename", locked), self.assertRaises(PermissionError):
            self.install()
        self.assertEqual(self.files(), {".exe": b"old"})
        self.install()
        with patch("subprocess.Popen", side_effect=OSError), self.assertRaises(OSError):
            updater.restart(self.exe)
        self.assertEqual(self.files(), {".exe": b"old"})

    def test_new_app_starts_clean_and_waits_for_the_old_one(self):
        started = []
        with patch.dict(os.environ, {"_MEIPASS2": "x", "_PYI_ARCHIVE_FILE": "x"}), \
                patch("subprocess.Popen", lambda command, **more: started.append((command, more))):
            updater.restart(self.exe)
        command, more = started[0]
        self.assertEqual(command, [str(self.exe), updater.AFTER_UPDATE, str(os.getpid())])
        self.assertFalse([k for k in more["env"] if k.startswith(("_MEI", "_PYI"))])
        self.assertEqual(more["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

        old = self.exe.with_suffix(".old")
        old.write_bytes(b"old")
        updater.finish(["app"], self.exe)
        self.assertTrue(old.exists())
        ending = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.6)"])
        waiting = threading.Thread(target=updater.finish, args=(["app", updater.AFTER_UPDATE, str(ending.pid)], self.exe))
        waiting.start()
        self.assertTrue(old.exists())
        ending.wait()
        waiting.join(10)
        self.assertFalse(old.exists())


if __name__ == "__main__":
    unittest.main()
