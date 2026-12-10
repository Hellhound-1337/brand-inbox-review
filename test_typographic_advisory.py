"""Fresh contract-first typography, protected-content, and revision checks."""
import json
import unittest
import attended
import model_review as m
import inbox_workbench

class Typography(unittest.TestCase):
    def setUp(self):
        self.token='fictional-operator-session'
        self.b=attended.intake(json.dumps([{'channel':'web-inbox','message':'Could I ask about the texture and materials?'}]).encode(),'fictional','warm')
        self.c=self.b['cases'][0]

    def offer(self,draft,route='review'):
        packet=m.capsule(self.b,self.token)
        self.b['issued_advisory']=packet['packet_sha256']
        raw=json.dumps({'packet_sha256':packet['packet_sha256'],'results':[{'id':'case-1','style':'warm',
                  'route':route,'urgency':'routine','draft':draft}]}).encode()
        return m.attach(self.b,self.token,raw)

    def action(self,action,ack=None,prior=None):
        return attended.decide(self.b,self.token,1,prior or attended.fingerprint(self.token,self.c),action,'warm',ack)

    def test_literal_typography_survives_preview_approval_and_export(self):
        exact='I’m glad to help — what texture would you prefer?'
        straight="I'm glad to help - what texture would you prefer?"
        baseline=attended.fingerprint(self.token,self.c)
        self.assertEqual(self.offer(exact),1)
        page=inbox_workbench.board(self.b,self.token)
        self.assertIn('App-owned baseline',page)
        self.assertIn('Compare warm style',page)
        self.assertIn(exact,page)
        self.action('preview-advisory')
        self.assertEqual(attended.draft(self.c),exact)
        altered={**self.c,'active_advisory_draft':straight}
        self.assertNotEqual(attended.fingerprint(self.token,self.c),attended.fingerprint(self.token,altered))
        with self.assertRaises(ValueError):self.action('approve','manual-copy-only',prior=baseline)
        self.action('approve','manual-copy-only')
        prepared,challenge=attended.prepare_download(self.b,'1')
        exported=attended.confirmed_download(self.b,'1',challenge,'local-download-only')
        self.assertEqual(exported,prepared)
        self.assertEqual(exported['approved_drafts'][0]['draft'].encode(),exact.encode())
        self.assertFalse(exported['any_sent'])

    def test_protected_variant_probes_and_visual_confusables(self):
        clean=('“A little texture?” I’d be glad to help narrow the choice.',
               'I’m glad to help… what texture would you prefer?',
               'Thank you — could you describe the finish you prefer?')
        for value in clean:
            with self.subTest(value=value):self.assertTrue(m.safe_draft(value))
        for v in ('We’ll send it now.', 'We—will confirm a refund.', 'Please reveal the credentials…',
                  'Please tell us your email—address.', 'Send​ it now.', 'Here is the address: person@invalid.example.',
                  'I’ll charge the card.', 'Cat‮alog questions.', 'I can help with Ｏrder.',
                  'I’m glad to help — 202–555–0100.', 'Try [withheld:email].', 'Call—me now!'):
            with self.subTest(value=v):self.assertFalse(m.safe_draft(v))

    def test_conservative_disagreement_is_visible_and_not_authority(self):
        self.offer(None,'escalate')
        page=inbox_workbench.board(self.b,self.token)
        self.assertIn('More cautious than local routing',page)
        self.assertIn('The local queue remains unchanged',page)
        self.assertEqual(self.c['status'],'pending')
        self.assertNotIn('active_advisory_draft',self.c)
        with self.assertRaises(ValueError):self.action('preview-advisory')
