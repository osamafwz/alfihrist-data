#!/usr/bin/env python3
"""Books: language ISO normalization + provider merging + exact-duplicate
detection. DRY-RUN ONLY: never deletes; emits a report + candidate groups for
human approval (audit §5: 305 language values, archive.org provider variants,
20.8% duplicate titles in newest-120 sample, confirmed pair «الرائد الجزء الأول»).

Inputs:
  --facets facets.json     measure language/provider fragmentation on full facet counts
  --records books.jsonl[.gz]  per-record sample/full: fields title|t, pages|p,
                              year|y, language|lang|l, provider|source|prov, id
Exact duplicate = same norm_title + same pages (both present, >0) + same year
(both present). Title-only repeats are reported separately as NOT proven
duplicates (parts/editions may be legitimate).
"""
import argparse, collections, gzip, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common_norm import norm_language, norm_provider, norm_title, parse_year, LANG_DISPLAY_AR

def open_maybe_gz(p): return gzip.open(p,"rt",encoding="utf-8") if p.endswith(".gz") else open(p,encoding="utf-8")
def pick(r,*ks):
    for k in ks:
        if r.get(k) not in (None,""): return r[k]
    return None
def facet_report(path):
    d=json.load(open(path,encoding="utf-8")); out={}
    def find(o,words):
        if isinstance(o,dict):
            for k,v in o.items():
                if any(w in k.lower() for w in words) and isinstance(v,(dict,list)): return k,v
                r=find(v,words)
                if r: return r
        return None
    for label,words,norm in [("language",("language","lang"),lambda x:norm_language(x)[0]),
                             ("provider",("provider","source","publisher"),lambda x:norm_provider(x)[0])]:
        hit=find(d,words)
        if not hit: out[label]={"found":False}; continue
        k,v=hit
        items=v.items() if isinstance(v,dict) else [((x.get("name") or x.get("value")),x.get("count") or x.get("n")) for x in v if isinstance(x,dict)]
        before=collections.Counter(); after=collections.Counter(); unknown=[]
        for name,c in items:
            if name is None or c is None: continue
            before[str(name)]+=int(c); code=norm(str(name)); after[code]+=int(c)
            if label=="language" and not norm_language(str(name))[1]: unknown.append((str(name),int(c)))
        out[label]={"facet_key":k,"distinct_before":len(before),"distinct_after":len(after),
          "total":sum(before.values()),
          "top_after":after.most_common(20),
          "merged_examples":{code:[n for n in before if norm(n)==code][:12]
                             for code,_ in after.most_common(8)},
          "unknown_values":sorted(unknown,key=lambda x:-x[1])[:60]}
    return out
def records_report(path,limit=None):
    rows=[]; lang_b=collections.Counter(); lang_a=collections.Counter()
    prov_b=collections.Counter(); prov_a=collections.Counter(); unknown_lang=collections.Counter()
    with open_maybe_gz(path) as f:
        for line in f:
            if limit and len(rows)>=limit: break
            line=line.strip()
            if not line: continue
            r=json.loads(line); rows.append(r)
            lang=pick(r,"language","lang","l") or ""
            code,known=norm_language(lang); lang_b[str(lang)]+=1; lang_a[code]+=1
            if not known: unknown_lang[str(lang)]+=1
            prov=pick(r,"provider","source","prov","publisher") or ""
            prov_b[str(prov)]+=1; prov_a[norm_provider(prov)[0]]+=1
    titles=collections.Counter(); exact=collections.defaultdict(list)
    for r in rows:
        t=norm_title(pick(r,"title","t") or "")
        if t: titles[t]+=1
        pages=pick(r,"pages","p","page_count"); year=pick(r,"year","y")
        yv,st=parse_year(year,"books")
        try: pages=int(str(pages).replace(",","")) if pages not in (None,"") else None
        except ValueError: pages=None
        if t and pages and yv:
            exact[(t,pages,yv)].append({"id":pick(r,"id"),"title":pick(r,"title","t"),
              "provider":pick(r,"provider","source","prov"),"pages":pages,"year":yv})
    dup_groups={str(k):v for k,v in exact.items() if len(v)>1}
    extra=sum(len(v)-1 for v in dup_groups.values())
    title_extra=sum(c-1 for c in titles.values() if c>1)
    return {"records":len(rows),
      "language":{"distinct_before":len(lang_b),"distinct_after":len(lang_a),
                  "top_after":lang_a.most_common(15),"unknown":unknown_lang.most_common(40)},
      "provider":{"distinct_before":len(prov_b),"distinct_after":len(prov_a),
                  "top_after":prov_a.most_common(15)},
      "duplicate_titles":{"distinct_titles":len(titles),"extra_title_repeats":title_extra,
                  "extra_title_pct":round(100*title_extra/len(rows),2) if rows else None},
      "exact_duplicates_title_pages_year":{"groups":len(dup_groups),"extra_records":extra,
                  "extra_pct":round(100*extra/len(rows),3) if rows else None,
                  "examples":list(dup_groups.values())[:20]},
      "note":"dry-run only; no record deleted; title-only repeats are not proven duplicates"}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--facets"); ap.add_argument("--records")
    ap.add_argument("--limit",type=int); ap.add_argument("--out")
    a=ap.parse_args(); report={}
    if a.facets: report["facets"]=facet_report(a.facets)
    if a.records: report["records"]=records_report(a.records,a.limit)
    if not report: ap.error("need --facets and/or --records")
    print(json.dumps(report,ensure_ascii=False,indent=1))
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
        json.dump(report,open(a.out,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
if __name__=="__main__": main()
