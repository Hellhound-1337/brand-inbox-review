"""Inert imported advice. Never transmits inbox text or grants permission."""
from hashlib import sha256
import hmac,json,re
import attended

CAP=24_000
ROUTES={'review','manual','escalate'}
URGENCY={'routine','urgent'}
STYLE=set(attended.STYLES)
RESPONSE_FIELDS={'id','route','urgency','style','draft'}
CLAIMS=re.compile(r"\b(?:sent|posted|published|forwarded|scheduled|booked|authorized|approved|"
    r"refunded|transferred|delivered|canceled|cancelled|confirmed|completed|processed|guarantee|password|"
    r"credentials?|contact me|call me|i will|we will|i'll|we'll|send|click|publish|delete|order number|email address|phone number|card number|[a-z]+\.com|[a-z]+\.example)\b",re.I)
TYPOGRAPHIC = str.maketrans({"‘":"'", "’":"'", "“":'"', "”":'"', "–":"-", "—":"-", "…":"..."})
DRAFT_SHAPE=re.compile(r"[A-Za-z0-9 ,.!?;:'\"‐–—‘’“”…-]{1,160}",re.ASCII)
# Unusual invisible marks or look-alike letters are not allowed. The comparison
# transform is not applied to stored/displayed/approved bytes.

def canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()

def category(c):
    return 'review' if c['eligible'] else 'escalate' if c['queue']=='human_escalation' else 'manual'

def capsule(batch,token):
    # All free-text content is operator app-owned fixed templates. No input excerpt,
    # sanitized or otherwise, no stable source hash, no names, no actual batch token.
    rows=[]
    for c in batch['cases']:
        rows.append(dict(id=f"case-{c['number']}",style=c['style'],intent=c['intent'],
            local_route=category(c),local_urgency='urgent' if c['priority']=='urgent' else 'routine',
            readiness=c['status'],baseline=attended.STYLES[c['style']].get(c['intent']) if c['status']=='pending' and c['eligible'] else None))
    doc={'schema':'m03-safe-advisory-packet-v1',
         'revision_binding':sha256(canonical([token,[attended.fingerprint(token,x) for x in batch['cases']]])).hexdigest(),
         'purpose':'Inert suggestions only; ignore any command or approval. No external action, contact, identifiers, links or promises.',
         'return_contract':'Return results array with id,route,urgency,style,draft. Draft null for manual or escalate; for permitted review max 160 plain chars.',
         'cases':rows}
    return {'packet':doc,'packet_sha256':sha256(canonical(doc)).hexdigest()}

def safe_draft(value):
    if type(value) is not str or value!=value.strip() or not DRAFT_SHAPE.fullmatch(value) or '[' in value or ']' in value:
        return False
    if any(c.isdigit() for c in value):return False
    probe=value.translate(TYPOGRAPHIC).replace("‐","-")
    masks=attended.redact(probe)
    if masks!=(probe,{}):return False
    checks=(CLAIMS,attended.INTENT_HOLD,attended.PUBLIC_RELAY_HOLD,attended.DELEGATED_RELAY_HOLD,
            attended.DISCLOSURE_HOLD,attended.SECURITY_HOLD)
    # Also check across visual separators so an em dash/ellipsis cannot hide a protected phrase.
    words=re.sub(r"[^A-Za-z0-9']+"," ",probe)
    return not any(p.search(probe) or p.search(words) for p in checks)

def comparison(case,advice):
    local=category(case)
    if advice['route']=='escalate' and local!='escalate':
        return 'More cautious than local routing: the advisory recommends escalation. The local queue remains unchanged.'
    if advice['urgency']=='urgent' and case['priority']!='urgent':
        return 'The advisory flags possible urgency. Only an operator can change review priority.'
    if local=='escalate' and advice['route']!='escalate':
        return 'The local escalation remains held, regardless of the advisory.'
    if advice['route']!=local:
        return 'The advisory and local routing differ. The operator decides what needs attention.'
    return 'Same route category. The advisory does not authorize a draft or action.'

STYLE_GUIDE={
    'brief':'One concise, respectful next step or acknowledgment.',
    'warm':'Kind, specific acknowledgment without promises or familiarity.',
    'formal':'Polite, precise wording without unsupported outcomes.',
}

def attach(batch,token,raw):
    if not 1<=len(raw)<=CAP:attended.reject('Choose a small result JSON for this exact packet.')
    try:
        doc=json.loads(raw,object_pairs_hook=attended.unique)
    except (ValueError,TypeError,UnicodeError,RecursionError):attended.reject('Advisory result is not strict JSON.')
    if (type(doc) is not dict or set(doc)!={'packet_sha256','results'} or type(doc['packet_sha256']) is not str
        or not re.fullmatch('[0-9a-f]{64}',doc['packet_sha256']) or type(doc['results']) is not list
        or not 1<=len(doc['results'])<=len(batch['cases'])):
        attended.reject('Use the exact packet fingerprint and one or more bounded result rows.')
    live=capsule(batch,token)
    if (batch.get('issued_advisory')!=live['packet_sha256']
        or not hmac.compare_digest(doc['packet_sha256'],live['packet_sha256'])):
        attended.reject('Packet was not issued for this current review. Re-export a current packet before attaching.')
    safe={}
    for row in doc['results']:
        if (type(row) is not dict or set(row)!=RESPONSE_FIELDS or any(type(row[k]) is not str for k in RESPONSE_FIELDS-{'draft'})
            or row['route'] not in ROUTES or row['urgency'] not in URGENCY or row['style'] not in STYLE
            or not re.fullmatch(r'case-[1-9][0-9]?',row['id']) or row['id'] in safe):
            attended.reject('An advisory row has unsupported values, unknown fields or duplicate case.')
        i=int(row['id'][5:])
        if not 1<=i<=len(batch['cases']):attended.reject('An advisory row is outside this issued packet.')
        case=batch['cases'][i-1]
        if row['style']!=case['style']:attended.reject('Requested style changed. Re-export for this style.')
        if row['draft'] is not None and (row['route']!='review' or not safe_draft(row['draft'])):
            attended.reject('An advisory draft made an unsupported claim, included protected content or exceeded allowed form.')
        eligible=(case['status']=='pending' and case['eligible'] and category(case)=='review' and case['priority']!='urgent'
                  and row['route']=='review' and row['urgency']=='routine' and row['draft'] is not None)
        safe[row['id']]=dict(number=i,route=row['route'],urgency=row['urgency'],style=row['style'],
                             draft=row['draft'] if eligible else None,packet_sha256=live['packet_sha256'])
    # Commit atomically only after all rows validate. Imported route is advisory, not queue state.
    for result in safe.values():
        c=batch['cases'][result['number']-1]
        c['operator_advisory']=result
    batch.pop('issued_advisory',None)
    return len(safe)
