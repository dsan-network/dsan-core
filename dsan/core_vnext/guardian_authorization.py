"""Experimental Guardian proof verifier; not an execution release or replay gate."""
from dataclasses import dataclass
import re
from typing import Mapping, Any

from .event_crypto import EventKeyBinding
from .guardian_crypto import verify_guardian_signature

PROTOCOL = "dsan:guardian-transaction-authorization:p0:1"
FIELDS = frozenset(("protocol", "object_id", "actor", "dse_id", "device_id",
                    "intent_digest", "transaction_digest", "challenge",
                    "issued_at", "expires_at", "decision", "integrity"))

@dataclass(frozen=True)
class GuardianExpectation:
    dse_id: str
    device_id: str
    intent_digest: str
    transaction_digest: str
    challenge: str
    binding: EventKeyBinding

def verify_guardian_proof(proof: Mapping[str, Any], expected: GuardianExpectation,
                          *, now: int) -> bool:
    """Check proof against trusted caller context; caller MUST enforce one-time use.

    Binding and expectation must originate from trusted local state, not proof.
    A true result establishes signature and context only, not human presence,
    active key status, policy permission or execution authority.
    """
    if not isinstance(proof, Mapping) or set(proof) != FIELDS:
        return False
    if proof["protocol"] != PROTOCOL or proof["decision"] != "approve":
        return False
    for field in ("object_id", "actor", "dse_id", "device_id"):
        if not isinstance(proof[field], str) or not proof[field]:
            return False
    for field in ("intent_digest", "transaction_digest", "challenge"):
        value = proof[field]
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            return False
    for field in ("dse_id", "device_id", "intent_digest", "transaction_digest", "challenge"):
        if proof[field] != getattr(expected, field):
            return False
    issued, expires = proof["issued_at"], proof["expires_at"]
    if any(type(v) is not int for v in (issued, expires, now)):
        return False
    if not (0 <= issued <= now < expires and 0 < expires - issued <= 300):
        return False
    integrity = proof["integrity"]
    if not isinstance(integrity, dict) or set(integrity) != {"signer", "key_id", "algorithm", "signature"}:
        return False
    if any(not isinstance(v, str) or not v for v in integrity.values()):
        return False
    if not re.fullmatch(r"[A-Za-z0-9_-]{86}", integrity["signature"]):
        return False
    try:
        return verify_guardian_signature(proof, expected.binding)
    except (ValueError, TypeError, OverflowError):
        return False
