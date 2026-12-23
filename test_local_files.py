"""Exercise the Mac file backend with disposable, synthetic keys and no network."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

import accounts
from appkit import Problem
from desktop import engine, store
from models import writer
import secrets_local
from storage import db


@unittest.skipIf(sys.platform == "win32", "Windows uses Credential Manager")
class LocalFilesTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts,"ROOT",self.root))
        self.enterContext(patch.object(db,"DATA",self.root))
        self.enterContext(patch.object(secrets_local,"SERVICE",accounts.SERVICE))
        self.enterContext(patch("socket.socket.connect",side_effect=AssertionError("network")))
        engine.dispatch("boot",{})
        self.folder = self.root/"credentials"
        self.args = dict(provider="deepseek",model="mock",monidKey="TEST_search",modelKey="TEST_model",auto=True)

    def test_upgrade_is_offline_until_both_configured(self):
        accounts.set_mode("default","api","monid")
        with db.db() as c:
            store.put(c,"discovery",dict(model=writer.model_settings(),auto=True))
        with patch.object(secrets_local.LocalFiles,"get_password",side_effect=AssertionError("unexpected read")):
            info=engine.dispatch("boot",{})["profile"]
            self.assertTrue(info["needsKeys"])
            self.assertFalse(info["enabled"])
            self.assertFalse(self.folder.exists())
            with self.assertRaises(Problem):
                engine.dispatch("discovery_start",dict(auto=True))
            self.assertTrue(engine.dispatch("setup_services",self.args)["enabled"])
            self.assertTrue(engine.dispatch("tick",{})["enabled"])
            self.assertTrue(engine.dispatch("boot",{})["profile"]["enabled"])
        self.assertEqual(secrets_local.key("monid"),"TEST_search")
        self.assertEqual(secrets_local.key("model"),"TEST_model")
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode),0o700)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),["model.key","monid.key"])
        for p in self.folder.iterdir():
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)
        for p in self.root.rglob("*"):
            if p.is_file() and p.parent != self.folder:
                self.assertNotIn(b"TEST_",p.read_bytes())
        for obj in (db.backup(), engine.dispatch("settings",{}),engine.dispatch("boot",{})):
            self.assertNotIn("TEST_",json.dumps(obj))

    def test_accounts_rotation_and_forget(self):
        engine.dispatch("setup_services",self.args)
        accounts.add("other","deepseek","mock")
        self.assertEqual(secrets_local.key("model"),"")
        secrets_local.save("model","TEST_other")
        accounts.activate("default",remember=True)
        self.assertEqual(secrets_local.key("model"),"TEST_model")
        engine.dispatch("setup_services",dict(self.args,modelKey="TEST_rotated",monidKey=""))
        self.assertEqual(secrets_local.key("model"),"TEST_rotated")
        self.assertEqual(secrets_local.key("monid"),"TEST_search")
        secrets_local.forget("model")
        self.assertFalse(engine.dispatch("tick",{})["enabled"])
        self.assertFalse((self.folder/"model.key").exists())
        self.assertEqual(secrets_local.key("monid"),"TEST_search")
        accounts.activate("other")
        self.assertEqual(secrets_local.key("model"),"TEST_other")

    def test_file_permissions_links_and_interrupted_write(self):
        secrets_local.save("model","TEST_old")
        p=self.folder/"model.key"
        with patch.object(os,"replace",side_effect=OSError("interrupted")):
            with self.assertRaises(Problem):
                secrets_local.save("model","TEST_new")
        self.assertEqual(list(self.folder.iterdir()),[p])
        self.assertEqual(secrets_local.key("model"),"TEST_old")
        p.chmod(0o644)
        self.assertFalse(secrets_local.local_status()["model"])
        with self.assertRaises(Problem):
            secrets_local.key("model")
        secrets_local.save("model","TEST_new")
        other=self.root/"other"
        p.rename(other)
        p.symlink_to(other)
        with self.assertRaises(Problem):
            secrets_local.key("model")
        secrets_local.save("model","TEST_replaced")
        self.assertEqual(other.read_text(),"TEST_new")
        self.assertEqual(secrets_local.key("model"),"TEST_replaced")
        with self.assertRaises(Problem):
            secrets_local.key("../other")

    def test_directory_symlink_rejected(self):
        outside=self.root/"other"
        outside.mkdir(mode=0o700)
        self.folder.symlink_to(outside)
        with self.assertRaises(Problem):
            secrets_local.save("model","TEST_blocked")
        self.assertEqual(list(outside.iterdir()),[])
