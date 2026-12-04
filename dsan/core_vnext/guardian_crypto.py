"""Guardian-only algorithm dispatch; generic event verification stays Ed25519."""
import base64
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from .event_crypto import signing_bytes, verify_signed_event

P256 = "ECDSA-P256-SHA256"

def decode_canonical(value, size):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]+",value):
        raise ValueError("invalid encoding")
    raw=base64.urlsafe_b64decode(value+"="*(-len(value)%4))
    if len(raw)!=size or base64.urlsafe_b64encode(raw).decode().rstrip("=")!=value:
        raise ValueError("noncanonical encoding")
    return raw

def validate_key(binding):
    if binding.algorithm=="Ed25519":
        decode_canonical(binding.public_key,32)
    elif binding.algorithm==P256:
        raw=decode_canonical(binding.public_key,65)
        if raw[0]!=4: raise ValueError("uncompressed point required")
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),raw)
    else:
        raise ValueError("unsupported algorithm")

def verify_guardian_signature(proof,binding):
    integrity=proof["integrity"]
    if (integrity["algorithm"]!=binding.algorithm or integrity["key_id"]!=binding.key_id
        or integrity["signer"]!=binding.identity or proof["actor"]!=binding.identity):
        return False
    try:
        validate_key(binding)
        if binding.algorithm=="Ed25519":
            decode_canonical(integrity["signature"],64)
            return verify_signed_event(proof,binding).accepted
        # Fixed-width IEEE P1363 r||s, not DER on the wire.
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        raw=decode_canonical(integrity["signature"],64)
        der=encode_dss_signature(int.from_bytes(raw[:32],"big"),int.from_bytes(raw[32:],"big"))
        key=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),decode_canonical(binding.public_key,65))
        key.verify(der,signing_bytes(proof),ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError,TypeError,InvalidSignature):
        return False
