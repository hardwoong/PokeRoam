"""Starts PokeRoam when the user signs in, through the list of startup apps Windows keeps for each user.

The user can also change it in the Task Manager, so the checkbox shows what Windows says and not a saved value.
"""
from __future__ import annotations

import sys
from pathlib import Path

from . import updater

try:
    import winreg
except ImportError:  # not on Windows
    winreg = None

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Here the Task Manager notes what the user switched off: the first byte is odd then
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
NAME = "PokeRoam"


def is_available() -> bool:
    return winreg is not None


def is_on() -> bool:
    if not is_available() or not _read(RUN):
        return False
    noted = _read(APPROVED)
    return not (noted and noted[0] % 2)


def set_on(on: bool) -> None:
    """Raises OSError if Windows does not allow it."""
    if on:
        _write(_command())
        _delete(APPROVED)
    else:
        _delete(RUN)


def follow_app() -> None:
    """At launch. If the app on the list is gone, because it was moved or renamed, the one that runs now takes its place."""
    entry = is_available() and _read(RUN)
    if entry and not all(Path(part).is_file() for part in entry.split('"')[1::2]):
        try:
            _write(_command())
        except OSError:
            pass


def _command() -> str:
    if updater.is_exe():
        parts = [sys.executable]
    else:
        parts = [Path(sys.executable).with_name("pythonw.exe"), Path(__file__).resolve().parents[1] / "main.py"]
    return " ".join(f'"{part}"' for part in parts)


def _read(path: str):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except OSError:
        return None


def _write(value: str) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, value)


def _delete(path: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass
