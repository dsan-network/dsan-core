import base64
import unittest
from dataclasses import replace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from dsan.core_vnext.event_crypto import EventKeyBinding, signing_bytes
from dsan.core_vnext.guardian_authorization import (
    PROTOCOL, GuardianExpectation, verify_guardian_proof,
)

def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

class GuardianProofTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        binding = EventKeyBinding("guardian:g1", "key:1", "Ed25519",
            b64(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)))
        self.expected = GuardianExpectation("dse:1", "device:1", "a"*64,
                                             "b"*64, "c"*64, binding)
        self.proof = dict(protocol=PROTOCOL, object_id="proof:1", actor="guardian:g1",
            dse_id="dse:1", device_id="device:1", intent_digest="a"*64,
            transaction_digest="b"*64, challenge="c"*64, issued_at=100,
            expires_at=200, decision="approve",
            integrity=dict(signer="guardian:g1", key_id="key:1", algorithm="Ed25519"))
        self.sign()

    def sign(self):
        self.proof["integrity"]["signature"] = b64(self.key.sign(signing_bytes(self.proof)))

    def verify(self, now=150, expected=None):
        return verify_guardian_proof(self.proof, expected or self.expected, now=now)

    def test_valid(self):
        self.assertTrue(self.verify())

    def test_tampered_transaction(self):
        self.proof["transaction_digest"] = "d"*64
        self.assertFalse(self.verify())
        self.assertFalse(self.verify(expected=replace(self.expected, transaction_digest="d"*64)))

    def test_wrong_challenge_even_if_signed(self):
        self.proof["challenge"] = "d"*64
        self.sign()
        self.assertFalse(self.verify())

    def test_expired_and_future(self):
        self.assertFalse(self.verify(now=200))
        self.assertFalse(self.verify(now=99))

    def test_unknown_key(self):
        self.key = Ed25519PrivateKey.generate()
        self.sign()
        self.assertFalse(self.verify())

    def test_denial(self):
        self.proof["decision"] = "deny"
        self.sign()
        self.assertFalse(self.verify())

    def test_malformed(self):
        self.proof["integrity"]["signature"] = "!"
        self.assertFalse(self.verify())

    def test_wrong_device(self):
        self.proof["device_id"] = "device:2"
        self.sign()
        self.assertFalse(self.verify())

    def test_extra_field(self):
        self.proof["public_key"] = "untrusted"
        self.sign()
        self.assertFalse(self.verify())

if __name__ == "__main__":
    unittest.main()
