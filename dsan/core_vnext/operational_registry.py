"""Local operational-domain trust registry; enrollment is administrative, not attestation. Administrative writes require trusted caller.
SQLite persistence is not hardware-backed rollback protection.
"""
import sqlite3
from contextlib import closing
from .event_crypto import EventKeyBinding
from .guardian_crypto import validate_key

class OperationalTrustRegistry:
    def __init__(self, path):
        self.path = str(path)
        if not self.path or self.path == ":memory:":
            raise ValueError("persistent database required")
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS operational_guardian_keys (
                dse TEXT NOT NULL, device TEXT NOT NULL, actor TEXT NOT NULL,
                key_id TEXT NOT NULL, public_key TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL CHECK(active IN (0,1)),
                PRIMARY KEY(actor,key_id))""")
            db.execute("BEGIN IMMEDIATE")
            if "algorithm" not in {r[1] for r in db.execute("PRAGMA table_info(operational_guardian_keys)")}:
                db.execute("ALTER TABLE operational_guardian_keys ADD COLUMN algorithm TEXT NOT NULL DEFAULT 'Ed25519'")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS operational_guardian_active_device
                ON operational_guardian_keys(device) WHERE active=1""")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _validate(dse, device, binding):
        if not all(isinstance(v,str) and v.strip() for v in
                   (dse,device,binding.identity,binding.key_id)):
            raise ValueError("missing identity")
        validate_key(binding)

    def register(self, dse, device, binding):
        self._validate(dse,device,binding)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM operational_guardian_keys WHERE device=?", (device,)).fetchone():
                raise ValueError("device already enrolled; use rotation")
            db.execute("INSERT INTO operational_guardian_keys (dse,device,actor,key_id,public_key,active,algorithm) VALUES (?,?,?,?,?,1,?)",
                       (dse,device,binding.identity,binding.key_id,binding.public_key,binding.algorithm))

    def resolve(self, dse, device, actor, key_id):
        with closing(self._connect()) as db:
            row = db.execute("""SELECT public_key,algorithm FROM operational_guardian_keys
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,actor,key_id)).fetchone()
        return EventKeyBinding(actor,key_id,row[1],row[0]) if row else None

    def revoke(self, dse, device, actor, key_id):
        with closing(self._connect()) as db, db:
            result = db.execute("""UPDATE operational_guardian_keys SET active=0
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,actor,key_id))
            return result.rowcount == 1

    def rotate(self, dse, device, old_key_id, binding):
        self._validate(dse,device,binding)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE operational_guardian_keys SET active=0
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (dse,device,binding.identity,old_key_id))
            if result.rowcount != 1:
                raise ValueError("no active matching key")
            db.execute("INSERT INTO operational_guardian_keys (dse,device,actor,key_id,public_key,active,algorithm) VALUES (?,?,?,?,?,1,?)",
                       (dse,device,binding.identity,binding.key_id,binding.public_key,binding.algorithm))
