"""Restricted Base Sepolia review projection; not a release or signing boundary."""
import re
from .execution_ledger import sha256_json

UINT64_MAX = (1 << 64) - 1
FIELDS = frozenset(("type","chainId","to","value","nonce","gas","maxFeePerGas",
                    "maxPriorityFeePerGas","data","accessList"))

def native_transfer_review(tx):
    """Project a complete, normalized unsigned EIP-1559 transaction.
    Reject unknown fields, calldata, access lists and unsupported quantities.
    Sender/account binding and exact signing preimage must be checked separately.
    """
    if not isinstance(tx,dict) or set(tx)!=FIELDS:
        raise ValueError("unexpected transaction fields")
    for field in ("type","chainId","value","nonce","gas","maxFeePerGas","maxPriorityFeePerGas"):
        if type(tx[field]) is not int or not 0<=tx[field]<=UINT64_MAX:
            raise ValueError("invalid integer")
    if tx["type"]!=2 or tx["chainId"]!=84532 or tx["gas"]!=21000:
        raise ValueError("unsupported network or transaction")
    if tx["data"]!="0x" or tx["accessList"]!=[]:
        raise ValueError("unsupported calldata or access list")
    if not isinstance(tx["to"],str) or not re.fullmatch(r"0x[0-9a-f]{40}",tx["to"]):
        raise ValueError("invalid recipient")
    value,fee,tip=tx["value"],tx["maxFeePerGas"],tx["maxPriorityFeePerGas"]
    if not value or not fee or tip>fee or value+21000*fee>UINT64_MAX:
        raise ValueError("invalid value or fee bounds")
    return dict(chain_id=84532,gas_limit=21000,max_fee_per_gas_wei=str(fee),
                max_priority_fee_per_gas_wei=str(tip),nonce=str(tx["nonce"]),
                recipient=tx["to"],type="native-transfer-review-v1",value_wei=str(value))

def review_digest(tx):
    return sha256_json(native_transfer_review(tx))
