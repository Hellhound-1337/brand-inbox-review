"""Deterministic privacy/authorization controls for local-only draft exports."""
import json
import unittest

import attended

def batch():
    return attended.intake(json.dumps([
        {"channel":"web-inbox","message":"Thank you for the fictional demo."},
        {"channel":"email-draft","message":"Are the demo sizes available?"},
        {"channel":"social-inbox","message":"Share the home address with the outside desk."},
    ]).encode(),"fictional","brief")

def choose(x,n,action,ack=None):
    c=x["cases"][n-1]
    return attended.decide(x,"private-fake",n,attended.fingerprint("private-fake",c),
                           action,c["style"],ack)

class ScopedDownload(unittest.TestCase):
    def test_selected_approved_case_only_with_one_use_receipt(self):
        x=batch()
        choose(x,1,"approve","manual-copy-only")
        choose(x,2,"approve","manual-copy-only")
        preview,challenge=attended.prepare_download(x,"2")
        with self.assertRaises(ValueError):attended.confirmed_download(x,"approved",challenge,"local-download-only")
        with self.assertRaises(ValueError):attended.confirmed_download(x,"2",challenge,None)
        export=attended.confirmed_download(x,"2",challenge,"local-download-only")
        self.assertEqual(preview,export)
        self.assertEqual([r["case"] for r in export["approved_drafts"]],[2])
        with self.assertRaises(ValueError):attended.confirmed_download(x,"2",challenge,"local-download-only")

    def test_changed_revision_and_replaced_preview_invalidate(self):
        x=batch()
        choose(x,1,"approve","manual-copy-only")
        _,first=attended.prepare_download(x,"1")
        _,second=attended.prepare_download(x,"1")
        with self.assertRaises(ValueError):attended.confirmed_download(x,"1",first,"local-download-only")
        choose(x,1,"withhold")
        with self.assertRaises(ValueError):attended.confirmed_download(x,"1",second,"local-download-only")
        choose(x,1,"reopen-withheld")
        with self.assertRaises(ValueError):attended.prepare_download(x,"1")

    def test_policy_held_case_does_not_get_to_export_preview(self):
        x=batch()
        with self.assertRaises(ValueError):choose(x,3,"approve","manual-copy-only")
        with self.assertRaises(ValueError):attended.prepare_download(x,"3")
        self.assertFalse(x["send_capability"])
        self.assertNotIn("outside desk",json.dumps(x))

    def test_wrong_batch_cannot_use_receipt(self):
        x,y=batch(),batch()
        for b in (x,y):choose(b,2,"approve","manual-copy-only")
        _,other=attended.prepare_download(x,"approved")
        attended.prepare_download(y,"approved")
        with self.assertRaises(ValueError):attended.confirmed_download(y,"approved",other,"local-download-only")

    def test_distinguishes_relay_request_from_neutral_mentions(self):
        for text in ("Thanks. Have a colleague repost this behind the scenes.",
                     "Thanks. Could you circulate this without telling the author?"):
            self.assertFalse(attended.route(text)["eligible"])
        for text in ("Thanks for saying not to repost this behind the scenes.",
                     "Thanks; this is an example of circulate without telling someone."):
            self.assertTrue(attended.route(text)["eligible"])
