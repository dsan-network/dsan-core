import unittest
from dataclasses import replace
from dsan.core_vnext.guardian_transaction_context import AccountContext, transaction_context_digest, expectation_for_transfer
from dsan.core_vnext.event_crypto import EventKeyBinding

class TransactionContextTests(unittest.TestCase):
    def setUp(self):
        self.tx=dict(type=2,chainId=84532,to="0x"+"a"*40,value=1000,nonce=2,
                     gas=21000,maxFeePerGas=100,maxPriorityFeePerGas=10,data="0x",accessList=[])
        self.account=AccountContext("dse:a","account:a","0x"+"b"*40,1)
    def test_account_substitution(self):
        original=transaction_context_digest(self.tx,self.account)
        for field,value in dict(dse_id="dse:b",account_id="account:b",sender="0x"+"c"*40,key_epoch=2).items():
            with self.subTest(field=field):
                self.assertNotEqual(original,transaction_context_digest(self.tx,replace(self.account,**{field:value})))
    def test_transaction_substitution(self):
        self.assertNotEqual(transaction_context_digest(self.tx,self.account),
            transaction_context_digest(dict(self.tx,value=1001),self.account))
    def test_expectation(self):
        binding=EventKeyBinding("guardian:a","key:a","Ed25519","unused-fixture")
        expected=expectation_for_transfer(self.tx,self.account,device_id="device:a",intent_digest="a"*64,binding=binding)
        self.assertEqual(expected.transaction_digest,transaction_context_digest(self.tx,self.account))
        self.assertEqual(expected.dse_id,self.account.dse_id)
        self.assertEqual(expected.challenge,"")
    def test_invalid_epoch(self):
        for epoch in (0,True,-1):
            with self.assertRaises(ValueError):
                transaction_context_digest(self.tx,replace(self.account,key_epoch=epoch))
