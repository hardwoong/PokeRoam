"""Starting with Windows. On Windows it uses the real registry under a name of its own, elsewhere a stand-in."""
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pokeroam import autostart, updater


def fake_registry():
    values = {}

    def query(key, name):
        if (key, name) not in values:
            raise FileNotFoundError
        return values[key, name], 1

    def delete(key, name):
        query(key, name)
        del values[key, name]

    return SimpleNamespace(
        HKEY_CURRENT_USER=0, KEY_SET_VALUE=2, REG_SZ=1, REG_BINARY=3,
        OpenKey=lambda root, path, *_: nullcontext(path), CreateKeyEx=lambda root, path, *_: nullcontext(path),
        QueryValueEx=query, DeleteValue=delete,
        SetValueEx=lambda key, name, _, kind, value: values.update({(key, name): value}),
    )


class AutostartTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name) / "My Apps" / "PokeRoam.exe"
        self.app.parent.mkdir()
        self.app.touch()
        for change in (patch.object(autostart, "NAME", "PokeRoam test"),
                       patch.object(autostart, "winreg", autostart.winreg or fake_registry()),
                       patch.object(updater, "is_exe", lambda: True),
                       patch.object(sys, "executable", str(self.app))):
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(autostart._delete, autostart.APPROVED)
        self.addCleanup(autostart._delete, autostart.RUN)

    def note(self, first_byte):
        """What the Task Manager writes when the user switches an app off or on."""
        reg = autostart.winreg
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, autostart.APPROVED, 0, reg.KEY_SET_VALUE) as key:
            reg.SetValueEx(key, autostart.NAME, 0, reg.REG_BINARY, bytes([first_byte] + [0] * 11))

    def test_on_and_off(self):
        self.assertFalse(autostart.is_on())
        autostart.set_on(False)  # nothing to take off
        autostart.set_on(True)
        self.assertTrue(autostart.is_on())
        self.assertEqual(autostart._read(autostart.RUN), f'"{self.app}"')
        autostart.set_on(False)
        self.assertFalse(autostart.is_on())

    def test_task_manager(self):
        autostart.set_on(True)
        self.note(3)
        self.assertFalse(autostart.is_on())
        autostart.follow_app()
        self.assertFalse(autostart.is_on())  # the user's choice stays
        autostart.set_on(True)
        self.assertTrue(autostart.is_on())
        self.note(2)
        self.assertTrue(autostart.is_on())

    def test_moved_app(self):
        autostart.follow_app()
        self.assertFalse(autostart.is_on())  # never switches itself on
        autostart.set_on(True)
        new = self.app.with_name("PokeRoam-2.5.0-Windows-x64.exe")
        new.touch()
        with patch.object(sys, "executable", str(new)):
            autostart.follow_app()
            self.assertEqual(autostart._read(autostart.RUN), f'"{self.app}"')  # both are there, so the chosen one stays
            self.app.unlink()
            autostart.follow_app()
            self.assertEqual(autostart._read(autostart.RUN), f'"{new}"')

    def test_source_folder(self):
        with patch.object(updater, "is_exe", lambda: False):
            autostart.set_on(True)
        python, script = autostart._read(autostart.RUN).split('"')[1::2]
        self.assertEqual(Path(python), self.app.with_name("pythonw.exe"))
        self.assertEqual(Path(script), ROOT / "main.py")
        self.assertTrue(Path(script).is_file())

    def test_other_systems(self):
        with patch.object(autostart, "winreg", None):
            self.assertFalse(autostart.is_available())
            self.assertFalse(autostart.is_on())
            autostart.follow_app()


if __name__ == "__main__":
    unittest.main()
