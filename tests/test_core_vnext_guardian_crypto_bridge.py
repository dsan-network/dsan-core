import base64
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from dsan.core_vnext.event_crypto import EventKeyBinding, signing_bytes
from dsan.core_vnext.guardian_crypto import P256
from dsan.core_vnext.guardian_authorization import GuardianExpectation, PROTOCOL
from dsan.core_vnext.guardian_registry import GuardianTrustRegistry
from dsan.core_vnext.guardian_replay import GuardianReplayGate

def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

class BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry=GuardianTrustRegistry(Path(tmp.name)/"db")
        self.key=ec.derive_private_key(1,ec.SECP256R1())
        self.binding=EventKeyBinding("guardian:1","key:1",P256,b64(
            self.key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)))
        self.registry.register("dse:1","device:1",self.binding)
        self.gate=GuardianReplayGate(self.registry)
        self.expected=self.gate.issue(GuardianExpectation("dse:1","device:1","a"*64,"b"*64,"",self.binding),now=100)
        self.proof=dict(protocol=PROTOCOL,object_id="proof:1",actor="guardian:1",
            dse_id="dse:1",device_id="device:1",intent_digest="a"*64,transaction_digest="b"*64",
            challenge=self.expected.challenge,issued_at=101,expires_at=200,decision="approve",
            integrity=dict(signer="guardian:1",key_id="key:1",algorithm=P256))
        self.sign()

    def sign(self):
        r,s=decode_dss_signature(self.key.sign(signing_bytes(self.proof),ec.ECDSA(hashes.SHA256())))
        self.proof["integrity"]["signature"]=b64(r.to_bytes(32,"big")+s.to_bytes(32,"big"))

    def consume(self):
        return self.gate.consume(self.proof,self.expected,now=150)

    def test_valid_and_replay(self):
        self.assertEqual(self.registry.resolve("dse:1","device:1","guardian:1","key:1"),self.binding)
        self.assertTrue(self.consume())
        self.assertFalse(self.consume())

    def test_algorithm_substitution(self):
        self.proof["integrity"]["algorithm"]="Ed25519"
        self.sign()
        self.assertFalse(self.consume())

    def test_transaction_tampering(self):
        self.proof["transaction_digest"]="c"*64
        self.sign()
        self.assertFalse(self.consume())

    def test_revoked(self):
        self.registry.revoke("dse:1","device:1","guardian:1","key:1")
        self.assertFalse(self.consume())

    def test_invalid_point(self):
        with self.assertRaises(ValueError):
            self.registry.register("dse:2","device:2",EventKeyBinding("guardian:2","key:2",P256,b64(b"\x04"+bytes(64))))
