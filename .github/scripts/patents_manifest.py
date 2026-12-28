#!/usr/bin/env python3
"""Patents: standard index manifest + IPC subject facet (audit §5).
Reads data/patents/meta/*.json (rows: [id,title,inventors,assignee,pubdate,
priority,filing,language,abstract,ipc,url,pdf,source,country,doc_url,doc_pages])
and data/patents/ix/*.json.gz shard names; emits (dry-run print, --out writes):
  data/patents/ix/manifest.json {count,files,postings:null,split,updated}
    — same shape as data/books/ix/manifest.json & data/art/ix/manifest.json.
    postings counted only if --count-postings (reads every ix shard).
  ipcSections {A..H: n, "": n_without_ipc} to merge into data/patents/manifest.json
  withDocument recount (doc_url or pdf non-empty)
No record changed. Usage: patents_manifest.py --patents-dir data/patents [--out]
"""
import argparse, collections, datetime, glob, gzip, json, os
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--patents-dir", required=True)
    ap.add_argument("--out", action="store_true"); ap.add_argument("--count-postings", action="store_true")
    a = ap.parse_args()
    ipc = collections.Counter(); total = with_doc = no_title = 0
    for path in sorted(glob.glob(os.path.join(a.patents_dir, "meta", "*.json"))):
        if path.endswith(".json.gz"): continue
        for r in json.load(open(path, encoding="utf-8")):
            if not isinstance(r, list): continue
            total += 1
            code = str(r[9] or "").strip().upper()[:1] if len(r) > 9 else ""
            ipc[code if code in "ABCDEFGH" else ""] += 1
            if len(r) > 14 and (r[14] or r[11]): with_doc += 1
            if len(r) > 1 and not r[1]: no_title += 1
    ix_files = [f for f in glob.glob(os.path.join(a.patents_dir, "ix", "*.json.gz"))]
    postings = None
    if a.count_postings:
        postings = 0
        for f in ix_files:
            d = json.load(gzip.open(f, "rt", encoding="utf-8"))
            postings += sum(len(v) for v in d.values() if isinstance(v, list))
    mf_path = os.path.join(a.patents_dir, "manifest.json")
    mf = json.load(open(mf_path, encoding="utf-8")) if os.path.exists(mf_path) else {}
    ix_manifest = {"count": total, "files": len(ix_files), "postings": postings,
                   "split": mf.get("split", []),
                   "updated": datetime.date.today().isoformat()}
    report = {"total": total, "withDocument": with_doc, "no_title": no_title,
              "ipcSections": dict(sorted(ipc.items())),
              "ipc_coverage_pct": round(100*(total-ipc[""])/total, 2) if total else None,
              "ix_manifest": ix_manifest}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if a.out:
        json.dump(ix_manifest, open(os.path.join(a.patents_dir, "ix", "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False)
        with gzip.open(os.path.join(a.patents_dir, "ix", "manifest.json.gz"), "wt", encoding="utf-8") as f:
            json.dump(ix_manifest, f, ensure_ascii=False)
        mf["ipcSections"] = report["ipcSections"]; mf["withDocument"] = with_doc
        json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False)
        print("wrote ix/manifest.json(+gz) and merged ipcSections into manifest.json")
if __name__ == "__main__": main()
