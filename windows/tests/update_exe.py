"""Lets a built exe update itself from a server on this computer. usage: python tests/update_exe.py dist/PokeRoam.exe"""
import functools
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main(built: Path) -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        web, home = Path(tmp)/"web", Path(tmp)/"내 게임 폴더"
        (web/"tags").mkdir(parents=True)
        home.mkdir()
        exe = home/"PokeRoam-v2.0.2-Windows-x64.exe"
        shutil.copy(built, exe)
        # The same app with a few more bytes at the end: it runs, and it can be told apart from the old one
        data = built.read_bytes()+b"\0"*64
        (web/"new.exe").write_bytes(data)
        checksum = hashlib.sha256(data).hexdigest()
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(web)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        (web/"tags"/"v9.9.9").write_text(json.dumps({"assets": [{
            "name": "PokeRoam-v9.9.9-Windows-x64.exe", "size": len(data),
            "digest": "sha256:"+checksum, "browser_download_url": url+"/new.exe"}]}))
        code = subprocess.run([str(exe), "--update-test", url+"/tags"], timeout=120).returncode
        old = exe.with_suffix(".old")
        started = time.monotonic()
        while old.exists() and time.monotonic()-started < 60:  # The new app removes it once the old one has ended
            time.sleep(.25)
        replaced = hashlib.sha256(exe.read_bytes()).hexdigest() == checksum
        left = sorted(p.name for p in home.iterdir())
        print(f"exit code {code}, replaced {replaced}, files {left}, new app started after {time.monotonic()-started:.1f}s")
        time.sleep(3)  # Lets the new app finish its own check before the folder goes
        server.shutdown()
        return 0 if code == 0 and replaced and left == [exe.name] else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]).resolve()))
