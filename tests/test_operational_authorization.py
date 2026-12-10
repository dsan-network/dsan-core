import unittest
import base64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from dsan.core_vnext.event_crypto import EventKeyBinding,signing_bytes
from dsan.core_vnext.guardian_authorization import GuardianExpectation,verify_guardian_proof,PROTOCOL as REFERENCE
from dsan.core_vnext.guardian_transaction_context import AccountContext
from dsan.core_vnext.operational_authorization import PROTOCOL,operational_commitment,verify_operational_proof

def b64(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

class OperationalAuthorizationTests(unittest.TestCase):
    def test_domain_separation(self):
        key=Ed25519PrivateKey.generate()
        binding=EventKeyBinding("guardian:a","key:a","Ed25519",b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)))
        account=AccountContext("dse:a","account:a","0x"+"b"*40,1)
        tx=dict(type=2,chainId=84532,to="0x"+"a"*40,value=1000,nonce=2,gas=21000,
            maxFeePerGas=100,maxPriorityFeePerGas=10,data="0x",accessList=[])
        args=dict(intent_digest="a"*64,policy_digest="b"*64,executor="executor:a")
        digest=operational_commitment(tx,account,**args)
        self.assertNotEqual(digest,operational_commitment(tx,account,**dict(args,executor="executor:b")))
        expected=GuardianExpectation("dse:a","device:a",args["intent_digest"],digest,"c"*64,binding)
        proof=dict(protocol=PROTOCOL,object_id="proof:a",actor="guardian:a",dse_id="dse:a",
            device_id="device:a",intent_digest=args["intent_digest"],transaction_digest=digest,
            challenge="c"*64,issued_at=100,expires_at=200,decision="approve",
            integrity=dict(signer="guardian:a",key_id="key:a",algorithm="Ed25519"))
        proof["integrity"]["signature"]=b64(key.sign(signing_bytes(proof)))
        self.assertTrue(verify_operational_proof(proof,expected,now=150))
        self.assertFalse(verify_guardian_proof(proof,expected,now=150))
        self.assertFalse(verify_operational_proof(proof,expected,now=200))
        proof["protocol"]=REFERENCE
        proof["integrity"]["signature"]=b64(key.sign(signing_bytes(proof)))
        self.assertTrue(verify_guardian_proof(proof,expected,now=150))
        self.assertFalse(verify_operational_proof(proof,expected,now=150))
