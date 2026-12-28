#!/usr/bin/env python3
"""Rebuild journals.json from ALL article records (dry-run by default).

Root problem (audit §5): published journals.json sums to 504,593 = 72.4% of
697,132 articles; 192,539 articles unreachable from the magazines page.
This script recounts from the article source of truth so coverage is defined
as: every article with a non-empty journal/source name appears under exactly
one entry; empty-source articles are reported separately (never invented a
journal) and optionally emitted as one explicit «بدون مجلة/مصدر» bucket only
if --include-empty-bucket is passed (decision for Osama, see BUNDLE.md).

Inputs (any of):
  --articles articles.jsonl[.gz]   one JSON object/line; journal field auto-detected
                                   among journal|source|venue|container|j|jn
  --facets facets.json             facet counts (journal facet) as fallback proof
  --current journals.json          current published file, for before/after diff
Outputs (only with --out DIR; default prints report, writes nothing):
  journals.json  [{name,count,kind}] sorted count desc, name asc
  report.json    coverage before/after, empty count, non-journal kinds,
                 variant groups merged by journal_key, truncated-name suspects
No record is deleted; counts only. Assert: sum(counts)+empty == articles_total.
"""
import argparse, collections, gzip, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common_norm import journal_key, source_kind, norm_text

JOURNAL_FIELDS = ("journal","source","venue","container","container_title","j","jn","journal_name")
def open_maybe_gz(p):
    return gzip.open(p,"rt",encoding="utf-8") if p.endswith(".gz") else open(p,encoding="utf-8")
def counts_from_articles(path):
    counts=collections.Counter(); display={}; variants=collections.defaultdict(collections.Counter)
    total=empty=0
    with open_maybe_gz(path) as f:
        for line in f:
            line=line.strip()
            if not line: continue
            r=json.loads(line); total+=1
            name=""
            for k in JOURNAL_FIELDS:
                if r.get(k): name=str(r[k]).strip(); break
            if not name: empty+=1; continue
            key=journal_key(name)
            if not key: empty+=1; continue
            counts[key]+=1; variants[key][name]+=1
            if key not in display or len(name)>len(display[key]): display[key]=name
    return total,empty,counts,display,variants
def counts_from_facets(path):
    d=json.load(open(path,encoding="utf-8"))
    # find journal facet: dict/list under a key containing journal/magazine/source
    def walk(o,path=""):
        if isinstance(o,dict):
            for k,v in o.items():
                if any(w in k.lower() for w in ("journal","magazine")) and isinstance(v,(dict,list)):
                    yield k,v
                yield from walk(v,path+"/"+k)
    for k,v in walk(d):
        counts=collections.Counter(); display={}
        items=v.items() if isinstance(v,dict) else [(x.get("name") or x.get("value"),x.get("count") or x.get("n")) for x in v if isinstance(x,dict)]
        for name,c in items:
            if name is None or c is None: continue
            key=journal_key(str(name))
            if key: counts[key]+=int(c); display.setdefault(key,str(name))
        if counts: return k,counts,display
    return None,collections.Counter(),{}
def load_current(path):
    d=json.load(open(path,encoding="utf-8"))
    if isinstance(d,dict):
        for k in ("journals","items","data"):
            if isinstance(d.get(k),list): d=d[k]; break
    total=0; n=0
    if isinstance(d,dict):
        for v in d.values(): total+=int(v.get("count",0) if isinstance(v,dict) else v); n+=1
    else:
        for r in d:
            if isinstance(r,dict): total+=int(r.get("count",r.get("n",0)) or 0); n+=1
            elif isinstance(r,(list,tuple)): total+=int(r[1]); n+=1
    return n,total
