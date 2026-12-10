"""M03 loopback-only inbox workbench. No send endpoint, connectors or network calls."""
import argparse
from collections import Counter
from html import escape
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
from pathlib import Path
import re
from urllib.parse import parse_qs

import attended
import inbox_acquisition
import m03
import model_review
import routing_experiment

FIELDS={
 "/intake":{"mode","data","source","style","authorized"},
 "/case":{"batch","case","receipt","style","action"},
 "/queue":{"batch","filter"},
 "/prepare-export":{"batch","scope"},
 "/export":{"batch","scope","challenge","confirm"},
 "/clear":{"batch"},
 "/receipt":{"batch"},
 "/advisory-packet":{"batch"},
 "/advisory-import":{"batch","result","ack"},
}
CSP="default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
ROOT=Path(__file__).resolve().parent
SCRIPT=b"""'use strict';
const pick=document.querySelector('#pick'), data=document.querySelector('#data'), mode=document.querySelector('#mode');
const status=document.querySelector('#file-status');
pick.hidden=false;
pick.addEventListener('change', async () => {
  const file=pick.files[0]; if(!file)return;
  mode.value=file.name.toLowerCase().endsWith('.csv') ? 'mapped-csv' : 'upload'; data.value='';
  if(file.size>112640){status.textContent='File exceeds the 110 KiB cap.';return;}
  try {
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(pick.files[0]===file){data.value=text;status.textContent='File ready for local review.';}
  } catch(_){status.textContent='Choose a UTF-8 file.';}
});"""
CSS="""
*{box-sizing:border-box}body{max-width:76rem;margin:auto;padding:clamp(.85rem,4vw,2rem);background:#f1f6f7;color:#1b3336;font:1rem/1.52 system-ui}
header,section,form.shell{background:#fff;border:1px solid #a6bfbb;padding:clamp(.8rem,3vw,1.6rem);border-radius:.85rem;margin-bottom:1rem}
header{color:#fff;background:#143b3b}header a{color:#c0f5dd}h1,h2,h3,p{margin:.3rem 0 .68rem;overflow-wrap:anywhere}
h1{font-size:clamp(1.65rem,4vw,2.75rem);line-height:1.15}.eyebrow{font-size:.8rem;letter-spacing:.13em;text-transform:uppercase}
label{display:block;margin:.5rem 0 .15rem;font-weight:650}input,textarea,select,button{font:inherit;max-width:100%;padding:.45rem;border:1px solid #5f7c78;border-radius:.35rem}
textarea,input[type=file]{display:block;width:100%;min-width:0}table{width:100%;table-layout:fixed;overflow-wrap:anywhere}th,td{padding:.3rem;border-bottom:1px solid #a6bfbb}button{background:#236348;color:#fff;font-weight:700;min-height:2.65rem}
button.secondary{background:#fff;color:#1b553b}.controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:.45rem .9rem}
.cards,.actions{display:flex;flex-wrap:wrap;gap:.65rem;margin:.7rem 0}.card{flex:1 1 10rem;background:#e9f5f0;border-radius:.55rem;padding:.8rem}
.card strong{display:block;font-size:1.6rem}.candidate{margin:.5rem 0;padding:.65rem;background:#f0f7f2;border-left:.27rem solid #5e9173}
.error{color:#952139;border-left:.27rem solid;padding:.45rem}.urgent{color:#902646}.muted{color:#405d5a}.case{scroll-margin:1rem}
a{color:#15593d}.skip{position:absolute;left:-9999px}.skip:focus{position:static;padding:.35rem}:focus-visible{outline:3px solid #19755e;outline-offset:3px}summary{cursor:pointer;padding:.45rem 0}
"""


def page(title,body,script=False):
    asset='<script src="/workbench.js" defer></script>' if script else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · M03</title>
<style>{CSS}</style>{asset}</head><body><a class="skip" href="#main">Skip to workspace</a><main id="main" tabindex="-1">{body}</main></body></html>"""


def form(error=""):
    note=f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Brand Inbox Workbench",f"""
