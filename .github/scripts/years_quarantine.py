#!/usr/bin/env python3
"""Measure anomalous years + define quarantine (audit §5: articles 1013–2520, «211-»).
Rule (common_norm.parse_year): articles valid 1500..current+1; anything else
(incl. truncated «211-», future 2520, pre-1500 1013) is quarantined: excluded
from display range, year filter and year sort; raw value kept as year_raw.
Empty stays empty (reported, not invented). Books: 1000–1449 flagged
hijri_suspect (not converted, not quarantined) pending Osama's ruling.
Inputs: --facets facets.json (year facet counts) and/or --records x.jsonl[.gz]
"""
import argparse, collections, gzip, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common_norm import parse_year
def open_maybe_gz(p): return gzip.open(p,"rt",encoding="utf-8") if p.endswith(".gz") else open(p,encoding="utf-8")
def classify_counts(items,family):
    st=collections.Counter(); examples=collections.defaultdict(list); total=0; valid=[]
    for raw,c in items:
        c=int(c); total+=c; y,s=parse_year(raw,family); st[s]+=c
        if s=="ok" and y: valid.append(y)
        if s in ("quarantine","hijri_suspect") and len(examples[s])<40:
            examples[s].append([str(raw),c])
    return {"family":family,"total":total,"by_status":dict(st),
      "quarantine_pct":round(100*st["quarantine"]/total,4) if total else None,
      "empty_pct":round(100*st["empty"]/total,3) if total else None,
      "valid_range":[min(valid),max(valid)] if valid else None,
      "examples":dict(examples)}
def from_facets(path,family):
    d=json.load(open(path,encoding="utf-8"))
    def find(o):
        if isinstance(o,dict):
            for k,v in o.items():
                if "year" in k.lower() and isinstance(v,(dict,list)): return k,v
                r=find(v)
                if r: return r
    hit=find(d)
    if not hit: return {"found":False}
    k,v=hit
    items=v.items() if isinstance(v,dict) else [((x.get("name") or x.get("value") or x.get("year")),x.get("count") or x.get("n")) for x in v if isinstance(x,dict)]
    items=[(a,b) for a,b in items if a is not None and b is not None]
    r=classify_counts(items,family); r["facet_key"]=k; return r
def from_records(path,family,limit=None):
    c=collections.Counter(); n=0
    with open_maybe_gz(path) as f:
        for line in f:
            if limit and n>=limit: break
            line=line.strip()
            if not line: continue
            r=json.loads(line); n+=1
            y=r.get("year",r.get("y")); c["" if y is None else str(y)]+=1
    return classify_counts(c.items(),family)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--facets"); ap.add_argument("--records")
    ap.add_argument("--family",default="articles"); ap.add_argument("--limit",type=int); ap.add_argument("--out")
    a=ap.parse_args(); report={}
    if a.facets: report["facets"]=from_facets(a.facets,a.family)
    if a.records: report["records"]=from_records(a.records,a.family,a.limit)
    if not report: ap.error("need --facets and/or --records")
    print(json.dumps(report,ensure_ascii=False,indent=1))
    if a.out: json.dump(report,open(a.out,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
if __name__=="__main__": main()