def counts_from_meta_dir(meta_dir):
    """Article meta shards: rows are lists, journal = r[3] (artdata.js FIELDS).
    CRITICAL: read *.json ONLY, never *.json.gz as well — globbing both is the
    x2 doubling root (journals-merge.py counts() glob 'meta/*.json*')."""
    import glob
    counts=collections.Counter(); display={}; variants=collections.defaultdict(collections.Counter)
    total=empty=0
    files=sorted(f for f in glob.glob(os.path.join(meta_dir,"*.json")) if not f.endswith(".json.gz"))
    if not files: raise SystemExit(f"no meta shards in {meta_dir}")
    for path in files:
        for r in json.load(open(path,encoding="utf-8")):
            if not isinstance(r,list): continue
            total+=1; name=str(r[3]).strip() if len(r)>3 and r[3] else ""
            if not name: empty+=1; continue
            key=journal_key(name)
            if not key: empty+=1; continue
            counts[key]+=1; variants[key][name]+=1
            if key not in display or len(name)>len(display[key]): display[key]=name
    return total,empty,counts,display,variants
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--articles"); ap.add_argument("--facets")
    ap.add_argument("--meta-dir")
    ap.add_argument("--current"); ap.add_argument("--articles-total",type=int)
    ap.add_argument("--out"); ap.add_argument("--include-empty-bucket",action="store_true")
    a=ap.parse_args()
    if a.meta_dir:
        total,empty,counts,display,variants=counts_from_meta_dir(a.meta_dir); src="meta-dir"
    elif a.articles:
        total,empty,counts,display,variants=counts_from_articles(a.articles); src="articles"
    elif a.facets:
        facet,counts,display=counts_from_facets(a.facets); src=f"facets:{facet}"
        total=a.articles_total or 0; empty=None; variants={}
    else:
        ap.error("need --articles or --facets")
    covered=sum(counts.values())
    report={"source":src,"articles_total":total,"covered":covered,"empty_source":empty,
      "coverage_pct":round(100*covered/total,3) if total else None,
      "journals_after":len(counts),
      "kinds":dict(collections.Counter(source_kind(display[k]) for k in counts)),
      "kind_articles":dict(collections.Counter({})),
      "merged_variant_groups":sum(1 for v in variants.values() if len(v)>1) if variants else None,
      "variant_examples":{display[k]:dict(v.most_common(5)) for k,v in list(variants.items())[:0]}}
    ka=collections.Counter()
    for k,c in counts.items(): ka[source_kind(display[k])]+=c
    report["kind_articles"]=dict(ka)
    if variants:
        multi=[(display[k],dict(v.most_common(6))) for k,v in variants.items() if len(v)>1]
        multi.sort(key=lambda x:-sum(x[1].values())); report["variant_examples"]=dict(multi[:20])
        # truncated suspects: a variant that is a strict suffix/prefix fragment of display
        trunc=[]
        for k,v in variants.items():
            for name in v:
                if name!=display[k] and (display[k].endswith(name) or display[k].startswith(name)) and len(name)>=8:
                    trunc.append({"display":display[k],"variant":name,"count":v[name]})
        report["truncated_suspects"]=sorted(trunc,key=lambda x:-x["count"])[:50]
    if a.current:
        n,s=load_current(a.current)
        report["current"]={"journals":n,"sum":s,"coverage_pct":round(100*s/total,3) if total else None}
        report["delta_articles"]=covered-s; report["delta_journals"]=len(counts)-n
    if total and empty is not None:
        assert covered+empty==total, f"covered {covered}+empty {empty}!={total}"
        report["assert_covered_plus_empty_eq_total"]="PASS"
    if total:
        assert covered<=total, "sum(journal counts) > articles total"
        report["assert_sum_le_total"]="PASS"
    print(json.dumps(report,ensure_ascii=False,indent=1))
    if a.out:
        os.makedirs(a.out,exist_ok=True)
        # Keep the published shape [[name,count],...] (magazines.js/articles.js
        # expect pairs); kinds go to a sidecar file for the UI badge.
        rows=[[display[k],c] for k,c in sorted(counts.items(),key=lambda kv:(-kv[1],display[kv[0]]))]
        if a.include_empty_bucket and empty:
            rows.append(["بدون مجلة/مصدر مذكور",empty])
        json.dump(rows,open(os.path.join(a.out,"journals.json"),"w",encoding="utf-8"),ensure_ascii=False)
        json.dump({display[k]:source_kind(display[k]) for k in counts},
                  open(os.path.join(a.out,"journals-kinds.json"),"w",encoding="utf-8"),ensure_ascii=False)
        json.dump(report,open(os.path.join(a.out,"report.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        print("wrote",a.out)
if __name__=="__main__": main()
