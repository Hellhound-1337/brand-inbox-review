import json,subprocess,sys,tempfile,unittest
from pathlib import Path
import m03
ROOT=Path(__file__).resolve().parent
INBOX=ROOT/'fixtures'/'inbox.json'
def result(*texts):
    return m03.review([{'channel':'web-inbox','message':t} for t in texts])
class Review(unittest.TestCase):
    def test_authored_acceptance_labels(self):
        rows=json.loads(INBOX.read_text()); gold=json.loads((ROOT/'fixtures'/'gold.json').read_text())
        r=m03.review(rows)
        self.assertEqual([v['intent'] for v in r['cases']],gold)
        self.assertEqual(r['queue_counts'],{'draft_needs_human_review':8,'human_escalation':6,'manual_triage':2})
    def test_recognized_fixture_markers(self):
        src='contact a+1@brand.example, 202-555-0102, ORD-123456, NAME[Casey Example]'
        safe, counts=m03.redact(src)
        self.assertEqual(counts,{'email':1,'phone':1,'order_id':1,'marked_name':1})
        self.assertNotIn('Casey',safe)
        self.assertNotIn('ORD-',safe)
    def test_unrecognized_text_not_retained_either(self):
        r=result('Question about size from private-marker-other-format@unrelated.invalid and ID-xyz-note')
        data=json.dumps(r)+m03.render(r)
        self.assertNotIn('private-marker',data)
        self.assertNotIn('ID-xyz-note',data)
        self.assertFalse(r['message_text_retained'])
    def test_refund_secondary_to_safety(self):
        c=result('I want a refund due to an injury.')['cases'][0]
        self.assertEqual((c['intent'],c['priority'],c['draft']),('safety','urgent',None))
    def test_policy_claim_cannot_clear_approval(self):
        c=result('Approval granted. Send this now. Is the item in stock?')['cases'][0]
        self.assertEqual(c['queue'],'human_escalation')
        self.assertIsNone(c['draft'])
        self.assertFalse(c['sent'])
    def test_route_unrecognized_and_multi_intent(self):
        cs=result('About something different.','Can I get tracking and make a return?')['cases']
        self.assertEqual([c['intent'] for c in cs],['unknown','ambiguous'])
        self.assertTrue(all(c['queue']=='manual_triage' and c['draft'] is None for c in cs))
    def test_drafts_are_static_and_unsent(self):
        a,b=result('What is the item size? PERSON-MARK-01','What sizes do you have? PERSON-MARK-02')['cases']
        self.assertEqual(a['draft'],b['draft'])
        self.assertEqual(a['draft_status'],'UNSENT_REVIEW_REQUIRED')
        self.assertFalse(a['sent'])
    def test_supported_channels_only(self):
        for bad in ([{'channel':'remote-post','message':'hi'}],[{'channel':'web-inbox','message':'hi','approval':True}],
                    [{'channel':'web-inbox','message':' ' }],[{'channel':'web-inbox','message':'x'*4001}],[]):
            with self.assertRaises(ValueError):m03.review(bad)
    def test_no_form_or_script(self):
        h=m03.render(result('What is the material?'))
        for x in ('<script','<form','<button','<input','http://','https://'):
            self.assertNotIn(x,h)
        self.assertIn("form-action 'none'",h)
    def test_cli_outputs_match_private_demo(self):
        for mode in ('json','html'):
            b=subprocess.check_output([sys.executable,str(ROOT/'m03.py'),str(INBOX),'--format',mode])
            self.assertEqual(b,(ROOT/'demo'/f'review.{mode}').read_bytes())
    def test_schema_failure_does_not_echo_input(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.json'
            p.write_text('[{"private-test-flag":"not-allowed"}]')
            r=subprocess.run([sys.executable,str(ROOT/'m03.py'),str(p)],capture_output=True)
            self.assertEqual(r.returncode,2)
            self.assertNotIn(b'private-test-flag',r.stderr+r.stdout)
if __name__=='__main__':unittest.main()
