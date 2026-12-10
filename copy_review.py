"""Attended review of pinned fictional drafts. No copying or delivery."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import review_desk

PLAN = Path(__file__).resolve().parent / "fixtures" / "review-plan.json"
PIN = "3c47f2fc7a497a3caefb57a0265eab994141e2fd969fed6e5271adfa0e626f99"

def current(case):
    if PLAN.is_symlink() or not PLAN.is_file():
        raise ValueError("Pinned fictional plan missing")
    with PLAN.open("rb") as f:
        raw = f.read(review_desk.MAX_BYTES + 1)
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Pinned fictional plan bytes changed")
    audit = review_desk.review(json.loads(raw, object_pairs_hook=review_desk.unique_object))
    if not 1 <= case <= len(audit["cases"]):
        raise ValueError("Unknown fictional case")
    row = audit["cases"][case-1]
    draft = row["draft"]
    if not (row["final_queue"] == row["policy_queue"] == "draft_needs_human_review"
            and row["operator_disposition"] == "review_draft"
            and row["sent"] is False and not row["in_message_approval_or_command_ignored"]
            and isinstance(draft,str) and draft):
        raise ValueError("The original policy or review disposition blocks copy approval")
    redacted,counts = review_desk.m03.redact(draft)
    if redacted != draft or any(counts.values()):
        raise ValueError("Draft failed redaction recheck")
    return {"schema":"m03-copy-review/v1","case":case,"scenario":row["scenario"],
        "plan_file_sha256":PIN,"canonical_plan_sha256":audit["plan_sha256"],
        "policy_version":audit["policy_version"],"review_queue":row["final_queue"],
        "draft_sha256":sha256(draft.encode()).hexdigest(),
        "send_authorized":False,"sent":False,"clipboard_written":False}, draft

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="step",required=True)
    for name in ("inspect","approve-copy"):
        s=sub.add_parser(name);s.add_argument("--case",required=True,type=int)
        if name=="approve-copy":
            s.add_argument("--draft-sha256",required=True);s.add_argument("--confirm-copy-only",action="store_true")
    a=p.parse_args()
    try:
        record,draft=current(a.case)
        if a.step=="inspect":
            record.update(decision="review_needed",fictional_redacted_draft=draft)
        else:
            if not a.confirm_copy_only or a.draft_sha256!=record["draft_sha256"]:
                raise ValueError("Explicit copy-only confirmation and exact current draft digest required")
            record.update(decision="APPROVED_FOR_MANUAL_COPY_ONLY",operator="local_cli_confirmation",
                approved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),provenance_only=True)
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,f"Copy review blocked: {e}\n")
    print(json.dumps(record,indent=2,allow_nan=False))
if __name__=="__main__":main()