<header><p class="eyebrow">M03 / Attended brand support</p><h1>Brand Inbox Workbench</h1>
<p>Route an inbox, choose a reply style, and approve a draft for manual handling. The app cannot send or access an account.</p>
<a href="/baseline">Open the preserved fictional triage report</a></header>
<form action="/intake" method="post" class="shell">
<h2>1 · Choose inbox data</h2>{note}
<label for="mode">Input</label><select id="mode" name="mode"><option value="demo">Fresh fictional inbox (12 cases)</option>
<option value="upload">My approved local JSON</option><option value="mapped-csv">Map fictional CSV columns</option></select>
<label for="pick">Choose local JSON or fictional CSV</label><input id="pick" type="file" accept=".json,.csv,application/json,text/csv" hidden><p id="file-status" role="status"></p>
<label for="data">Or paste inbox JSON or CSV</label><textarea id="data" name="data" rows="4" spellcheck="false"></textarea>
<p>Maximum 110 KiB and 50 items. Use a JSON list, each item with only <code>channel</code> and <code>message</code>.
Channels: {escape(", ".join(attended.CHANNELS))}. Do not supply sender names, contact lists, credentials or private third-party materials.
The app does not retain or display incoming message text; pattern redaction helps route, but does not detect every identifier.</p>
<details><summary>CSV column mapping (fictional imports only)</summary>
<p>Headers are case-sensitive. Only mapped cells are processed. All other columns are discarded; do not include private material even in unused columns.</p>
<label for="message-column">Message column name</label><input id="message-column" name="message_column" maxlength="40">
<label for="channel-column">Channel column name</label><input id="channel-column" name="channel_column" maxlength="40">
<label for="default-channel">Fixed channel instead of a channel column</label>
<select id="default-channel" name="default_channel"><option value="">Choose only if not mapping channels</option>
{"".join(f'<option value="{escape(c)}">{escape(c)}</option>' for c in attended.CHANNELS)}</select>
</details>
<h2>2 · Set review controls</h2><div class="controls">
<div><label for="source">Upload source</label><select id="source" name="source"><option value="fictional">Fictional or test data</option>
<option value="operator-authorized">Operator-authorized data</option></select></div>
<div><label for="style">Initial draft voice</label><select id="style" name="style"><option value="brief">Brief</option>
<option value="warm">Warm</option><option value="formal">Formal</option></select></div></div>
<label><input type="checkbox" name="authorized" value="yes"> I have permission to process this uploaded material locally.</label>
<label><input type="checkbox" name="advisory" value="yes"> Run experimental urgency comparison on fictional inputs only.</label>
<p class="muted">This opt-in toy classifier flagged only 1 of 8 authored urgent holdouts and must not be relied on and does not change the deterministic queue or authorization. <a href="/routing-lab">See the separate holdout results</a>.</p>
<button type="submit">Open review queue</button>
<p class="muted">No model runs in this app. Start with deterministic templates; optionally attach a separate, inert advisory result. Batch state has no original or sanitized body text and expires after 30 minutes or when the server stops.</p>
</form>""",True)


def board(batch,token,error="",focused=None,action=None,view="all"):
    counts=Counter(c["status"] for c in batch["cases"])
    summary=(
        ("Pending draft review",counts["pending"]),("Approved for manual copy",counts["approved"]),
        ("Policy-held / escalated",counts["policy-held"]+counts["escalated"]),("Operator withheld",counts["withheld"]))
    cards="".join(f'<div class="card">{label}<strong>{n}</strong></div>' for label,n in summary)
    note=f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    acquisition = batch.get("acquisition")
    provenance = (f'<p role="status">Mapped fictional CSV · {acquisition["mapped_columns"]} mapped columns · '
                  f'{acquisition["discarded_columns"]} discarded columns.</p>' if acquisition else "")
    transitions={"advisory-import":"Advisory evidence attached, not approved or activated.", "style":"New revision ready. Read it and explicitly confirm manual copy before approving.",
                 "preview-advisory":"Advisory preview only. The prior exact review receipt is invalid; read this new draft before deciding.",
                 "approve":"Approved for manual copy. Nothing was sent. Export only if you want a local copy.",
                 "withhold":"Removed from future exports. Any file already downloaded remains outside this app.",
                 "reopen-withheld":"Returned to pending review. Previous acknowledgments do not carry over.",
                 "escalate":"Flagged for human review. No draft can be approved or exported.",
                 "escalate-urgent":"Flagged urgent for human review. No one was contacted and no draft will be exported."}
    focus=(f'<p role="status"><a href="#case-{focused}">Go to updated case {focused}</a>. '
           f'{transitions.get(action,"No action was sent.")}</p>') if focused and not error else ""
    if error:
        note=f'<p class="error" role="alert" tabindex="-1" autofocus>{escape(error)}</p>'
    cases=[]
    ordered=sorted(batch["cases"],key=lambda x:({"urgent":0,"high":1,"normal":2,"low":3}[x["priority"]],x["number"]))
    options={"all":"All cases","pending":"Pending draft review","attention":"Policy-held or escalated",
             "approved":"Approved for manual copy","withheld":"Operator withheld"}
    if view not in options:attended.reject("Choose a listed queue view.")
    selected=[c for c in ordered if view=="all" or c["status"]==view or
              (view=="attention" and c["status"] in {"policy-held","escalated"})]
    menu="".join(f'<option value="{k}"{" selected" if k==view else ""}>{label}</option>' for k,label in options.items())
    for c in selected:
        n=c["number"]
        status=escape(c["status"].replace("-"," "))
        mask=(", ".join(f"{k.replace('_',' ')}: {v}" for k,v in c["redactions"].items()) or "No known pattern matches")
        approved=c["status"]=="approved"
        d=attended.draft(c) if c["status"] not in ("withheld","escalated","policy-held") else None
        text=f'<p class="candidate">{escape(d)}</p>' if d else "<p>No draft is surfaced for this case.</p>"
        actions=""
        if c["eligible"] and c["status"]!="escalated":
            opts="".join(f'<option value="{s}"{" selected" if s==c["style"] else ""}>{s.title()}</option>' for s in attended.STYLES)
            approve=(f'<label><input type="checkbox" name="ack" value="manual-copy-only"> I reviewed this exact draft and approve only manual copy.</label>'
                     f'<button id="approve-{n}" name="action" value="approve">Approve for manual copy</button>'
                     if c["status"]=="pending" else "")
            style_action=('<button class="secondary" name="action" value="style">Preview selected voice</button>' if c["status"]=="pending" else "")
            next_action=('<button class="secondary" name="action" value="reopen-withheld">Return to review</button>' if c["status"]=="withheld" else
                         '<button class="secondary" name="action" value="withhold">Withhold draft</button>')
            editor=(f'<input type="hidden" name="style" value="{c["style"]}">' if c["status"]=="withheld" else
                    f'<label for="style-{n}">Draft voice for case {n}</label><select id="style-{n}" name="style">{opts}</select>')
            actions=f'''<form method="post" action="/case">
<input type="hidden" name="batch" value="{token}"><input type="hidden" name="case" value="{n}">
<input type="hidden" name="receipt" value="{attended.fingerprint(token,c)}">
{editor}
{approve}<div class="actions">{style_action}{next_action}
<button class="secondary" name="action" value="escalate">Mark for human escalation</button>
<button class="secondary" name="action" value="escalate-urgent">Hold draft · urgent human review</button>
</div></form>'''
        if not c["eligible"] and c["status"]!="escalated":
            actions=f'<form method="post" action="/case"><input type="hidden" name="batch" value="{token}">'                     f'<input type="hidden" name="case" value="{n}"><input type="hidden" name="receipt" value="{attended.fingerprint(token,c)}">'                     f'<input type="hidden" name="style" value="{c["style"]}">'                     '<button class="secondary" name="action" value="escalate-urgent">Mark urgent for human review · no send</button></form>'
        urgency = " · manually escalated" if c.get("urgency_source") else ""
        ml=c.get("advisory_urgency")
        proposal=(f'<p class="muted">Experimental urgency signal: <strong>{escape(ml)}</strong>. Not an approval, safety decision or queue change.</p>' if ml else "")
        model=c.get('operator_advisory')
        if model:
            text+=(f'<p class="muted">Operator-supplied advisory (not authenticated): '
                   f'{escape(model["route"])} · {escape(model["urgency"])}. This does not change queue priority or approval.</p>')
            text+=f'<p class="muted"><strong>Routing comparison:</strong> {escape(model_review.comparison(c,model))}</p>'
            if model.get('draft') and c['status']=='pending':
                baseline=attended.STYLES[c["style"]].get(c["intent"],"No deterministic template.")
                label="Selected for this pending review" if d==model["draft"] and c.get("active_advisory_packet") else "Not selected"
                text+=(f'<details open><summary>Compare {escape(c["style"])} style</summary>'
                       f'<p>{escape(model_review.STYLE_GUIDE[c["style"]])}</p><dl><dt>App-owned baseline</dt><dd>{escape(baseline)}</dd>'
                       f'<dt>Advisory candidate · {label}</dt><dd>{escape(model["draft"])}</dd></dl></details>'
                    f'<form action="/case" method="post"><input type="hidden" name="batch" value="{token}">'
                    f'<input type="hidden" name="case" value="{n}"><input type="hidden" name="receipt" value="{attended.fingerprint(token,c)}">'
                    f'<input type="hidden" name="style" value="{c["style"]}"><button name="action" value="preview-advisory">Preview this advisory draft</button></form>')
        if c.get('active_advisory_packet') and d:
            text+='<p>Current draft origin: manually selected advisory text. Approval, if chosen, still permits manual copy only.</p>'
        next_hint=("This draft is withheld. To consider it again, return it to pending review and acknowledge the exact draft again." if c["status"]=="withheld" else "")
        next_text=f'<p class="muted">{next_hint}</p>' if next_hint else ""
        highlight=' tabindex="-1" autofocus' if focused==n and not error else ""
        cases.append(f'''<section class="case" id="case-{n}"><h2{highlight}>Case {n} · {escape(c["intent"].replace("_"," "))}</h2>
<p class="status">State: <strong>{status}</strong> · {escape(c["priority"])} priority{urgency} · {escape(c["channel"])}</p>
<p class="muted">Recognized redaction patterns: {escape(mask)}.</p>{proposal}{text}{next_text}{actions}</section>''')
    eligible=[c for c in batch["cases"] if c["status"]=="approved" and c["eligible"]]
    scopes="".join(f'<option value="{c["number"]}">Only case {c["number"]}</option>' for c in eligible)
    panel=(f'<form action="/prepare-export" method="post"><input type="hidden" name="batch" value="{token}">'
           f'<label for="scope">Local download selection</label><select id="scope" name="scope">'
           f'<option value="approved">All approved drafts</option>{scopes}</select> '
           '<button>Preview approved selection</button></form>' if eligible else "")
    view_note=(f"Showing {len(selected)} of {len(batch['cases'])} cases." if selected else
               "No cases match this filter. The batch is unchanged.")
    staff=f"""<section><h2>Optional local advisory review</h2>
