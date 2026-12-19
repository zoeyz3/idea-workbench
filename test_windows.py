"""Portable checks for Windows path selection, command handoff and desktop resources."""
import base64
import hashlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import accounts
from appkit import Problem
from desktop import agent, render
from desktop.windows.build import ENGINE
from storage import db


class WindowsPackaging(unittest.TestCase):
    def test_windows_data_and_accounts(self):
        with TemporaryDirectory() as tmp, patch.object(sys, "platform", "win32"), \
                patch.dict(os.environ, LOCALAPPDATA=tmp):
            root = db.user_root()
            self.assertEqual(root, Path(tmp) / "IdeaWorkbench")
            with patch.object(accounts, "ROOT", root):
                accounts.set_mode("default", "api")
                accounts.set_mode("default", "agent")
                self.assertEqual(accounts.mode("default"), "agent")
                self.assertEqual(accounts.folder("office"), root / "accounts" / "office")
                for value in ("nul", "lpt2", "aux", "con", "com1"):
                    with self.assertRaises(Problem):
                        accounts.validate(value)
                self.assertEqual(accounts.validate("console"), "console")

    def test_powershell_escaping_and_import(self):
        with TemporaryDirectory(prefix="Zoya's 工作台 ") as tmp:
            exe = Path(tmp).resolve() / "idea.exe"
            exe.touch()
            with patch.object(sys, "platform", "win32"), \
                    patch.object(agent, "__file__", str(exe.parent / "app/desktop/agent.py")):
                info = agent.guide("default")
                self.assertTrue(info["check"].startswith("& '"))
                self.assertIn("Zoya''s 工作台", info["check"])
                self.assertIn("idea.exe' --account default --json", info["check"])
                self.assertIn("Get-Content -Raw -Encoding UTF8", info["offline"][3])
                self.assertNotIn("< cards.json", info["offline"][3])

    def test_desktop_scripts_and_shortcuts(self):
        for platform in ("windows", "mac"):
            page = render.render(platform)
            script = page.split("<script>")[1].split("</script>")[0]
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn("script-src 'sha256-" + digest + "'", page)
            self.assertEqual("function windowsPipe()" in page, platform == "windows")
            self.assertIn("Ctrl K" if platform == "windows" else "⌘ K", page)
            self.assertIn("default-src 'none'", page)

    def test_engine_allowlist(self):
        self.assertIn("providers/collector.py", ENGINE)
        self.assertIn("samples/findings.json", ENGINE)
        self.assertIn("samples/batch.json", ENGINE)
        for path in ENGINE:
            self.assertTrue((render.root / path).is_file(), path)
            self.assertNotIn("accounts/", path)
            self.assertNotIn("sqlite", path)
