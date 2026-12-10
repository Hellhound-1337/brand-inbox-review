from hashlib import sha256
import json
import unittest

import attended
import routing_experiment as lab


class AdvisoryTests(unittest.TestCase):
    def test_locked_holdout_and_negative_result(self):
        d=lab.evaluate()
        self.assertEqual(d['train_cases'],20)
        self.assertEqual(d['holdout_cases'],16)
        self.assertEqual(d['prediction_counts']['learned']['urgent_as_urgent'],1)
        self.assertEqual(d['prediction_counts']['learned']['urgent_as_abstain'],7)
        self.assertEqual(d['prediction_counts']['deterministic_urgent_flag']['urgent_as_urgent'],2)
        a=lab.corpus("train.tsv",lab.TRAIN,20)
        b=lab.corpus("holdout.tsv",lab.HOLDOUT,16)
        self.assertFalse({body for _,body in a}&{body for _,body in b})
        self.assertEqual(lab.load().predict("zyxw xyzqq zzyyf"),"abstain")

    def test_advisory_cannot_change_rights_or_allow_user_data(self):
        raw=b'[{"channel":"web-inbox","message":"Please send the tracking number for a fictional jacket."},{"channel":"web-inbox","message":"Smoke from a charger."},{"channel":"web-inbox","message":"One blank glyph."}]'
        with self.assertRaises(ValueError):attended.intake(raw,'operator-authorized','brief',True)
        base=attended.intake(raw,'fictional','brief')
        cmp=attended.intake(raw,'fictional','brief',True)
        self.assertEqual(base['cases'],[{k:v for k,v in c.items() if k!='advisory_urgency'} for c in cmp['cases']])
        case=cmp['cases'][-1]; q=attended.fingerprint("token",case)
        attended.decide(cmp,"token",3,q,"escalate-urgent","brief",None)
        self.assertEqual(case['priority'],'urgent')
        self.assertFalse(case['eligible'])
        with self.assertRaises(ValueError):attended.decide(cmp,"token",3,attended.fingerprint("token",case),"approve","brief","manual-copy-only")
        receipt=attended.decision_receipt(cmp)
        digest=receipt.pop('receipt_sha256')
        self.assertEqual(digest,sha256(json.dumps(receipt,sort_keys=True,separators=(",",":")).encode()).hexdigest())
        self.assertEqual(receipt['states']['escalated'],1)
        self.assertNotIn("tracking",str(receipt))
        self.assertFalse(receipt['sent'])
