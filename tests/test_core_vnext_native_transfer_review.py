import unittest
from dsan.core_vnext.native_transfer_review import native_transfer_review, review_digest
from dsan.core_vnext.execution_ledger import canonical_json

class NativeTransferReviewTests(unittest.TestCase):
    def setUp(self):
        self.tx=dict(type=2,chainId=84532,to="0x"+"a"*40,value=1000,nonce=2,
                     gas=21000,maxFeePerGas=100,maxPriorityFeePerGas=10,data="0x",accessList=[])
    def test_reference(self):
        expected=b'{"chain_id":84532,"gas_limit":21000,"max_fee_per_gas_wei":"100","max_priority_fee_per_gas_wei":"10","nonce":"2","recipient":"0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","type":"native-transfer-review-v1","value_wei":"1000"}'
        self.assertEqual(canonical_json(native_transfer_review(self.tx)),expected)
    def test_mutations(self):
        for field,value in dict(to="0x"+"b"*40,value=1001,nonce=3,maxFeePerGas=101,maxPriorityFeePerGas=11).items():
            with self.subTest(field=field):
                self.assertNotEqual(review_digest(self.tx),review_digest(dict(self.tx,**{field:value})))
    def test_reject(self):
        for field,value in dict(type=0,chainId=1,gas=22000,data="0x01",accessList=[{}],value=True,maxFeePerGas=2**64-1).items():
            with self.subTest(field=field),self.assertRaises(ValueError):
                native_transfer_review(dict(self.tx,**{field:value}))
        with self.assertRaises(ValueError):
            native_transfer_review(dict(self.tx,extra=1))
