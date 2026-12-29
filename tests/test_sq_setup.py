import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack

source = Path(__file__).resolve().parents[1]/"offline/setup.py"
spec = importlib.util.spec_from_file_location("setup", source)
setup = importlib.util.module_from_spec(spec)
if os.name == "posix":
    spec.loader.exec_module(setup)


@unittest.skipUnless(os.name == "posix", "Debian installer requires POSIX permissions and flock")
class Setup(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.stage = self.root/"stage"
        self.stage.mkdir()
        stack.enter_context(patch.object(setup.os,"chown"))
        stack.enter_context(patch.dict(os.environ, {"TURN_PUBLIC_IP":"10.0.2.15","TURN_RELAY_IP":"10.0.2.15"}))
        stack.enter_context(patch.object(setup.sys.stdin,"isatty",return_value=True))
        stack.enter_context(patch("builtins.input",side_effect=["sq.example","12345","queryuser"]))
        stack.enter_context(patch.object(setup.getpass,"getpass",return_value="test | / $ # "))
        self.calls = []
        def fake(*args,**kwargs):
            self.calls.append(args)
            if args[-1]=="check":
                return "SQ_OK 3"
            if args[0]=="exec":
                return "1"
            return ""
        stack.enter_context(patch.object(setup,"docker",side_effect=fake))

    def test_first_install(self):
        setup.deploy(self.root,self.stage)
        folder=self.root/"sq-current"
        cfg=json.loads((folder/"issuer/query.json").read_text())
        self.assertEqual(cfg,dict(sid=3,user="queryuser",password="test | / $ # ",host="sq.example",port=12345))
        self.assertNotIn(cfg['password'],repr(self.calls))
        self.assertEqual((folder/"issuer/query.json").stat().st_mode & 0o777,0o400)
        self.assertNotIn("queryuser",(folder/"relay.env").read_text())
        self.assertEqual(len((folder/"turn-password").read_text()),64)

    def test_upgrade(self):
        (self.root/".env").write_text("TURN_USERNAME=legacy\nTURN_REALM=old.example\nTURN_PASSWORD_FILE=/run/secrets/existing\n")
        (self.root/"secrets").mkdir()
        (self.root/"secrets/existing").write_text("legacy-fixture")
        (self.root/"enrollment-secrets").mkdir()
        (self.root/"enrollment-secrets/master").write_text("a"*64)
        setup.deploy(self.root,self.stage)
        folder=self.root/"sq-current"
        self.assertIn("TURN_USERNAME=legacy",(folder/"relay.env").read_text())
        self.assertEqual((folder/"turn-password").read_text(),"legacy-fixture")
        self.assertEqual((folder/"issuer/master").read_text(),"a"*64)

    def test_missing_legacy_secret(self):
        (self.root/".env").write_text("TURN_USERNAME=legacy\n")
        with self.assertRaises(ValueError):
            setup.deploy(self.root,self.stage)
        self.assertFalse(self.calls)

    def test_wrong_sq_stops_before_replacing(self):
        with patch.object(setup,"docker",return_value="") as docker:
            with self.assertRaises(ValueError):
                setup.deploy(self.root,self.stage)
        self.assertNotIn("stop",[c.args[0] for c in docker.call_args_list])
        self.assertFalse((self.root/"sq-current").exists())
