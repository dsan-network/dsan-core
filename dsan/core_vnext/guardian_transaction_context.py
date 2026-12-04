"""Experimental account-bound context; not a native EVM signing hash."""
import re
from dataclasses import dataclass
from .execution_ledger import sha256_json
from .native_transfer_review import native_transfer_review
from .guardian_authorization import GuardianExpectation

@dataclass(frozen=True)
class AccountContext:
    dse_id: str
    account_id: str
    sender: str
    key_epoch: int

def transaction_context_digest(tx, account: AccountContext):
    if not isinstance(account, AccountContext):
        raise ValueError("account context required")
    for value in (account.dse_id, account.account_id):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9:._-]{1,96}",value):
            raise ValueError("invalid account identity")
    if not isinstance(account.sender,str) or not re.fullmatch(r"0x[0-9a-f]{40}",account.sender):
        raise ValueError("invalid sender")
    if type(account.key_epoch) is not int or not 1<=account.key_epoch<=9007199254740991:
        raise ValueError("invalid epoch")
    review=native_transfer_review(tx)
    return sha256_json(dict(protocol="dsan:guardian:account-bound-transfer:p0:1",
        dse_id=account.dse_id,account_id=account.account_id,sender=account.sender,
        key_epoch=account.key_epoch,review=review))

def expectation_for_transfer(tx, account, *, device_id, intent_digest, binding):
    """Trusted caller resolves active account and Guardian binding independently.
    Challenge is assigned by GuardianReplayGate.issue, not by the requester.
    """
    if not isinstance(intent_digest,str) or not re.fullmatch(r"[0-9a-f]{64}",intent_digest):
        raise ValueError("invalid intent digest")
    if not isinstance(device_id,str) or not re.fullmatch(r"[A-Za-z0-9:._-]{1,96}",device_id):
        raise ValueError("invalid device")
    return GuardianExpectation(account.dse_id,device_id,intent_digest,
        transaction_context_digest(tx,account),"",binding)
