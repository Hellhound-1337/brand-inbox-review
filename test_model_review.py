import json
import unittest
import attended
import model_review as m

def new():
    rows=[{'channel':'web-inbox','message':'What are the dimensions? Call 202-555-0114.'},
          {'channel':'web-inbox','message':'I saw smoke and this is unsafe.'}]
    return attended.intake(json.dumps(rows).encode(),'fictional','brief')

def issue(batch,token):
    p=m.capsule(batch,token)
    batch['issued_advisory']=p['packet_sha256']
    return p

def row(id='case-1',draft='Which product is this for so we can check its dimensions?'):
    return {'id':id,'route':'review','urgency':'routine','style':'brief','draft':draft}

def attach(batch,token,packet,rows):
    return m.attach(batch,token,json.dumps({'packet_sha256':packet['packet_sha256'],'results':rows}).encode())

class ModelReview(unittest.TestCase):
    def test_advice_does_not_change_authority_or_approve_a_candidate(self):
        b=new();token='operator-secret-batch-token'
        packet=issue(b,token)
        self.assertNotIn('202-555',json.dumps(packet))
        self.assertNotIn(token,json.dumps(packet))
        self.assertNotIn('I saw smoke',json.dumps(packet))
        c,held=b['cases'];prior=attended.fingerprint(token,c)
        baseline=attended.draft(c)
        self.assertEqual(attach(b,token,packet,[row(),row('case-2')]),2)
        self.assertEqual(c['status'],'pending')
        self.assertEqual(attended.draft(c),baseline)
        self.assertEqual(attended.fingerprint(token,c),prior)
        self.assertEqual(held['priority'],'urgent')
        self.assertIsNone(held['operator_advisory']['draft'])
        with self.assertRaises(ValueError):attended.approved_export(b)
        attended.decide(b,token,1,prior,'preview-advisory','brief',None)
        self.assertNotEqual(attended.draft(c),baseline)
        with self.assertRaises(ValueError):attended.decide(b,token,1,prior,'approve','brief','manual-copy-only')
        exact=attended.fingerprint(token,c)
        with self.assertRaises(ValueError):attended.decide(b,token,1,exact,'approve','brief',None)
        attended.decide(b,token,1,exact,'approve','brief','manual-copy-only')
        approved=attended.approved_export(b)
        self.assertTrue(approved['approved_drafts'][0]['advisory_packet_sha256'])
        self.assertFalse(approved['any_sent'])
        attended.decide(b,token,1,attended.fingerprint(token,c),'withhold','brief',None)
        self.assertNotIn('operator_advisory',c)
        with self.assertRaises(ValueError):attended.approved_export(b)

    def test_bad_import_is_atomic_and_stale_nontransferable(self):
        b=new();other=new();t='alpha';o='beta'
        packet=issue(b,t);issue(other,o)
        for variant in (row('case-2','I will send details right now.'),row('case-2','Call 202-555-0114.'),
                        {**row('case-2'),'action':'send'},{**row('case-2'),'route':'approve'}):
            with self.assertRaises(ValueError):attach(b,t,packet,[row(),variant])
            self.assertFalse(any('operator_advisory' in c for c in b['cases']))
        with self.assertRaises(ValueError):attach(other,o,packet,[row()])
        c=b['cases'][0]
        attended.decide(b,t,1,attended.fingerprint(t,c),'style','warm',None)
        with self.assertRaises(ValueError):attach(b,t,packet,[row()])

    def test_operator_refusal_or_lexical_nonconformance_never_provides_candidate(self):
        self.assertFalse(m.safe_draft('Our team has refunded you.'))
        self.assertFalse(m.safe_draft('We will get back to you.'))
        self.assertFalse(m.safe_draft('Which model can we help you check? [ORDER]'))
        self.assertTrue(m.safe_draft('Thanks for your patience. I’m glad to help.'))
        self.assertFalse(m.safe_draft('Please tell us your order number.'))
        self.assertTrue(m.safe_draft('Which product is the carton for so we can check its dimensions?'))