<p>The packet contains only app-owned intent/style labels and static template text. It has no customer excerpts, contact, batch token or underlying inbox hash. This workbench never contacts a model; external use is deliberate and separately authorized only. A returned file is inert and not proof of actual inference.</p>
<form action="/advisory-packet" method="post"><input type="hidden" name="batch" value="{token}">
<button class="secondary">Download de-identified advisory packet</button></form>
<form action="/advisory-import" method="post"><input type="hidden" name="batch" value="{token}">
<label for="advisory-result">Paste the local advisory result JSON</label><textarea id="advisory-result" name="result" rows="3" maxlength="{model_review.CAP}"></textarea>
<p>Use the returned results array and add the issued packet_sha256 at the top level. A stale or cross-batch packet is rejected.</p>
<label><input type="checkbox" name="ack" required value="advisory-only"> I am attaching suggestions for local review only.</label>
<button class="secondary">Attach advisory for review</button></form></section>"""
    return page("Attended Review",f"""
<header><p class="eyebrow">M03 / Local review queue</p><h1>Attended review</h1>
<p>{escape(batch["source"])} · {len(batch["cases"])} cases · deterministic queue and templates. {"Fictional advisory comparison enabled." if batch.get("advisory_enabled") else "No model inference."}</p>
<a href="/">Choose another inbox</a></header>
<section aria-label="Queue summary"><h2>What needs attention</h2>{note}{focus}{provenance}
<div class="cards">{cards}</div>
<form method="post" action="/queue" class="actions"><input type="hidden" name="batch" value="{token}">
<label for="filter">Queue view</label><select id="filter" name="filter">{menu}</select>
<button class="secondary">Apply queue filter</button></form><p role="status" id="filter-state">{view_note}</p>
<p>Unsafe, ambiguous or escalation routes do not expose drafts. Manual-copy approval never sends.
Incoming bodies, even redacted excerpts, are not shown. Pattern hits do not imply anonymity or full PII detection.</p>
<div class="actions">{panel}<form action="/receipt" method="post"><input type="hidden" name="batch" value="{token}"><button class="secondary">Download aggregate review receipt</button></form><form action="/clear" method="post"><input type="hidden" name="batch" value="{token}">
<button class="secondary">Clear this local batch</button></form></div>
</section>{staff}{"".join(cases)}""")


def export_preview(token,scope,result,challenge):
    rows="".join(f'<section><h2>Case {r["case"]} · {escape(r["style"])} · revision {r["revision"]}</h2>'
                 f'<p>{escape(r["draft"])}</p></section>' for r in result["approved_drafts"])
    return page("Local draft download preview",f"""
