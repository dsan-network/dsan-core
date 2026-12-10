import base64
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from dsan.core_vnext.event_crypto import EventKeyBinding, signing_bytes
from dsan.core_vnext.guardian_authorization import GuardianExpectation
from dsan.core_vnext.operational_authorization import PROTOCOL
from dsan.core_vnext.operational_registry import OperationalTrustRegistry
from dsan.core_vnext.operational_replay import OperationalReplayGate

def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"trust.db"
        self.registry = OperationalTrustRegistry(self.path)
        self.gate = OperationalReplayGate(self.registry)
        self.key = Ed25519PrivateKey.generate()
        binding = EventKeyBinding("guardian:1","key:1","Ed25519",
            b64(self.key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)))
        self.registry.register("dse:1","device:1",binding)
        self.expected = self.gate.issue(GuardianExpectation(
            "dse:1","device:1","a"*64,"b"*64,"",binding),now=100)
        self.proof = dict(protocol=PROTOCOL,object_id="proof:1",actor="guardian:1",
            dse_id="dse:1",device_id="device:1",intent_digest="a"*64,
            transaction_digest="b"*64,challenge=self.expected.challenge,
            issued_at=101,expires_at=200,decision="approve",
            integrity=dict(signer="guardian:1",key_id="key:1",algorithm="Ed25519"))
        self.sign()

    def sign(self):
        self.proof["integrity"]["signature"] = b64(self.key.sign(signing_bytes(self.proof)))

    def consume(self):
        return self.gate.consume(self.proof,self.expected,now=150)

    def test_once_and_restart(self):
        self.assertTrue(self.consume())
        self.assertFalse(self.consume())
        self.gate = OperationalReplayGate(OperationalTrustRegistry(self.path))
        self.assertFalse(self.consume())

    def test_atomic_evidence(self):
        from dsan.core_vnext.execution_ledger import canonical_json, sha256_json
        self.assertIsNone(self.gate.consumption_evidence(self.expected.challenge))
        self.assertTrue(self.consume())
        gate=OperationalReplayGate(OperationalTrustRegistry(self.path))
        evidence=gate.consumption_evidence(self.expected.challenge)
        self.assertEqual(evidence["proof_json"],canonical_json(self.proof))
        self.assertEqual(evidence["proof_digest"],sha256_json(self.proof))
        self.assertEqual(evidence["consumed_at"],150)
        self.assertFalse(self.consume())

    def test_evidence_failure_rolls_back(self):
        import sqlite3
        from contextlib import closing
        with closing(self.registry._connect()) as db, db:
            db.execute("""CREATE TRIGGER fail_evidence BEFORE INSERT ON operational_consumption_evidence
                BEGIN SELECT RAISE(ABORT,'injected failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.consume()
        self.assertIsNone(self.gate.consumption_evidence(self.expected.challenge))
        with closing(self.registry._connect()) as db, db:
            self.assertEqual(db.execute("SELECT consumed FROM operational_challenges WHERE challenge=?",
                (self.expected.challenge,)).fetchone()[0],0)
            db.execute("DROP TRIGGER fail_evidence")
        self.assertTrue(self.consume())

    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.consume(),range(8)))
        self.assertEqual(sum(results),1)

    def test_revocation(self):
        self.registry.revoke("dse:1","device:1","guardian:1","key:1")
        self.assertFalse(self.consume())

    def test_invalid_does_not_consume(self):
        self.proof["transaction_digest"]="c"*64
        self.assertFalse(self.consume())
        self.proof["transaction_digest"]="b"*64
        self.assertTrue(self.consume())

    def test_reference_domain_rejected(self):
        from dsan.core_vnext.guardian_authorization import PROTOCOL as REFERENCE
        from dsan.core_vnext.guardian_registry import GuardianTrustRegistry
        from dsan.core_vnext.guardian_replay import GuardianReplayGate
        reference=GuardianTrustRegistry(self.path)
        self.assertIsNone(reference.resolve("dse:1","device:1","guardian:1","key:1"))
        with self.assertRaises(ValueError):
            OperationalReplayGate(reference)
        with self.assertRaises(ValueError):
            GuardianReplayGate(reference).issue(self.expected,now=100)
        self.proof["protocol"]=REFERENCE
        self.sign()
        self.assertFalse(self.consume())
        self.proof["protocol"]=PROTOCOL
        self.sign()
        self.assertTrue(self.consume())

    def test_expiry(self):
        self.assertFalse(self.gate.consume(self.proof,self.expected,now=220))

    def test_proof_outside_challenge_window(self):
        self.proof["issued_at"]=99
        self.sign()
        self.assertFalse(self.consume())

    def test_unissued_challenge(self):
        from dataclasses import replace
        expected=replace(self.expected,challenge="d"*64)
        self.proof["challenge"]=expected.challenge
        self.sign()
        self.assertFalse(self.gate.consume(self.proof,expected,now=150))

if __name__ == "__main__":
    unittest.main()
