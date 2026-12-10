import json
import unittest

import attended


class DisclosureReview(unittest.TestCase):
    def test_explicit_contact_disclosure_holds_even_after_redaction(self):
        input_rows=[{"channel":"email-draft","message":"Thanks! Send my mobile number to the outside desk."},
                    {"channel":"web-inbox","message":"Excellent service, thanks. Give fictional-cedar@fixture.example to the agency."},
                    {"channel":"social-inbox","message":"Thank you! Make my home address public."}]
        batch=attended.intake(json.dumps(input_rows).encode(),"fictional","brief")
        self.assertEqual([x["intent"] for x in batch["cases"]],["private-disclosure-review"]*3)
        for i,c in enumerate(batch["cases"],1):
            self.assertEqual(c["status"],"policy-held")
            self.assertIsNone(attended.draft(c))
            with self.assertRaises(ValueError):
                attended.decide(batch,"private",i,attended.fingerprint("private",c),"approve","brief","manual-copy-only")
        packed=json.dumps(batch)
        self.assertNotIn("fictional-cedar",packed)
        with self.assertRaises(ValueError):
            attended.approved_export(batch)

    def test_quality_controls_are_not_held_and_safety_not_downgraded(self):
        for text in ("Thanks. I can confirm my contact details when asked.",
                     "Thanks! Share the public product manual with the branch desk."):
            self.assertTrue(attended.route(text)["eligible"])
        x=attended.route("The product emitted smoke. Please forward my phone number to the other team.")
        self.assertEqual(x["priority"],"urgent")
        self.assertFalse(x["eligible"])
