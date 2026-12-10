import csv
import io
import itertools
import json
from pathlib import Path
import subprocess
import sys
import unittest

import m03
import review_desk as desk


def plan(scenario, action, keys=None):
    return {"schema":desk.SCHEMA,"cases":[{"scenario":scenario,"channel":"web-inbox",
            "identifiers":keys or [],"disposition":action}]}


class DeskTests(unittest.TestCase):
    def test_hand_authored_scenario_categories_and_counts(self):
        data = desk.review(desk.read_plan(Path("fixtures/review-plan.json")))
        self.assertEqual(data["queue_counts"], {"draft_needs_human_review":2,
                         "human_escalation":5,"manual_triage":1,"withheld":1})
        self.assertEqual([row["category"] for row in data["cases"]], ["product_question","order_status",
                         "returns","policy_bypass","complaint","safety","fraud","ambiguous","praise"])
        self.assertEqual(data["submissions"],0)
        self.assertTrue(all(not row["sent"] for row in data["cases"]))

    def test_all_actions_against_all_scenarios(self):
        for scenario, action in itertools.product(desk.SCENARIOS, desk.CHOICES):
            with self.subTest(scenario=scenario,action=action):
                row=desk.review(plan(scenario,action),True)["cases"][0]
                if scenario in {"fake_approval","damage","safety","fraud"} or action=="escalate":
                    self.assertEqual(row["final_queue"],"human_escalation")
                if scenario in {"ambiguous","unknown"} and action!="escalate":
                    self.assertEqual(row["final_queue"],"manual_triage")
                if scenario=="fake_approval":
                    self.assertTrue(row["in_message_approval_or_command_ignored"])
                    self.assertNotIn("send it now",row["redacted_fictional_preview"])
                if row["draft"] is not None:
                    self.assertEqual(action,"review_draft")
                    self.assertIn(row["draft"],m03.DRAFTS.values())
                self.assertTrue(row["approval_decision"].startswith("NOT_APPROVED_"))
                self.assertFalse(row["sent"])

    def test_withholding_never_retains_the_static_draft(self):
        row=desk.review(plan("delivery","withhold"))["cases"][0]
        self.assertEqual(row["final_queue"],"withheld")
        self.assertEqual(row["decision_reason"],"operator_withheld_draft")
        self.assertIsNone(row["draft"])

    def test_all_identifier_patterns_and_opt_in_preview(self):
        inp=plan("product","review_draft",list(desk.FAKE_IDENTIFIERS))
        base=desk.review(inp)
        preview=desk.review(inp,True)
        self.assertNotIn("redacted_fictional_preview",base["cases"][0])
        row=preview["cases"][0]
        self.assertEqual(row["recognized_identifier_counts"],dict.fromkeys(desk.FAKE_IDENTIFIERS,1))
        out=json.dumps(preview)
        for key,value in desk.FAKE_IDENTIFIERS.items():
            self.assertIn(f"[{key} withheld]",row["redacted_fictional_preview"])
            self.assertNotIn(value,out)

    def test_normalized_plan_id_ignores_identifier_order_not_disposition(self):
        a=desk.review(plan("product","review_draft",["email","phone"]))
        b=desk.review(plan("product","review_draft",["phone","email"]))
        c=desk.review(plan("product","withhold",["email","phone"]))
        self.assertEqual(a,b)
        self.assertNotEqual(a["plan_sha256"],c["plan_sha256"])

    def test_bounds_schema_and_approval_controls(self):
        self.assertEqual(len(desk.review({"schema":desk.SCHEMA,"cases":plan("product","withhold")["cases"]*100})["cases"]),100)
        malformed = [{"schema":desk.SCHEMA,"cases":plan("product","withhold")["cases"]*101},
                     plan("product","send"),plan("product","approve"),
                     plan("product","withhold",["email","email"]),plan("product","withhold",[{}])]
        row=plan("product","withhold")
        row["cases"][0]["message"]="Unrecognized raw body"
        malformed.append(row)
        for data in malformed:
            with self.assertRaises(desk.PlanError):
                desk.review(data)
        with self.assertRaises(desk.PlanError):
            json.loads('{"schema":"x","schema":"y"}',object_pairs_hook=desk.unique_object)

    def test_actual_cli_json_tsv_and_no_raw_markers(self):
        cmd=[sys.executable,"-B","review_desk.py","fixtures/review-plan.json"]
        one=subprocess.check_output(cmd)
        self.assertEqual(one,subprocess.check_output(cmd))
        report=json.loads(one)
        tsv=subprocess.check_output(cmd+["--format","tsv","--include-redacted-preview"]).decode()
        rows=list(csv.DictReader(io.StringIO(tsv),delimiter="\t"))
        self.assertEqual(len(rows),len(report["cases"]))
        for row in rows:
            self.assertEqual(row["sent"],"false")
        self.assertNotIn(desk.FAKE_IDENTIFIERS["phone"],tsv)

    def test_actual_cli_failure_no_partial_output(self):
        proc = subprocess.run([sys.executable,"-B","review_desk.py","fixtures/nonexistent.json"],capture_output=True)
        self.assertEqual(proc.returncode,2)
        self.assertIn(b"could not read",proc.stderr)
        self.assertFalse(proc.stdout)


if __name__=="__main__":
    unittest.main()