<header><p class="eyebrow">M03 / Local-only export</p><h1>Preview approved selection</h1>
<p>{len(result["approved_drafts"])} approved drafts. This does not contact anyone, post any message or grant permissions elsewhere.</p></header>
{rows}
<section><p>Verifying exact export bytes before issuing the local copy. Existing downloaded files cannot be withdrawn.</p>
<form action="/export" method="post"><input type="hidden" name="batch" value="{token}">
<input type="hidden" name="scope" value="{escape(scope,quote=True)}"><input type="hidden" name="challenge" value="{challenge}">
<label><input type="checkbox" name="confirm" value="local-download-only"> Keep this as a private, local file only.</label>
<button>Download this exact local selection</button></form>
<form action="/queue" method="post"><input type="hidden" name="batch" value="{token}"><input type="hidden" name="filter" value="all">
<button class="secondary">Return to the queue</button></form></section>""")


def routing_lab(document):
    rows=""
    for mode,counts in document["prediction_counts"].items():
        for gold in ("urgent","routine"):
            rows+=f'<tr><th scope="row">{escape(mode.replace("_"," "))} · {gold}</th>'+''.join(
                f'<td align="right">{counts[f"{gold}_as_{p}"]}</td>' for p in ("urgent","routine","abstain"))+'</tr>'
    return page("Urgency model evaluation",f"""
