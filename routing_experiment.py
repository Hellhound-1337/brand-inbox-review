"""Local, measured toy urgency learner. Never changes routing or permits a draft."""
from collections import Counter
from hashlib import sha256
import json
from math import log
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent/"routing_lab"
LABELS=("routine","urgent")
STOP=set("a an the is of in at on for to my i and it this you with from can do did".split())
TOKEN=re.compile(r"[a-z]{2,24}",re.ASCII)
REDACTED=re.compile(r"\[withheld:[a-z_]+\]",re.ASCII)
TRAIN="764bf27ca40bff3970e9955eae171f073534fc0cc37d0776c17452db5badaaec"
HOLDOUT="a9a0d7eb4435148cd3bb97c50c28c9ebdca8a28ef23e9900b2c846fc49b9088c"
VERSION="multinomial-nb-fictional-v1"


def corpus(name,digest,rows):
    try:raw=(ROOT/name).read_bytes()
    except OSError as e:raise ValueError("The fictional routing corpus is unavailable; no model ran.") from e
    if sha256(raw).hexdigest()!=digest:raise ValueError("Fictional routing corpus fingerprint mismatch; no model ran.")
    data=[tuple(line.split("\t",1)) for line in raw.decode().splitlines()]
    if len(data)!=rows or any(y not in LABELS or not x for y,x in data):
        raise ValueError("Invalid fictional corpus; no model ran.")
    return data


def features(text):
    return Counter(w for w in TOKEN.findall(REDACTED.sub(" ",text.lower())) if w not in STOP)


class Advisory:
    def __init__(self,train):
        self.counts={y:Counter() for y in LABELS}
        self.docs=Counter()
        for y,x in train:
            self.docs[y]+=1
            self.counts[y].update(features(x))
        self.vocab=set().union(*self.counts.values())
        self.total={y:sum(c.values()) for y,c in self.counts.items()}

    def predict(self,text):
        words={w:min(n,2) for w,n in features(text).items() if w in self.vocab}
        if len(words)<2:return "abstain"
        scores={y:log(self.docs[y]/sum(self.docs.values()))+
                  sum(n*log((1+self.counts[y][w])/(self.total[y]+len(self.vocab))) for w,n in words.items())
                for y in LABELS}
        diff=scores["urgent"]-scores["routine"]
        if abs(diff)<log(3):return "abstain"
        return "urgent" if diff>0 else "routine"


def load():
    return Advisory(corpus("train.tsv",TRAIN,20))


def evaluate():
    import attended
    mdl=load()
    held=corpus("holdout.tsv",HOLDOUT,16)
    counts={"learned":Counter(),"deterministic_urgent_flag":Counter()}
    for gold,body in held:
        prediction=mdl.predict(attended.redact(body)[0])
        baseline="urgent" if attended.route(body)["priority"]=="urgent" else "routine"
        for mode,answer in (("learned",prediction),("deterministic_urgent_flag",baseline)):
            counts[mode][f"{gold}_as_{answer}"]+=1
    return {"version":VERSION,"fictional":True,"preauthored_split":True,"not_external_or_blind":True,
            "train_cases":20,"holdout_cases":16,"training_sha256":TRAIN,"holdout_sha256":HOLDOUT,
            "prediction_counts":{k:{f"{y}_as_{p}":n[f"{y}_as_{p}"] for y in LABELS for p in (*LABELS,"abstain")}
                                 for k,n in counts.items()},
            "note":"Scores are not probabilities or calibrated severity. A missed urgent case includes abstention; neither route is adequate for unattended operation."}


if __name__=="__main__":
    print(json.dumps(evaluate(),indent=2))
