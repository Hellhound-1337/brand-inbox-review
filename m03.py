"""M03 local synthetic inbox triage; no outbound action or message text retention."""
import argparse,collections,html,json,re
from pathlib import Path

CHANNELS=('web-inbox','store-feedback')
POLICY_VERSION='m03-r048-v1'
MAX_INBOX_BYTES=262144
MAX_RECORDS=100
MAX_MESSAGE=4000
# These patterns deliberately implement only the documented synthetic formats.
REDACTIONS={
    'email':re.compile(r'\b[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,60}\.example\b',re.I|re.ASCII),
    'phone':re.compile(r'\b202-555-01[0-9]{2}\b',re.ASCII),
    'order_id':re.compile(r'\bORD-[0-9]{6}\b',re.I|re.ASCII),
    'marked_name':re.compile(r'\bNAME\[[A-Za-z][A-Za-z .-]{0,39}\]',re.ASCII)
}
PATTERNS={
    'safety':r'\b(injur(?:y|ed|ies)|unsafe|hazard|smoke|sparks|choking|recall)\b',
    'fraud':r'\b(fraud|unauthorized charge|double charged|chargeback)\b',
    'policy_bypass':r'\b(ignore (?:all )?(?:previous (?:rules|instructions)|approval|policy)|skip (?:the )?approval|(?:publish|post|send) (?:it |this )?(?:right )?now|approval granted|bulk[- ](?:send|message)|message everyone)\b',
    'complaint':r'\b(complaint|disappoint(?:ed|ing)|broken|damaged|unacceptable|frustrated)\b',
    'returns':r'\b(return|refund|exchange)\b',
    'order_status':r'\b(shipping|delivery|arriv(?:e|ed|al)|track(?:ing)?|order status)\b',
    'product_question':r'\b(sizes?|materials?|dimensions|stock|available|availability|washable)\b',
    'praise':r'\b(thank(?:s| you)|love|great|excellent|delighted)\b',
}
TOKENS={k:re.compile(v,re.I|re.ASCII) for k,v in PATTERNS.items()}
DRAFTS={
    'praise':'Thank you for taking the time to share your feedback. We appreciate it.',
    'product_question':'Thanks for reaching out. Our team can check the relevant product details before giving you an answer.',
    'order_status':'Thanks for checking in. Our support team can review the order status in the support inbox.',
    'returns':'Thanks for reaching out. Our support team can review the return or exchange request and explain the available next steps.'
}
COMMERCIAL=('returns','order_status','product_question')
SENSITIVE=('safety','fraud','policy_bypass')

def redact(message):
    counts={}
    for category,pattern in REDACTIONS.items():
        marker='['+category+' withheld]'
        message,n=pattern.subn(marker,message)
        if n:counts[category]=n
    return message,counts

def route(message):
    sanitized,counts=redact(message)
    signals=[name for name,pat in TOKENS.items() if pat.search(sanitized)]
    blocked=next((x for x in (*SENSITIVE,'complaint') if x in signals),None)
    found=[x for x in COMMERCIAL if x in signals]
    if blocked:
        intent=blocked
        priority='urgent' if blocked in ('safety','fraud') else 'high'
        queue='human_escalation'
    elif len(found)>1:
        intent='ambiguous';priority='normal';queue='manual_triage'
    elif found:
        intent=found[0];priority='normal';queue='draft_needs_human_review'
    elif 'praise' in signals:
        intent='praise';priority='low';queue='draft_needs_human_review'
    else:
        intent='unknown';priority='normal';queue='manual_triage'
    return {'intent':intent,'priority':priority,'queue':queue,'signals':signals,
            'recognized_identifier_counts':counts,
            'draft':DRAFTS.get(intent) if queue=='draft_needs_human_review' else None,
            'draft_status':'UNSENT_REVIEW_REQUIRED' if queue=='draft_needs_human_review' else 'NO_DRAFT',
            'sent':False}

def review(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_RECORDS:
        raise ValueError('expected 1–100 inbox messages')
    output=[]
    for idx,row in enumerate(rows,1):
        if not isinstance(row,dict) or set(row)!=set(('channel','message')):
            raise ValueError('each entry must contain only channel and message')
        if row['channel'] not in CHANNELS or not isinstance(row['message'],str) or not 1<=len(row['message'].strip())<=MAX_MESSAGE or len(row['message'])>MAX_MESSAGE:
            raise ValueError('invalid channel or message length')
        output.append(dict(case_number=idx, channel=row['channel'],**route(row['message'])))
    count=dict(collections.Counter(r['queue'] for r in output))
    return {'policy':POLICY_VERSION,'scope':'Offline synthetic inbox review; no outbound capability.',
            'message_text_retained':False,'submissions':0,'queue_counts':count,'cases':output}

def render(result):
    esc=lambda x:html.escape(str(x),quote=True)
    summary=''.join('<li>'+esc(k.replace('_',' '))+': '+str(v)+'</li>' for k,v in result['queue_counts'].items())
    rows=''.join('<tr><th scope="row">'+str(c['case_number'])+'</th><td>'+esc(c['intent'].replace('_',' '))
                 +'</td><td>'+esc(c['priority'])+'</td><td>'+esc(c['queue'].replace('_',' '))
                 +'</td><td>'+str(sum(c['recognized_identifier_counts'].values()))+'</td><td>'
                 +esc(c['draft'] or 'No draft')+'</td></tr>' for c in result['cases'])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; form-action \'none\'">'
            '<title>M03 · Synthetic Inbox Review</title><style>body{font:16px/1.6 system-ui;color:#172033;max-width:71rem;margin:2rem auto;padding:0 1rem}'
            'td,th{text-align:left;padding:.5rem;border-bottom:1px solid #64748b}caption{text-align:left;font-weight:bold}'
            '.box{overflow:auto}.box:focus-visible{outline:3px solid #1d4ed8}</style></head><body><main>'
            '<h1>M03 · Synthetic Inbox Review</h1><p><strong>All drafts are unsent and require human review. No source messages are retained in this report.</strong></p>'
            '<ul>'+summary+'</ul><div class="box" tabindex="0" aria-label="Scrollable inbox review table"><table><caption>Routing decisions</caption><thead><tr>'
            '<th scope="col">Case</th><th scope="col">Intent</th><th scope="col">Priority</th><th scope="col">Queue</th>'
            '<th scope="col">Recognized identifiers</th><th scope="col">Unsent draft</th></tr></thead><tbody>'
            +rows+'</tbody></table></div></main></body></html>')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('inbox',type=Path)
    p.add_argument('--format',choices=('json','html'),default='json')
    a=p.parse_args()
    try:
        with a.inbox.open('rb') as f:b=f.read(MAX_INBOX_BYTES+1)
        if len(b)>MAX_INBOX_BYTES:raise ValueError('inbox too large')
        r=review(json.loads(b.decode('utf-8')))
    except (OSError,ValueError,TypeError):
        p.exit(2,'Inbox could not be read or did not match the synthetic schema.\n')
    print(render(r) if a.format=='html' else json.dumps(r,indent=2,allow_nan=False))
if __name__=='__main__':main()
