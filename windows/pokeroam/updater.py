"""Replaces PokeRoam.exe with a newer release from GitHub and starts it again.

Windows does not let a running exe be overwritten, but it can be renamed. So the new file is downloaded next to it and
checked against the checksum GitHub lists, then the two change names. The new app removes the old file when it starts.
Until that moment nothing is changed, so a failed update leaves the running app as it was.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional
from urllib.parse import urlsplit

API = "https://api.github.com/repos/hardwoong/PokeRoam/releases/tags"
RELEASE_PAGE = "https://github.com/hardwoong/PokeRoam/releases/latest"
AFTER_UPDATE = "--after-update"  # followed by the process id of the app that is about to end
TEST = "--update-test"  # followed by an address on this computer, used by tests/update_exe.py


class UpdateError(Exception):
    pass


def is_exe() -> bool:
    """False when it runs from the source folder, which is updated with git."""
    return bool(getattr(sys, "frozen", False))


def _open(url: str, timeout: int):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.0"}), timeout=timeout)


def _asset(version: str, api: str) -> dict:
    """The file for Windows. Only a link to GitHub with a checksum counts."""
    with _open(f"{api}/v{version}", 20) as answer:
        assets = json.load(answer)["assets"]
    asset = next((a for a in assets if a["name"].endswith("-Windows-x64.exe")), None)
    # Tests serve their own files on this computer
    home = "github.com" if api == API else "127.0.0.1"
    if (not asset or not str(asset.get("digest")).startswith("sha256:")
            or urlsplit(asset["browser_download_url"]).hostname != home
            or (home == "github.com" and not asset["browser_download_url"].startswith("https://"))):
        raise UpdateError("no matching file in the release")
    return asset


def install(version: str, progress: Callable[[int], None] = lambda percent: None, api: str = API,
            exe: Optional[Path] = None) -> Path:
    """Puts the release in the place of the exe and returns it. Call restart() next."""
    download(version, progress, api, exe)
    return swap(exe)


def download(version: str, progress: Callable[[int], None] = lambda percent: None, api: str = API,
             exe: Optional[Path] = None) -> None:
    """Puts the checked release next to the exe. Call swap() or discard() next."""
    new = Path(exe or sys.executable).with_suffix(".new")
    try:
        asset = _asset(version, api)
        checksum, done, shown = hashlib.sha256(), 0, -1
        with _open(asset["browser_download_url"], 30) as answer, open(new, "wb") as file:
            while block := answer.read(1 << 18):
                file.write(block)
                checksum.update(block)
                done += len(block)
                percent = min(99, done * 100 // max(1, asset["size"]))
                if percent != shown:
                    progress(percent)
                    shown = percent
        if "sha256:" + checksum.hexdigest() != asset["digest"].lower():
            raise UpdateError("the download is damaged")
    except Exception:
        discard(exe)
        raise


def swap(exe: Optional[Path] = None) -> Path:
    exe = Path(exe or sys.executable)
    new, old = exe.with_suffix(".new"), exe.with_suffix(".old")
    try:
        os.chmod(new, exe.stat().st_mode)
        old.unlink(missing_ok=True)
        os.rename(exe, old)
        try:
            os.rename(new, exe)
        except OSError:
            os.rename(old, exe)
            raise
        return exe
    except Exception:
        discard(exe)
        raise


def discard(exe: Optional[Path] = None) -> None:
    try:
        Path(exe or sys.executable).with_suffix(".new").unlink(missing_ok=True)
    except OSError:
        pass


def restart(exe: Path, args: List[str] = ()) -> None:
    """Starts the new app, which waits for this one to end. If it cannot start, the old one takes its place again."""
    # A PyInstaller app hands its unpacked files down to what it starts. The new one has to unpack its own.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen([str(exe), AFTER_UPDATE, str(os.getpid()), *args], env=env, cwd=str(exe.parent), close_fds=True)
    except OSError:
        os.replace(exe, exe.with_suffix(".new"))
        os.rename(exe.with_suffix(".old"), exe)
        exe.with_suffix(".new").unlink(missing_ok=True)
        raise


def finish(argv: List[str], exe: Optional[Path] = None) -> None:
    """At the start of the new app: lets the old one save and end, then removes its file."""
    if AFTER_UPDATE not in argv:
        return
    pid = argv[argv.index(AFTER_UPDATE) + 1:][:1]
    if pid and pid[0].isdigit():
        _wait_for_end(int(pid[0]))
    old = Path(exe or sys.executable).with_suffix(".old")
    for _ in range(20):  # The old exe stays locked for a moment while it cleans up
        try:
            old.unlink(missing_ok=True)
            return
        except OSError:
            time.sleep(0.25)


def run_test(argv: List[str]) -> int:
    api = argv[argv.index(TEST) + 1]
    if not api.startswith("http://127.0.0.1:"):
        return 2
    restart(install("9.9.9", api=api), ["--self-test"])
    return 0


def _wait_for_end(pid: int, seconds: int = 30) -> None:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            kernel.WaitForSingleObject(wintypes.HANDLE(handle), seconds * 1000)
            kernel.CloseHandle(wintypes.HANDLE(handle))
        return
    for _ in range(seconds * 10):
        try:
            os.kill(pid, 0)
        except OSError:
            return
        time.sleep(0.1)
