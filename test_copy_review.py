from pathlib import Path
from hashlib import sha256
import json, subprocess, sys, unittest
ROOT=Path(__file__).resolve().parent
class CopyReview(unittest.TestCase):
 def cli(self,*args,rc=0):
    p=subprocess.run([sys.executable,"-B","copy_review.py",*map(str,args)],cwd=ROOT,capture_output=True,text=True,timeout=10)
    self.assertEqual(p.returncode,rc,p.stderr)
    if rc:self.assertEqual(p.stdout,"");return
    return json.loads(p.stdout)
 def test_copy_provenance_not_delivery(self):
    p=ROOT/"fixtures/review-plan.json";before=p.read_bytes()
    q=self.cli("inspect","--case",1);self.assertEqual(q["decision"],"review_needed")
    self.assertEqual(q["draft_sha256"],sha256(q["fictional_redacted_draft"].encode()).hexdigest())
    a=self.cli("approve-copy","--case",1,"--draft-sha256",q["draft_sha256"],"--confirm-copy-only")
    self.assertEqual(a["decision"],"APPROVED_FOR_MANUAL_COPY_ONLY")
    self.assertFalse(a["sent"] or a["send_authorized"] or a["clipboard_written"])
    self.assertNotIn("fictional_redacted_draft",a)
    self.assertEqual(a["draft_sha256"],q["draft_sha256"]);self.assertEqual(before,p.read_bytes())
 def test_refusals(self):
    q=self.cli("inspect","--case",1)
    self.cli("approve-copy","--case",1,"--draft-sha256",q["draft_sha256"],rc=2)
    self.cli("approve-copy","--case",1,"--draft-sha256","0"*64,"--confirm-copy-only",rc=2)
    for k in (2,3,4,6,7,999):
      self.cli("approve-copy","--case",k,"--draft-sha256",q["draft_sha256"],"--confirm-copy-only",rc=2)
    self.cli("send","--case",1,rc=2)
