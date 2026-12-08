"""Local experimental trust registry. Administrative writes require trusted caller.
SQLite persistence is not hardware-backed rollback protection.
"""
import base64
import re
import sqlite3
from contextlib import closing
from .event_crypto import EventKeyBinding

class GuardianTrustRegistry:
    def __init__(self, path):
        self.path = str(path)
        if self.path == ":memory:":
            raise ValueError("persistent database required")
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS guardian_keys (
                dse TEXT NOT NULL, device TEXT NOT NULL, actor TEXT NOT NULL,
                key_id TEXT NOT NULL, public_key TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL CHECK(active IN (0,1)),
                PRIMARY KEY(actor,key_id))""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS guardian_active_device
                ON guardian_keys(device) WHERE active=1""")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _validate(dse, device, binding):
        if not all(isinstance(v,str) and v.strip() for v in
                   (dse,device,binding.identity,binding.key_id)):
            raise ValueError("missing identity")
        if binding.algorithm != "Ed25519" or not re.fullmatch(
                r"[A-Za-z0-9_-]{43}", binding.public_key):
            raise ValueError("invalid Ed25519 key")
        raw = base64.urlsafe_b64decode(binding.public_key + "=")
        if len(raw)!=32 or base64.urlsafe_b64encode(raw).decode().rstrip("=")!=binding.public_key:
            raise ValueError("noncanonical public key")

    def register(self, dse, device, binding):
        self._validate(dse,device,binding)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM guardian_keys WHERE device=?", (device,)).fetchone():
                raise ValueError("device already enrolled; use rotation")
            db.execute("INSERT INTO guardian_keys VALUES (?,?,?,?,?,1)",
                       (dse,device,binding.identity,binding.key_id,binding.public_key))

    def resolve(self, dse, device, actor, key_id):
        with closing(self._connect()) as db:
            row = db.execute("""SELECT public_key FROM guardian_keys
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,actor,key_id)).fetchone()
        return EventKeyBinding(actor,key_id,"Ed25519",row[0]) if row else None

    def revoke(self, dse, device, actor, key_id):
        with closing(self._connect()) as db, db:
            result = db.execute("""UPDATE guardian_keys SET active=0
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,actor,key_id))
            return result.rowcount == 1

    def rotate(self, dse, device, old_key_id, binding):
        self._validate(dse,device,binding)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE guardian_keys SET active=0
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,binding.identity,old_key_id))
            if result.rowcount != 1:
                raise ValueError("no active matching key")
            db.execute("INSERT INTO guardian_keys VALUES (?,?,?,?,?,1)",
                       (dse,device,binding.identity,binding.key_id,binding.public_key))
