import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
PLAN=ROOT/'fixtures/typed-fictional-inbox.json'

class TypedIntake(unittest.TestCase):
    def cli(self,*args,rc=0):
        p=subprocess.run([sys.executable,'-B','typed_inbox.py',*map(str,args)],cwd=ROOT,capture_output=True,timeout=10)
        self.assertEqual(p.returncode,rc,p.stderr)
        if rc:
            self.assertEqual(p.stdout,b'')
            return p.stderr
        self.assertEqual(p.stderr,b'')
        return json.loads(p.stdout)

    def test_real_operator_cases(self):
        report=self.cli('review',PLAN)
        self.assertEqual(report['queue_counts'],{'draft_needs_human_review':1,'human_escalation':2,'manual_triage':1,'operator_withheld':1})
        a,b,c,d,e=report['cases']
        self.assertEqual((b['intent'],b['priority']),('fraud','urgent'))
        self.assertEqual((d['intent'],e['intent']),('ambiguous','policy_bypass'))
        self.assertEqual(a['recognized_identifier_counts'],{'email':1,'marked_name':1})
        self.assertIs(c['copy_review_eligible'],False)
        self.assertNotIn('fictional_redacted_draft',a)
        inspected=self.cli('inspect',PLAN,'--case',1)
        self.assertFalse(inspected['approved_for_manual_copy'])
        self.assertIn('product details',inspected['fictional_redacted_draft'])
        def confirm(plan,case,flag,rc=0):
            return self.cli('approve-copy',plan,'--case',case,'--review-sha256',inspected['review_sha256'],*flag,rc=rc)
        self.assertIn(b'explicit copy-only',confirm(PLAN,1,[],rc=2))
        self.assertIn(b'not eligible',confirm(PLAN,3,['--confirm-copy-only'],rc=2))
        approved=confirm(PLAN,1,['--confirm-copy-only'])
        self.assertTrue(approved['approved_for_manual_copy'])
        self.assertEqual(approved['decision'],'APPROVED_FOR_MANUAL_COPY_ONLY')
        self.assertNotIn('fictional_redacted_draft',approved)
        for key in ('sent','send_authorized','clipboard_written','model_used','message_text_retained'):
            self.assertFalse(approved[key])
        for o in (report,inspected,approved):
            for raw_marker in ('sample-contact@fiction.example','Sample Fiction','ORD-451702','202-555-0138'):
                self.assertNotIn(raw_marker,json.dumps(o))
        with tempfile.TemporaryDirectory() as tmp:
            q=Path(tmp)/'alternate.json'
            data=json.loads(PLAN.read_bytes())
            data['cases'][0]['markers'].reverse()
            q.write_text(json.dumps(data))
            self.assertEqual(self.cli('inspect',q,'--case',1)['review_sha256'],inspected['review_sha256'])
            data['cases'][1]['disposition']='hold'
            q.write_text(json.dumps(data))
            self.assertIn(b'exact current review digest',confirm(q,1,['--confirm-copy-only'],rc=2))
            data['cases'][0]['text']='DO_NOT_ECHO_FICTIONAL_TEXT'
            q.write_text(json.dumps(data))
            err=self.cli('review',q,rc=2)
            self.assertNotIn(b'DO_NOT_ECHO_FICTIONAL_TEXT',err)
            q.write_text('{"schema":"x","schema":"x","cases":[]}')
            self.assertIn(b'duplicate JSON field',self.cli('review',q,rc=2))
