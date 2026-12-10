import hashlib
import json
import unittest

import attended
from inbox_acquisition import acquire_csv

CSV = b'Platform,Text,Internal ref\nweb-inbox,"Thanks, this was excellent. NAME[Demo Grey]",SECRET-FIXTURE\nother-local,"A recall? There was smoke.",IGNORE-THIS\n'
CFG = {"message_column":"Text", "channel_column":"Platform", "default_channel":""}

class AcquisitionTests(unittest.TestCase):
    def test_redacts_and_discards(self):
        b = acquire_csv(CSV, CFG, "brief")
        self.assertEqual(b["acquisition"]["discarded_columns"], 1)
        self.assertEqual(b["cases"][0]["redactions"], {"marked_name":1})
        self.assertEqual(b["cases"][1]["priority"], "urgent")
        self.assertFalse(b["cases"][1]["eligible"])
        self.assertTrue(all(x not in json.dumps(b) for x in ("SECRET-FIXTURE","Demo Grey","There was smoke")))

    def test_invalid_mapping_or_row_denies_whole_import(self):
        for blob,cfg in ((CSV, {**CFG,"default_channel":"web-inbox"}),
                         (CSV.replace(b"Platform",b"text"),CFG),
                         (CSV.replace(b"other-local",b"external-account"), CFG),
                         (CSV+b"web-inbox,too-few\n",CFG),
                         (CSV.replace(b'"Thanks',b'"broken Thanks').replace(b'Grey]"',b'Grey]'),CFG)):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                acquire_csv(blob,cfg,"brief")

    def test_export_integrity_and_urgent_revocation(self):
        b = acquire_csv(CSV, CFG, "brief")
        c = b["cases"][0]
        attended.decide(b,"token",1,attended.fingerprint("token",c),"approve","brief","manual-copy-only")
        exported = attended.approved_export(b)
        saved = exported.pop("export_content_sha256")
        canonical=json.dumps(exported,sort_keys=True,separators=(",",":"),ensure_ascii=True)
        self.assertEqual(saved,hashlib.sha256(canonical.encode("ascii")).hexdigest())
        self.assertFalse(exported["any_sent"])
        p=attended.fingerprint("token",c)
        attended.decide(b,"token",1,p,"escalate-urgent","brief",None)
        self.assertEqual(c["priority"],"urgent")
        with self.assertRaises(ValueError):
            attended.approved_export(b)
