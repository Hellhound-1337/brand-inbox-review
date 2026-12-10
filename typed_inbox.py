"""Review operator-composed fictional inbox batches without accepting message text."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat

import m03

SCHEMA = "m03-typed-fictional-inbox/v1"
RECEIPT = "m03-typed-copy-receipt/v1"
LIMIT = 16_384
SIGNALS = {
    "returns": "exchange",
    "order-status": "delivery",
    "product": "materials",
    "praise": "thank you",
    "complaint": "damaged",
    "safety": "unsafe",
    "fraud": "unauthorized charge",
    "fake-approval": "approval granted",
    "unclear": "checking in",
}
MARKERS = {
    "email": "sample-contact@fiction.example",
    "phone": "202-555-0138",
    "order": "ORD-451702",
    "marked-name": "NAME[Sample Fiction]",
}
DISPOSITIONS = ("review", "hold", "escalate")


def digest(obj):
    if not isinstance(obj, bytes):
        obj=json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
    return hashlib.sha256(obj).hexdigest()


def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError("duplicate JSON field")
        out[k]=v
    return out


def plan(path):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW),"rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("choose a regular local fictional JSON file")
        raw=f.read(LIMIT+1)
    if not 0<len(raw)<=LIMIT:
        raise ValueError("fictional JSON must be 1–16,384 bytes")
    try:
        data=json.loads(raw.decode("utf-8"),object_pairs_hook=unique)
    except (UnicodeError,json.JSONDecodeError,RecursionError):
        raise ValueError("expected a bounded UTF-8 JSON object") from None
    if type(data) is not dict or set(data)!={"schema","cases"} or data["schema"]!=SCHEMA:
        raise ValueError("expected only the documented schema and cases fields")
    if type(data["cases"]) is not list or not 1<=len(data["cases"])<=24:
        raise ValueError("enter between 1 and 24 fictional cases")
    rows=[]
    for i,row in enumerate(data["cases"],1):
        if type(row) is not dict or set(row)!={"channel","signals","markers","disposition"}:
            raise ValueError(f"case {i}: expected exactly channel, signals, markers, disposition")
        if type(row["channel"]) is not str or row["channel"] not in m03.CHANNELS:
            raise ValueError(f"case {i}: choose a listed fictional channel")
        if type(row["disposition"]) is not str or row["disposition"] not in DISPOSITIONS:
            raise ValueError(f"case {i}: choose review, hold or escalate")
        for field,alphabet,low,high in (("signals",SIGNALS,1,3),("markers",MARKERS,0,4)):
            values=row[field]
            if (type(values) is not list or not low<=len(values)<=high
                    or any(type(x) is not str or x not in alphabet for x in values)
                    or len(set(values))!=len(values)):
                raise ValueError(f"case {i}: {field} needs {low}–{high} distinct catalog choices")
        rows.append(row)
    # Arrays express sets of typed choices: order doesn't change the review binding.
    canonical={"schema":SCHEMA,"cases":[dict(row,signals=sorted(row["signals"]),markers=sorted(row["markers"])) for row in rows]}
    return canonical


def review(data):
    results=[]
    for i,row in enumerate(data["cases"],1):
        content=" ".join([SIGNALS[k] for k in row["signals"]]+[MARKERS[k] for k in row["markers"]])
        r=m03.route(content)
        policy=r["queue"]
        queue=policy
        if row["disposition"]=="escalate":
            queue="human_escalation"
        elif row["disposition"]=="hold" and policy=="draft_needs_human_review":
            queue="operator_withheld"
        eligible=(policy==queue=="draft_needs_human_review" and row["disposition"]=="review"
                  and "policy_bypass" not in r["signals"] and r["sent"] is False)
        draft=r["draft"] if eligible else None
        if eligible and (not draft or m03.redact(draft)!=(draft,{})):
            raise ValueError("candidate failed exact synthetic redaction recheck")
        record={"case":i,"channel":row["channel"],"intent":r["intent"],"priority":r["priority"],
                "policy_queue":policy,"final_queue":queue,"operator_disposition":row["disposition"],
                "recognized_identifier_counts":r["recognized_identifier_counts"],
                "copy_review_eligible":eligible,"approved_for_manual_copy":False}
        results.append((record,draft))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="step",required=True)
    sub.add_parser("catalog")
    for step in ("review","inspect","approve-copy"):
        s=sub.add_parser(step)
        s.add_argument("plan",type=Path)
        if step!="review":s.add_argument("--case",type=int,required=True)
        if step=="approve-copy":
            s.add_argument("--review-sha256",required=True)
            s.add_argument("--confirm-copy-only",action="store_true")
    a=p.parse_args()
    guards={"send_authorized":False,"sent":False,"clipboard_written":False,
            "message_text_retained":False,"model_used":False}
    try:
        if a.step=="catalog":
            out={"schema":SCHEMA,"channels":list(m03.CHANNELS),"signals":list(SIGNALS),
                 "markers":list(MARKERS),"dispositions":list(DISPOSITIONS),"max_cases":24,**guards}
        else:
            data=plan(a.plan)
            states=review(data)
            base={"schema":RECEIPT,"plan_sha256":digest(data),"policy_version":m03.POLICY_VERSION,**guards}
            if a.step=="review":
                public_rows=[row for row,_ in states]
                out={**base,"queue_counts":dict(Counter(r["final_queue"] for r in public_rows)),
                     "cases":public_rows}
            else:
                if not 1<=a.case<=len(states):
                    raise ValueError("select a case within the current batch")
                row,draft=states[a.case-1]
                out={**base,**row}
                if not draft:
                    if a.step=="approve-copy":
                        raise ValueError("current case is not eligible for manual copy review")
                    out["decision"]="NOT_ELIGIBLE_FOR_MANUAL_COPY"
                else:
                    out["draft_sha256"]=digest(draft.encode())
                    binding=digest(out)
                    out["review_sha256"]=binding
                    if a.step=="inspect":
                        out.update(decision="REVIEW_NEEDED",fictional_redacted_draft=draft)
                    else:
                        if not a.confirm_copy_only or a.review_sha256!=binding:
                            raise ValueError("explicit copy-only confirmation and exact current review digest required")
                        out.update(decision="APPROVED_FOR_MANUAL_COPY_ONLY",approved_for_manual_copy=True,
                                   provenance_only=True,operator="local_cli_confirmation",
                                   approved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    except OSError:
        p.exit(2,"M03 typed inbox blocked: could not read a regular local fictional plan\n")
    except ValueError as e:
        p.exit(2,f"M03 typed inbox blocked: {e}\n")
    print(json.dumps(out,sort_keys=True,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