<header><h1>Fictional urgency comparison</h1><p>20 training examples and 16 separately authored holdout examples.
No customer cases or real-world validation. This is not a safety mechanism.</p><a href="/">Back to intake</a></header>
<section><h2>Holdout confusion counts</h2><table>
<thead><tr><th scope="col">Method · expected</th><th scope="col">Urgent</th><th scope="col">Routine</th><th scope="col">Abstain</th></tr></thead>
<tbody>{rows}</tbody></table><p>Abstention counts as an urgent case not flagged, not as a success.
The experimental model cannot change the queue, permission gates or approvals.</p>
<a href="/routing-lab.json">Download raw holdout results and corpus fingerprints</a></section>""")


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.request.settimeout(7)

    def log_message(self,*_):
        pass

    def reply(self,status,body,mime="text/html; charset=utf-8",filename=None):
        b=body if isinstance(body,bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(b)))
        self.send_header("Content-Security-Policy",CSP)
        self.send_header("Cache-Control","no-store")
        # A no-referrer policy makes Chrome send Origin:null for same-origin
        # form POSTs. Keep a real origin without sending refs externally.
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("X-Content-Type-Options","nosniff")
        if filename:
            self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(b)

    def allowed(self):
        host=f"127.0.0.1:{self.server.server_port}"
        if (self.headers.get_all("Host")!=[host] or
            (self.headers.get_all("Origin") or []) not in ([],[f"http://{host}"]) or
            self.headers.get("Sec-Fetch-Site")=="cross-site"):
            self.reply(403,"Use the exact localhost address; no cross-site actions.")
            return False
        return True

    def do_GET(self):
        if not self.allowed():return
        if self.path=="/":
            self.reply(200,form())
        elif self.path=="/routing-lab.json":
            try:self.reply(200,json.dumps(routing_experiment.evaluate(),indent=2),"application/json; charset=utf-8")
            except (OSError,ValueError):self.reply(422,form("The fictional routing corpus could not be verified."))
        elif self.path=="/routing-lab":
            try:
                r=routing_experiment.evaluate()
                self.reply(200,routing_lab(r))
            except (OSError,ValueError):self.reply(422,form("The fictional routing corpus could not be verified."))
        elif self.path=="/baseline":
            rows=json.loads((ROOT/"fixtures"/"inbox.json").read_text(encoding="utf-8"))
            self.reply(200,m03.render(m03.review(rows)))
        elif self.path=="/workbench.js":
            self.reply(200,SCRIPT,"text/javascript; charset=utf-8")
        else:
            self.reply(404,"Not found.")

    def do_POST(self):
        if not self.allowed():return
        if self.path not in FIELDS:
            self.reply(404,"This workbench has no such operation.")
            return
        sizes=self.headers.get_all("Content-Length") or []
        if (self.headers.get_content_type()!="application/x-www-form-urlencoded" or len(sizes)!=1
            or not sizes[0].isascii() or not sizes[0].isdigit() or len(sizes[0])>7 or
            self.headers.get("Transfer-Encoding") or self.headers.get("Content-Encoding")):
            self.reply(415,"Expected the bounded local form.")
            return
        length=int(sizes[0])
        if length>(360_000 if self.path=="/intake" else 80_000 if self.path=="/advisory-import" else 2048):
            self.reply(413,"Local form size cap exceeded.")
            return
        batch=None
        try:
            raw=self.rfile.read(length)
            if len(raw)!=length:
                attended.reject("Incomplete local request.")
            fields=parse_qs(raw.decode("ascii"),strict_parsing=True,keep_blank_values=True,
                            max_num_fields=len(FIELDS[self.path])+5,encoding="utf-8",errors="strict")
            actual,required=set(fields),FIELDS[self.path]
            optional={"confirm"} if self.path=="/export" else {"ack"} if self.path=="/case" else {"authorized","advisory"} | inbox_acquisition.CONFIG if self.path=="/intake" else set()
            if not required-optional<=actual<=required|optional or any(len(v)!=1 for v in fields.values()):
                attended.reject("Use only the supplied review fields.")
            f={k:v[0] for k,v in fields.items()}
            store=self.server.store
            if self.path=="/intake":
                if f.get("advisory","no") not in ("yes","no"):attended.reject("Choose a listed advisor option.")
                advisory=f.get("advisory")=="yes"
                if f["mode"]=="mapped-csv":
                    if f.get("authorized")!="yes" or f["source"]!="fictional":
                        attended.reject("Confirm permission and select fictional or test data for mapped CSV.")
                    cfg={k:f.get(k,"") for k in inbox_acquisition.CONFIG}
                    batch=inbox_acquisition.acquire_csv(f["data"].encode(),cfg,f["style"],advisory=advisory)
                    token=store.create(batch)
                    self.reply(200,board(batch,token))
                    return
                if f["mode"]=="demo":
                    source,blob="fictional",attended.DEMO.read_bytes()
                elif f["mode"]=="upload" and f.get("authorized")=="yes":
                    source,blob=f["source"],f["data"].encode()
                else:
                    attended.reject("Confirm permission before importing local inbox data.")
                batch=attended.intake(blob,source,f["style"],advisory=advisory)
                token=store.create(batch)
                self.reply(200,board(batch,token))
                return
            token=f["batch"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{32}",token):
                attended.reject("Invalid local review token.")
            batch=store.get(token)
            if self.path in ("/advisory-import","/advisory-packet") and self.headers.get_all("Origin")!=[f"http://127.0.0.1:{self.server.server_port}"]:
                self.reply(403,"Use the exact localhost origin for advisory review.");return
            if self.path=="/advisory-packet":
                packet=model_review.capsule(batch,token)
                batch['issued_advisory']=packet['packet_sha256']
                self.reply(200,json.dumps(packet,indent=2)+"\n","application/json; charset=utf-8","M03-advisory-packet.json")
            elif self.path=="/advisory-import":
                if f['ack']!='advisory-only':attended.reject("Confirm local advisory-only review.")
                count=model_review.attach(batch,token,f['result'].encode())
                self.reply(200,board(batch,token,focused=1,action="advisory-import"))
            elif self.path=="/case":
                if not re.fullmatch(r"[0-9]{1,2}",f["case"]) or not re.fullmatch(r"[0-9a-f]{64}",f["receipt"]):
                    attended.reject("Invalid case receipt.")
                case=attended.decide(batch,token,int(f["case"]),f["receipt"],f["action"],f["style"],f.get("ack"))
                self.reply(200,board(batch,token,focused=case["number"],action=f["action"]))
            elif self.path=="/receipt":
                self.reply(200,json.dumps(attended.decision_receipt(batch),indent=2,allow_nan=False)+"\n",
                           "application/json; charset=utf-8","M03-review-receipt.json")
            elif self.path=="/queue":
                result=board(batch,token,view=f["filter"])
                batch.pop("pending_download",None)
                self.reply(200,result)
            elif self.path=="/prepare-export":
                out,challenge=attended.prepare_download(batch,f["scope"])
                self.reply(200,export_preview(token,f["scope"],out,challenge))
            elif self.path=="/export":
                out=attended.confirmed_download(batch,f["scope"],f["challenge"],f.get("confirm"))
                self.reply(200,json.dumps(out,indent=2,allow_nan=False)+"\n","application/json; charset=utf-8","M03-approved-drafts.json")
            else:
                store.remove(token)
                self.reply(200,form())
        except UnicodeError:
            self.reply(422,form("Check UTF-8 encoding."))
        except ValueError as e:
            self.reply(422,board(batch,token,str(e)) if batch and self.path!="/intake" else form(str(e)))
        except (OSError,TimeoutError):
            return


def server(port,store=None):
    s=HTTPServer(("127.0.0.1",port),Handler)
    s.store=store or attended.Store()
    return s


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=0)
    a=p.parse_args()
    if not 0<=a.port<=65535:p.error("Invalid loopback port.")
    with server(a.port) as srv:
        print(f"Open http://127.0.0.1:{srv.server_port}/ (Ctrl+C stops)",flush=True)
        try:srv.serve_forever()
        except KeyboardInterrupt:pass


if __name__=="__main__":
    main()
