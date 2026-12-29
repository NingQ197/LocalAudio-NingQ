"""One-time enrollment for online TeamSpeak clients. Run next to ServerQuery."""
import hashlib
import hmac
import json
import os
import re
import socket
import sqlite3
import base64
import sys

import time
from contextlib import closing
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes
from pathlib import Path

DB = os.getenv("RELAY_DB", "/data/turndb")
REALM = os.environ["TURN_REALM"]
SID = int(os.getenv("TS_SERVER_ID", "1"))
PORT = int(os.getenv("TS_QUERY_PORT", "10011"))
HOST = os.getenv("TS_QUERY_HOST","127.0.0.1")
SECRETS = Path(os.getenv("ISSUER_DIR", "/issuer"))
MASTER = bytes.fromhex((SECRETS / "master").read_text().strip())
if len(MASTER) != 32 or not re.fullmatch(r"[A-Za-z0-9.-]{1,127}", REALM):
    raise ValueError("Invalid enrollment configuration")


def scan(check=False):
    config = SECRETS / "query.json"
    if config.exists():
        opts = json.loads(config.read_bytes())
        host, port, username, password = (opts[k] for k in ("host","port","user","password"))
        sid = opts.get("sid")
    else:
        host, port, username, sid = HOST, PORT, os.environ["TS_QUERY_USER"], SID
        password = (SECRETS / "query-password").read_text().rstrip("\r\n")
    if any(not v or any(ord(ch)<32 for ch in v) for v in (host,username,password)):
        raise ValueError("Invalid SQ settings")
    with socket.create_connection((host,port), 8) as sock, sock.makefile("rb") as f:
        def command(line):
            sock.sendall((line + "\n").encode())
            result = []
            for _ in range(10):
                raw = f.readline(1048576)
                if not raw or len(raw) >= 1048576:
                    raise ValueError()
                data = raw.decode().strip()
                if data.startswith("error "):
                    if not data.startswith("error id=0 "):
                        raise PermissionError()
                    return result
                if "=" not in data:
                    continue
                for row in data.split("|"):
                    fields = {}
                    for item in row.split():
                        key, _, value = item.partition("=")
                        fields[key] = value.replace(r"\/", "/")
                    result.append(fields)
            raise ValueError()

        def escape(text):
            return text.replace("\\", "\\\\").replace(" ", r"\s").replace("|", r"\p").replace("/", r"\/")

        command("login " + escape(username) + " " + escape(password))
        if not sid:
            try:
                active = [int(v["virtualserver_id"]) for v in command("serverlist")
                          if v.get("virtualserver_status")=="online"]
            except PermissionError:
                active = []
            if len(active)>1:
                raise ValueError("Multiple TS instances, set TS_SERVER_ID")
            sid = active[0] if active else 1
        command(f"use {int(sid)}")
        server = command("serverinfo")[0]["virtualserver_unique_identifier"]
        if check:
            for row in command("clientlist -uid"):
                if row.get("client_type")=="0":
                    command("clientinfo clid="+str(int(row["clid"])))
                    break
            print(f"SQ_OK {sid}")
            return
        last = {}
        while True:
            online = command("clientlist -uid")
            if os.getenv("SQ_HEALTH"):
                Path(os.environ["SQ_HEALTH"]).touch()
            for row in online:
                if row.get("client_type") != "0":
                    continue
                clid = int(row["clid"])
                try:
                    client = command(f"clientinfo clid={clid}")[0]
                    if client["client_type"] != "0":
                        continue
                    uid = client["client_unique_identifier"]
                    meta = client.get("client_meta_data","")
                    if "LAK2:" not in meta or time.monotonic()-last.get(uid,-100)<15:
                        continue
                    message = enroll(server, uid, clid, meta)
                    last[uid] = time.monotonic()
                    command(f"sendtextmessage targetmode=1 target={clid} msg="+escape(message))
                except (ValueError, PermissionError, KeyError, IndexError):
                    continue
            time.sleep(1)
            last = {u:t for u,t in last.items() if time.monotonic()-t<15}


def initialize():
    with closing(sqlite3.connect(DB)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS turnusers_lt(
          realm TEXT,name TEXT,hmackey TEXT,PRIMARY KEY(realm,name));
        CREATE TABLE IF NOT EXISTS enrollment(
          name TEXT PRIMARY KEY, revoked INTEGER NOT NULL DEFAULT 0, proof TEXT);
        """)


def revoke(name):
    with closing(sqlite3.connect(DB)) as db, db:
        if not db.execute("UPDATE enrollment SET revoked=1 WHERE name=?", (name,)).rowcount:
            raise ValueError("Unknown personal account")
        db.execute("DELETE FROM turnusers_lt WHERE name=? AND realm=?", (name, REALM))


def enroll(server, uid, clid, meta):
    if type(clid) is not int or not 1 <= clid <= 65535 or not uid or not server:
        raise ValueError()
    identity = f"{server}:{uid}"
    match = re.search(r"LAK2:([a-f0-9]{32}):([A-Za-z0-9+/]{342}==)$", meta)
    if not match:
        raise PermissionError()
    proof, pub = match.groups()
    if proof != hashlib.sha256(f"{identity}:{clid}:{pub}".encode()).hexdigest()[:32]:
        raise PermissionError()
    modulus = int.from_bytes(base64.b64decode(pub,validate=True),"big")
    if modulus.bit_length()!=2048 or not modulus%2:
        raise ValueError()
    recipient = rsa.RSAPublicNumbers(65537, modulus).public_key()
    name = "la-" + hashlib.sha256(identity.encode()).hexdigest()[:40]
    password = hmac.digest(MASTER, f"{REALM}:{name}".encode(), "sha256").hex()
    # coturn's long-term credential database format.
    key = hashlib.md5(f"{name}:{REALM}:{password}".encode()).hexdigest()
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO enrollment(name) VALUES(?)", (name,))
        if not db.execute("""UPDATE enrollment SET proof=? WHERE name=?
                          AND revoked=0 AND (proof IS NULL OR proof<>?)""",
                          (proof, name, proof)).rowcount:
            raise PermissionError()
        db.execute("INSERT OR REPLACE INTO turnusers_lt VALUES(?,?,?)", (REALM, name, key))
    data = json.dumps({"username":name, "password":password}).encode()
    encrypted = recipient.encrypt(data,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                   algorithm=hashes.SHA256(),label=None))
    return "LAR2:"+proof+":"+base64.b64encode(encrypted).decode()


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:]==["check"]:
        try:
            scan(True)
        except (OSError, ValueError, KeyError, IndexError) as error:
            print("SQ 检查失败，请核对地址、端口、账号、权限和虚拟服务器 ID。",type(error).__name__,file=sys.stderr)
            sys.exit(1)
        sys.exit()
    initialize()
    if len(sys.argv) == 3 and sys.argv[1] == "revoke":
        revoke(sys.argv[2])
    else:
        while True:
            try:
                scan()
            except (OSError, ValueError, KeyError, IndexError, sqlite3.Error) as error:
                print("ServerQuery unavailable:",type(error).__name__,file=sys.stderr)
                time.sleep(5)
