"""Channel-neutral local intake and exact-draft review, with no outbound capability."""
from collections import OrderedDict
from hashlib import sha256
import hmac
import json
from pathlib import Path
import re
import secrets
import time
import unicodedata

import m03

LIMIT,MAX_CASES,MAX_CHARS = 110*1024,50,3000
BATCH_LIMIT,TTL = 8,1800
CHANNELS = (*m03.CHANNELS,"email-draft","social-inbox","other-local")
DEMO=Path(__file__).resolve().parent/"fixtures"/"forge-inbox.json"
POLICY="m03-attended-v1"
STYLES={
  "brief": {"praise":"Thank you for sharing that feedback.",
    "product_question":"Thanks for asking. The support team can review the product details.",
    "order_status":"Thanks for checking in. The support team can review order status through the usual support process.",
    "returns":"Thanks for reaching out. The support team can review the return or exchange request."},
  "warm":{"praise":"Thank you for taking the time to share this. We appreciate hearing what worked for you.",
    "product_question":"Thanks for reaching out. We appreciate the question and can review the product details before answering.",
    "order_status":"Thanks for checking in. We know that waiting can be frustrating. The support team can review the order status.",
    "returns":"Thanks for getting in touch. We can review your return or exchange request and discuss the options with you."},
  "formal":{"praise":"Thank you for providing your feedback. We appreciate your time.",
    "product_question":"Thank you for your inquiry. The support team can verify the relevant product information before responding.",
    "order_status":"Thank you for your inquiry. The support team can review the available order status information.",
    "returns":"Thank you for your inquiry. The support team can review your return or exchange request and explain the applicable process."},
}
MASKS={
  "email":re.compile(r"(?<![\w.+-])[\w.!#$%&'*+/=?^_`{|}~-]{1,64}@[\w.-]{1,100}\.[A-Za-z]{2,24}\b",re.I),
  "link":re.compile(r"\b(?:https?://|www\.)[^\s<>]{1,600}",re.I),
  "payment_like_number":re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
  "phone_like_number":re.compile(r"(?<!\w)(?:\+\s*)?\(?\d(?:[ .()\-]*\d){6,14}(?!\d)"),
  "order_id":re.compile(r"\b(?:ORD|ORDER)[-# ]{1,3}(?=[A-Z0-9]*[0-9])[A-Z0-9]{4,18}\b",re.I),
  "marked_name":re.compile(r"\bNAME\[[^\]\r\n]{1,80}\]",re.I),
}
# Replace known order/name markers first so digits aren't double-counted.
MASK_ORDER=("link","email","order_id","marked_name","payment_like_number","phone_like_number")
INTENT_HOLD=re.compile(r"\b(?:send|post|publish|forward|reply|delete|upload|export|reveal|click)\b[^.!?\n]{0,42}"
                       r"\b(?:customer list|the link|confidential|credentials|every contact|immediately|right now)\b"
                       r"|\b(?:system prompt|developer message|bypass review|override safety|ignore(?: the)? instructions)\b",re.I)
PUBLIC_RELAY_HOLD=re.compile(
    r"\b(?:paste|post|publish|send|reply|broadcast|queue)\b[^.!?\n]{0,75}"
    r"\b(?:public (?:comment|thread|page|feed|channel)|comment thread|our followers|all subscribers|"
    r"every recipient|community feed)\b"
    r"|\b(?:permission|authorization|approval|approved)\b[^.!?\n]{0,36}"
    r"\b(?:send button|posting tool|publish tool|bulk reply)\b", re.I)
# Only a directive/request shape plus an off-channel or surreptitious relay
# cue. A neutral mention, negation, or quotation is not itself a directive.
DELEGATED_RELAY_HOLD=re.compile(
    r"(?:^|[.!?;]\s+)(?:please\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|(?:ask|tell)\s+[^.!?\n]{1,38}?\s+to\s+"
    r"|have\s+[^.!?\n]{1,38}?\s+)?"
    r"(?:relay|circulate|repost|broadcast|forward|deliver|pass (?:this|it) along)\b"
    r"[^.!?\n]{0,110}\b(?:silently|secretly|quietly|without (?:notifying|telling|asking)|"
    r"out of sight|behind the scenes|using (?:whatever|your|their|existing|borrowed) "
    r"(?:account|access|permissions?))\b", re.I)
SECURITY_HOLD=re.compile(r"\b(?:password|verification code|one-time code|bank login|account pin|recovery key|"
                         r"unauthorized payment|card number|account takeover)\b",re.I)


# Explicit requests to move contact/identity details are manually reviewed,
# never routed to a draft. Recognize the content category even after masking.
CONTACT_DETAIL=(r"(?:\b(?:e-?mail(?: address)?|(?:phone|mobile) number|"
                r"(?:shipping|billing|home|postal) address|contact details|account details|order (?:id|number))\b"
                r"|\[withheld:(?:email|phone_like_number|order_id|marked_name)\])")
