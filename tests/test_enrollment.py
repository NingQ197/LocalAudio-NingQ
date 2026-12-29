import base64
import json
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes
import hashlib
import importlib.util
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing


class Enrollment(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'master').write_text(secrets.token_hex(32))
        spec = importlib.util.spec_from_file_location("issuer", Path(__file__).resolve().parents[1]/"issuer/issuer.py")
        self.service = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, ISSUER_DIR=str(root), RELAY_DB=str(root/'accounts'), TURN_REALM="relay.example"):
            spec.loader.exec_module(self.service)
        self.service.initialize()

    def request(self, uid="member"):
        private = rsa.generate_private_key(65537, 2048)
        modulus = private.public_key().public_numbers().n.to_bytes(256,"big")
        pub = base64.b64encode(modulus).decode()
        tag = hashlib.sha256(f"server:{uid}:1:{pub}".encode()).hexdigest()[:32]
        meta = "other-plugin LAK2:"+tag+":"+pub
        return private, meta

    def account(self, uid="member"):
        private, meta = self.request(uid)
        msg = self.service.enroll("server",uid,1,meta)
        self.assertTrue(msg.startswith("LAR2:"))
        ciphertext = base64.b64decode(msg.split(":")[2])
        account = json.loads(private.decrypt(ciphertext,padding.OAEP(
            mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None)))
        self.assertNotIn(account["password"], msg)
        self.assertNotIn(account["username"], msg)
        return account

    def test_replay_or_wrong_identity(self):
        _, meta = self.request()
        for args in [("server","member",2,meta),("server","other",1,meta),
                     ("another","member",1,meta),("server","member",1,"")]:
            with self.assertRaises(PermissionError):
                self.service.enroll(*args)
        self.service.enroll("server","member",1,meta)
        with self.assertRaises(PermissionError):
            self.service.enroll("server","member",1,meta)

    def test_stable_recovery_and_individual_revocation(self):
        first = self.account()
        self.service.initialize()
        self.assertEqual(first,self.account())
        second = self.account("other")
        self.assertNotEqual(first,second)
        self.service.revoke(first["username"])
        with self.assertRaises(PermissionError):
            self.account()
        with closing(sqlite3.connect(self.service.DB)) as db:
            self.assertEqual(db.execute("SELECT name FROM turnusers_lt").fetchall(),[(second["username"],)])
