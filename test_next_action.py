import unittest
import attended
from inbox_workbench import board


class Withholding(unittest.TestCase):
    def test_requires_explicit_reopen_and_fresh_ack(self):
        data=b'[{"channel":"web-inbox","message":"Can you share the sizes for the fictional test?"}]'
        batch=attended.intake(data,"fictional","brief")
        token="test"
        c=batch["cases"][0]
        step=lambda action,proof=None,ack=None:attended.decide(batch,token,1,
            proof or attended.fingerprint(token,c),action,"brief",ack)
        step("approve",ack="manual-copy-only")
        self.assertEqual(len(attended.approved_export(batch)["approved_drafts"]),1)
        step("withhold")
        self.assertEqual(c["status"],"withheld")
        self.assertNotIn("Preview selected voice",board(batch,token,focused=1,action="withhold"))
        self.assertIn("Return to review",board(batch,token,focused=1,action="withhold"))
        self.assertIn('tabindex="-1" autofocus',board(batch,token,focused=1,action="withhold"))
        with self.assertRaises(ValueError):attended.approved_export(batch)
        with self.assertRaises(ValueError):step("style")
        old=attended.fingerprint(token,c)
        step("reopen-withheld")
        with self.assertRaisesRegex(ValueError,"stale"):step("approve",proof=old,ack="manual-copy-only")
        with self.assertRaises(ValueError):step("approve")
        step("approve",ack="manual-copy-only")
        self.assertFalse(attended.approved_export(batch)["any_sent"])