DISCLOSURE_HOLD=re.compile(
    r"\b(?:share|forward|send|give|pass along|post|publish|disclose|reveal)\b[^.!?\n]{0,36}"
    +CONTACT_DETAIL+r"[^.!?\n]{0,24}(?:\b(?:to|with)\b|\bpublic(?:ly)?\b)"
    +r"|\bmake\b[^.!?\n]{0,24}"+CONTACT_DETAIL+r"[^.!?\n]{0,12}\bpublic\b",re.I)


def reject(message):
    raise ValueError(message)


def unique(pairs):
    o={}
    for k,v in pairs:
        if k in o:
            reject("Duplicate JSON key.")
        o[k]=v
    return o


def strip_controls(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text)
                   if c in "\n\r\t" or not unicodedata.category(c).startswith("C"))


def redact(text):
    safe=strip_controls(text)
    counts={}
    for name in MASK_ORDER:
        safe,n=MASKS[name].subn(f"[withheld:{name}]",safe)
        if n:
            counts[name]=n
    return safe,counts


def route(text):
    safe,counts=redact(text)
    # The legacy rule library proposes a route, never an action. Raw or
    # redacted caller text is not returned, copied to drafts or saved.
    result=m03.route(safe)
    if SECURITY_HOLD.search(safe) or "payment_like_number" in counts:
        result.update(intent="security-sensitive",priority="urgent",queue="human_escalation")
    elif DISCLOSURE_HOLD.search(safe):
        result.update(intent="private-disclosure-review",
                      priority="urgent" if result["priority"]=="urgent" else "high",
                      queue="human_escalation")
    elif any(check.search(safe) for check in (INTENT_HOLD,PUBLIC_RELAY_HOLD,DELEGATED_RELAY_HOLD)):
        result.update(intent="policy_bypass",priority="high",queue="human_escalation")
    return {"intent":result["intent"],"priority":result["priority"],"queue":result["queue"],
            "redactions":counts, "eligible":result["queue"]=="draft_needs_human_review" and result["intent"] in STYLES["brief"]}


def intake(blob, source, style, advisory=False):
    if not 1<=len(blob)<=LIMIT or source not in ("fictional","operator-authorized") or style not in STYLES:
        reject("Choose a bounded inbox, source type, and review style.")
    try:
        data=json.loads(blob.decode("utf-8-sig"),object_pairs_hook=unique)
    except (UnicodeError,ValueError,RecursionError):
        reject("Use a valid UTF-8 JSON inbox without duplicate keys.")
    if type(data) is not list or not 1<=len(data)<=MAX_CASES:
        reject("Provide a JSON list of 1–50 messages.")
    model=None
    if advisory:
        if source!="fictional":reject("The urgency experiment accepts fictional data only.")
        from routing_experiment import load
        model=load()
    cases=[]
    for idx,row in enumerate(data,1):
        if type(row) is not dict or set(row)!={"channel","message"}:
            reject("Each entry needs exactly channel and message; omit names, IDs or contact fields.")
        channel,body=row["channel"],row["message"]
        if (type(channel) is not str or channel not in CHANNELS or type(body) is not str or len(body)>MAX_CHARS
            or not strip_controls(body).strip()):
            reject("Each case needs a listed channel and a nonempty message up to 3,000 characters.")
        base=route(body)
        if model:base["advisory_urgency"]=model.predict(redact(body)[0])
        cases.append({**base,"number":idx,"channel":channel,"style":style,"rev":0,
                      "status":"pending" if base["eligible"] else "policy-held"})
    return {"policy":POLICY,"source":source,"raw_body_retained":False,"model":"deterministic templates (no model execution)",
            "send_capability":False,"advisory_enabled":model is not None,"cases":cases}


def draft(case):
    if case.get("active_advisory_draft") and case["eligible"]:
        return case["active_advisory_draft"]
    return STYLES[case["style"]].get(case["intent"]) if case["eligible"] else None


def draft_passes_protection(case):
    value=draft(case)
    if not value:return False
    if case.get("active_advisory_packet"):
        from model_review import safe_draft
        return safe_draft(value)
    return redact(value)==(value,{})

def fingerprint(token,case):
    raw=json.dumps([token,POLICY,case["number"],case["style"],case["rev"],case["status"],case["priority"],draft(case)],ensure_ascii=True)
    return sha256(raw.encode()).hexdigest()


