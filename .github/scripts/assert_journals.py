#!/usr/bin/env python3
"""Automated guard (audit §5/§9-2): sum(journal counts) <= articles total,
and displayed count == journals.json count (no x2). Fails exit 1 on violation.
Usage: assert_journals.py journals.json ARTICLES_TOTAL [--displayed displayed.json]
journals.json accepted shapes: list of {name,count|n|articles} or {name:count}
or {"journals":[...]} / {"items":[...]}. displayed.json: {name: displayed_count}
"""
import json, sys
def load_counts(path):
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, dict):
        for k in ("journals","items","data","results"):
            if k in d and isinstance(d[k], list): d = d[k]; break
    counts = {}
    if isinstance(d, dict):
        for k, v in d.items():
            counts[str(k)] = int(v.get("count", v.get("n", 0))) if isinstance(v, dict) else int(v)
    else:
        for row in d:
            if isinstance(row, dict):
                name = row.get("name") or row.get("title") or row.get("journal") or ""
                c = row.get("count", row.get("n", row.get("articles", row.get("total", 0))))
                counts[str(name)] = counts.get(str(name), 0) + int(c or 0)
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                counts[str(row[0])] = counts.get(str(row[0]), 0) + int(row[1])
    return counts
def main():
    if len(sys.argv) < 3:
        print(__doc__); return 2
    counts = load_counts(sys.argv[1]); total = int(sys.argv[2])
    s = sum(counts.values()); ok = True
    print(f"journals={len(counts)} sum(counts)={s} articles_total={total} coverage={s/total:.4%}" if total else "total=0")
    if s > total:
        print(f"FAIL: sum {s} > articles {total} (excess {s-total}) — doubling/double-count suspected"); ok = False
    neg = [k for k, v in counts.items() if v <= 0]
    if neg: print(f"FAIL: {len(neg)} journals with count<=0 e.g. {neg[:5]}"); ok = False
    if "--displayed" in sys.argv:
        disp = json.load(open(sys.argv[sys.argv.index("--displayed")+1], encoding="utf-8"))
        bad = [(k, counts.get(k), v) for k, v in disp.items() if counts.get(k) != v]
        if bad:
            print(f"FAIL: {len(bad)} displayed counts != journals.json e.g. {bad[:5]}"); ok = False
        else: print("displayed counts match journals.json")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1
if __name__ == "__main__":
    raise SystemExit(main())
