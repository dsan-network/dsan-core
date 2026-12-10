"""Experimental operational proof format. Verification is not execution authority."""
from .guardian_authorization import GuardianExpectation, FIELDS
from .guardian_crypto import verify_guardian_signature
from .guardian_transaction_context import transaction_context_digest
from .execution_ledger import sha256_json
import re
from collections.abc import Mapping

PROTOCOL="dsan:guardian-operational-authorization:p0:1"

def operational_commitment(tx, account, *, intent_digest, policy_digest, executor):
    for digest in (intent_digest,policy_digest):
        if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ValueError("invalid commitment")
    if not isinstance(executor,str) or not re.fullmatch(r"[A-Za-z0-9:._-]{1,96}",executor):
        raise ValueError("invalid executor")
    return sha256_json(dict(protocol=PROTOCOL,purpose="native-testnet-execution",
        chain_id=84532,transaction_digest=transaction_context_digest(tx,account),
        intent_digest=intent_digest,policy_digest=policy_digest,executor=executor))

def verify_operational_proof(proof, expected, *, now):
    """Trusted expected context must contain the operational commitment.
    Separate enrollment, replay consumption and physical assurance are mandatory.
    """
    if type(expected) is not GuardianExpectation or not isinstance(proof,Mapping) or set(proof)!=FIELDS:
        return False
    if proof["protocol"]!=PROTOCOL or proof["decision"]!="approve":
        return False
    for field in ("object_id","actor","dse_id","device_id"):
        if not isinstance(proof[field],str) or not re.fullmatch(r"[A-Za-z0-9:._-]{1,96}",proof[field]):
            return False
    for field in ("intent_digest","transaction_digest","challenge"):
        if not isinstance(proof[field],str) or not re.fullmatch(r"[0-9a-f]{64}",proof[field]):
            return False
    for field in ("dse_id","device_id","intent_digest","transaction_digest","challenge"):
        if proof[field]!=getattr(expected,field):
            return False
    issued,expires=proof["issued_at"],proof["expires_at"]
    if any(type(v) is not int for v in (issued,expires,now)) or not 0<=issued<=now<expires<=9007199254740991 or expires-issued>120:
        return False
    integrity=proof["integrity"]
    if not isinstance(integrity,dict) or set(integrity)!={"signer","key_id","algorithm","signature"}:
        return False
    if any(not isinstance(v,str) or not v for v in integrity.values()) or not re.fullmatch(r"[A-Za-z0-9_-]{86}",integrity["signature"]):
        return False
    try:
        return verify_guardian_signature(proof,expected.binding)
    except (ValueError,TypeError,OverflowError):
        return False
