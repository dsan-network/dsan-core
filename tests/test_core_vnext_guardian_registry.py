import base64
import sqlite3
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from dsan.core_vnext.event_crypto import EventKeyBinding
from dsan.core_vnext.guardian_registry import GuardianTrustRegistry

def key(kid):
    raw = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return EventKeyBinding("guardian:1",kid,"Ed25519",base64.urlsafe_b64encode(raw).decode().rstrip("="))

class RegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"trust.db"
        self.registry = GuardianTrustRegistry(self.path)
        self.key = key("key:1")
        self.registry.register("dse:1","device:1",self.key)

    def resolve(self,kid="key:1"):
        return self.registry.resolve("dse:1","device:1","guardian:1",kid)

    def test_persistence(self):
        self.registry = GuardianTrustRegistry(self.path)
        self.assertEqual(self.resolve(),self.key)

    def test_unknown(self):
        self.assertIsNone(self.registry.resolve("dse:2","device:1","guardian:1","key:1"))
        self.assertIsNone(self.resolve("unknown"))

    def test_revoke(self):
        self.assertTrue(self.registry.revoke("dse:1","device:1","guardian:1","key:1"))
        self.registry = GuardianTrustRegistry(self.path)
        self.assertIsNone(self.resolve())
        with self.assertRaises(ValueError):
            self.registry.register("dse:1","device:1",key("key:2"))

    def test_rotation(self):
        new = key("key:2")
        self.registry.rotate("dse:1","device:1","key:1",new)
        self.assertIsNone(self.resolve())
        self.assertEqual(self.resolve("key:2"),new)

    def test_failed_rotation_atomic(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.registry.rotate("dse:1","device:1","key:1",self.key)
        self.assertEqual(self.resolve(),self.key)

    def test_duplicate_device(self):
        with self.assertRaises(ValueError):
            self.registry.register("dse:2","device:1",key("key:2"))

    def test_duplicate_public_key(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.registry.register("dse:2","device:2",self.key)

if __name__ == "__main__":
    unittest.main()