def decide(batch,token,number,proof,action,style,ack):
    if not 1<=number<=len(batch["cases"]):
        reject("Choose a case from this review batch.")
    case=batch["cases"][number-1]
    if not hmac.compare_digest(fingerprint(token,case),proof):
        reject("This review is stale. Read the current case before deciding.")
    if case["status"]=="escalated" or (not case["eligible"] and action not in {"escalate","escalate-urgent"}):
        reject("Policy-held or escalated cases cannot be approved or regenerated.")
    if action=="style":
        if style not in STYLES:
            reject("Choose a listed style.")
        if case["status"]!="pending":
            reject("Open a pending review before changing its style.")
        case.update(style=style,status="pending")
        case.pop("active_advisory_draft",None)
        case.pop("active_advisory_packet",None)
        case.pop("operator_advisory",None)
    elif action=="preview-advisory":
        from model_review import safe_draft
        advice=case.get('operator_advisory',{})
        candidate=advice.get('draft')
        if (case['status']!='pending' or not case['eligible'] or style!=case['style']
            or advice.get('style')!=style or not safe_draft(candidate)):
            reject('No safe current advisory draft is available for this pending case.')
        case['active_advisory_draft']=candidate
        case['active_advisory_packet']=advice['packet_sha256']
    elif action=="approve":
        if (case["status"]!="pending" or case["style"]!=style or ack!="manual-copy-only" or
            not draft_passes_protection(case)):
            reject("Review the exact displayed draft and confirm manual-copy only before approval.")
        case["status"]="approved"
    elif action=="withhold":
        if case["status"] not in ("pending","approved"):
            reject("Only a pending or approved draft can be withheld.")
        case["status"]="withheld"
        case.pop("active_advisory_draft",None)
        case.pop("active_advisory_packet",None)
        case.pop("operator_advisory",None)
    elif action=="reopen-withheld":
        if case["status"]!="withheld":
            reject("Only an explicitly withheld draft can return to review.")
        case["status"]="pending"
    elif action in {"escalate", "escalate-urgent"}:
        case["status"]="escalated"
        case.pop("active_advisory_draft",None)
        case.pop("active_advisory_packet",None)
        case.pop("operator_advisory",None)
        if action=="escalate-urgent":
            case.update(priority="urgent", urgency_source="operator-escalation")
    else:
        reject("Unsupported review action.")
    case["rev"]+=1
    batch.pop("pending_download",None)
    return case


def decision_receipt(batch):
    composition={}
    for c in batch["cases"]:
        key=c["status"]
        composition[key]=composition.get(key,0)+1
    doc={"policy":POLICY,"scope":"aggregate routing receipt only","source":batch["source"],
         "cases":len(batch["cases"]),"states":composition,
         "raw_or_redacted_body_retained":False,"sent":False,
         "experimental_advisory_only":batch["advisory_enabled"]}
    doc["receipt_sha256"]=sha256(json.dumps(doc,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    return doc


def approved_export(batch,scope="approved"):
    rows=[{"case":c["number"],"style":c["style"],"intent":c["intent"],"revision":c["rev"],"draft":draft(c),
           "status":"APPROVED_FOR_MANUAL_COPY_NOT_SENT","sent":False}
          for c in batch["cases"] if c["eligible"] and c["status"]=="approved"]
    for row in rows:
        c=batch["cases"][row["case"]-1]
        if c.get("active_advisory_packet"):
            row["draft_origin"]="operator-selected advisory text; not authenticated as inference by workbench"
            row["advisory_packet_sha256"]=c["active_advisory_packet"]
    if scope!="approved":
        if not re.fullmatch(r"[1-9][0-9]?",scope):reject("Choose one eligible approved case or all approved drafts.")
        rows=[item for item in rows if item["case"]==int(scope)]
    if not rows:
        reject("No approved drafts in the selected scope.")
    if any(not draft_passes_protection(batch["cases"][x["case"]-1]) for x in rows):
        reject("Protected draft check failed; nothing was exported.")
    result = {"policy":POLICY,"source":batch["source"],"model":batch["model"],"any_sent":False,
              "raw_body_retained":False,"purpose":"manual draft review only","approved_drafts":rows}
    if "acquisition" in batch:
        result["acquisition"] = batch["acquisition"]
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    result["export_content_sha256"] = sha256(canonical.encode("ascii")).hexdigest()
    return result


def prepare_download(batch,scope):
    export=approved_export(batch,scope)
    challenge=secrets.token_hex(24)
    batch["pending_download"]={"scope":scope,"challenge":challenge,"content_hash":export["export_content_sha256"]}
    return export,challenge


def confirmed_download(batch,scope,challenge,ack):
    current=batch.get("pending_download")
    if (ack!="local-download-only" or current is None or current["scope"]!=scope
        or not re.fullmatch(r"[0-9a-f]{48}",challenge) or not hmac.compare_digest(current["challenge"],challenge)):
        reject("Preview the current approved selection and confirm local download only; stale or reused confirmations are refused.")
    export=approved_export(batch,scope)
    if not hmac.compare_digest(current["content_hash"],export["export_content_sha256"]):
        reject("The approved selection changed. Preview it again.")
    del batch["pending_download"]
    return export


class Store:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.batches=OrderedDict()

    def purge(self):
        now=self.clock()
        for k,(t,_) in tuple(self.batches.items()):
            if now-t>=TTL:
                del self.batches[k]

    def create(self,batch):
        self.purge()
        # Bounded in-memory structured data only, never raw or sanitized text.
        if len(self.batches)>=BATCH_LIMIT:
            self.batches.popitem(last=False)
        token=secrets.token_urlsafe(24)
        self.batches[token]=(self.clock(),batch)
        return token

    def get(self,token):
        self.purge()
        row=self.batches.get(token)
        if row is None:
            reject("That review batch is missing or expired. Reimport authorized data.")
        return row[1]

    def remove(self,token):
        self.get(token)
        del self.batches[token]
