"""Experimental local one-time Guardian proof gate, not an Execution Release."""
from contextlib import closing
from dataclasses import replace
import secrets
from .execution_ledger import canonical_json, sha256_json
from .guardian_authorization import GuardianExpectation
from .operational_authorization import verify_operational_proof
from .operational_registry import OperationalTrustRegistry
from .event_crypto import EventKeyBinding

class OperationalReplayGate:
    def __init__(self, registry):
        if type(registry) is not OperationalTrustRegistry:
            raise ValueError("operational registry required")
        self.registry = registry
        with closing(registry._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS operational_challenges (
                challenge TEXT PRIMARY KEY, dse TEXT NOT NULL, device TEXT NOT NULL,
                actor TEXT NOT NULL, key_id TEXT NOT NULL, intent TEXT NOT NULL,
                tx TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
                consumed INTEGER NOT NULL DEFAULT 0 CHECK(consumed IN (0,1)))""")

            db.execute("""CREATE TABLE IF NOT EXISTS operational_consumption_evidence (
                challenge TEXT PRIMARY KEY, proof_digest TEXT NOT NULL,
                proof_json BLOB NOT NULL, consumed_at INTEGER NOT NULL,
                FOREIGN KEY(challenge) REFERENCES operational_challenges(challenge))""")

    def consumption_evidence(self, challenge):
        """Read local evidence; absence for legacy consumed challenges is possible."""
        with closing(self.registry._connect()) as db:
            row = db.execute("""SELECT proof_digest,proof_json,consumed_at
                FROM operational_consumption_evidence WHERE challenge=?""",(challenge,)).fetchone()
            if row is None:
                return None
            return dict(challenge=challenge,proof_digest=row[0],proof_json=bytes(row[1]),consumed_at=row[2])

    def issue(self, expected: GuardianExpectation, *, now: int, ttl: int = 120):
        """Trusted caller supplies transaction context; gate generates challenge."""
        if type(now) is not int or now < 0 or type(ttl) is not int or not 1 <= ttl <= 120:
            raise ValueError("invalid challenge lifetime")
        if now+ttl>9007199254740991:
            raise ValueError("invalid challenge deadline")
        challenge = secrets.token_hex(32)
        with closing(self.registry._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT public_key,algorithm FROM operational_guardian_keys
                WHERE dse=? AND device=? AND actor=? AND key_id=? AND active=1""",
                (expected.dse_id,expected.device_id,expected.binding.identity,
                 expected.binding.key_id)).fetchone()
            if not row or expected.binding != EventKeyBinding(
                    expected.binding.identity,expected.binding.key_id,row[1],row[0]):
                raise ValueError("untrusted Guardian")
            db.execute("INSERT INTO operational_challenges VALUES (?,?,?,?,?,?,?,?,?,0)",
                (challenge,expected.dse_id,expected.device_id,expected.binding.identity,
                 expected.binding.key_id,expected.intent_digest,expected.transaction_digest,
                 now,now+ttl))
        return replace(expected, challenge=challenge)

    def consume(self, proof, expected: GuardianExpectation, *, now: int) -> bool:
        """True only after durable commit; caller must not equate this with Release."""
        if type(now) is not int or now < 0:
            return False
        with closing(self.registry._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT c.issued,c.expires,k.public_key,k.algorithm
                FROM operational_challenges c JOIN operational_guardian_keys k
                ON c.dse=k.dse AND c.device=k.device AND c.actor=k.actor AND c.key_id=k.key_id
                WHERE c.challenge=? AND c.dse=? AND c.device=? AND c.actor=?
                AND c.key_id=? AND c.intent=? AND c.tx=? AND c.consumed=0 AND k.active=1""",
                (expected.challenge,expected.dse_id,expected.device_id,
                 expected.binding.identity,expected.binding.key_id,
                 expected.intent_digest,expected.transaction_digest)).fetchone()
            if not row or not row[0] <= now < row[1]:
                return False
            binding = EventKeyBinding(expected.binding.identity,expected.binding.key_id,row[3],row[2])
            if binding != expected.binding:
                return False
            if not verify_operational_proof(proof,replace(expected,binding=binding),now=now):
                return False
            if not row[0] <= proof["issued_at"] < proof["expires_at"] <= row[1]:
                return False
            changed = db.execute("UPDATE operational_challenges SET consumed=1 WHERE challenge=? AND consumed=0",
                                 (expected.challenge,)).rowcount
            if changed != 1:
                return False
            db.execute("INSERT INTO operational_consumption_evidence VALUES (?,?,?,?)",
                (expected.challenge,sha256_json(proof),canonical_json(proof),now))
            return True
