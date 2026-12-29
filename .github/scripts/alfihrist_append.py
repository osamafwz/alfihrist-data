#!/usr/bin/env python3
"""إلحاق جراحي لكتب جديدة بنهاية شظايا meta في «الفهرست» — تجهيز محلي فقط، لا نشر.

يُلحق السجلات الجديدة بنهاية شظيتها (md5(id)[:2]) دون إعادة فرز، فتبقى مواضع
السجلات القديمة وإحالات فهرس ix وidmap صالحة. يحدّث محليًا داخل --data-dir
(نسخة محلية من data/books في ريبو osamafwz/alfihrist-data):
  meta/<sh>.json(.gz) · idmap.json(.gz) · idmap/<sh>.json(.gz) ·
  manifest.json(.gz) · ix/<key>.json(.gz) + ix/manifest.json(.gz) · work/<sh>.json.gz
ويطبع قائمة الملفات المتغيرة مصنّفة (نصي قابل لـsnapshot-push / gz ثنائي غير قابل)
مع دفعات دفع مقترحة بسقف 16MiB.

المنطق منسوخ من مصادر الموقع نفسه (تحقق 2026-12-29):
  - تطبيع/توكنز/أوزان/قناع ix: build/books/index-from-meta.py (عنوان 8، مؤلف 3،
    موضوع 2، hasPdf في البت 4، posting = [shard, idx, mask, -1]).
  - مفتاح شظية ix: assets/js/text.js keyFor مع split من ix/manifest.json
    (حاليًا [["ال",4]]: الكلمات البادئة بـ«ال» في شظية أول 4 حروف).
  - هاش work: build/works.mjs (FNV-1a على وحدات UTF-16 لمفتاح التجميع
    عنوان-رئيسي-مطبّع|أول-مؤلف) — تطابق 2,915/2,915 على شظية 00 المنشورة.
  - عدّادات manifest: build/books/ingest.py (providers/languages/years/withPdf/latest).

بوابات (يرفض الدفعة كلها عند أي خلل بنيوي):
  - بلا مقارنة وبلا حذف مكرر (أمر أسامة 2026-12-29: «احصد وانشر بدون مقارنة»):
    كل سجل في الدفعة يُلحق كما هو، حتى لو كان معرّفه موجودًا أصلًا — عندها
    تتكون نسخة ثانية في meta ويشير idmap إلى الموضع الجديد. لا فحص وجود هنا.
  - لا سجل بلا رابط ملف في pdf_lo أو pdf_hi (قاعدة ingest؛ التحقق أن الرابط
    يفتح فعلًا مسؤولية الحصاد قبل التشغيل — السكربت لا يتصل بالشبكة).
  - شظايا meta/idmap/work وix المتأثرة يجب أن تكون موجودة محليًا مسبقًا
    (تُنزَّل من المنشور)؛ مفتاح ix جديد فعلًا يُعلن صراحة بـ--new-ix-keys
    بعد تحقق 404، وإلا رفض — الغياب المحلي لا يعني الغياب عن الريبو.

حدود معروفة:
  - لا يفحص حظر المؤلف (build/blocklist.py) ولا أي تكرار؛ الحظر إن لزم قبل التشغيل.
  - latest يُدمج من القديم+الجديد (دقيق لأن الإضافة لا تُدخل سجلات قديمة).
  - لا يلمس stats.json ولا sitemap ولا صفحات الموقع (ريبو الموقع، خطوة تالية).
  - لا يدفع شيئًا لأي مكان؛ الكتابة داخل --data-dir المحلي فقط.
"""
import argparse, datetime, gzip, hashlib, json, os, re, sys, unicodedata

# ---------- تطبيع وفهرسة (من index-from-meta.py حرفيًا) ----------
DIACRITICS = re.compile('[\\u064b-\\u0652\\u0670\\u0640\\u06d6-\\u06ed\\u08f0-\\u08ff]')
MAP = {'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ٲ': 'ا', 'ٳ': 'ا', 'ۀ': 'ه', 'ة': 'ه',
       'ى': 'ي', 'ئ': 'ي', 'ؤ': 'و', 'گ': 'ك', 'پ': 'ب', 'چ': 'ج', 'ڤ': 'ف', 'ژ': 'ز',
       'ڭ': 'ك', 'ں': 'ن', 'ﻻ': 'لا'}
STOP = set('''في من على عن الي الى مع هذا هذه ذلك تلك التي الذي الذين ان انه أو او ثم قد كان كانت يكون تكون بين عند كل بعد قبل كما منذ حتي حتى اذا لم لن هل ما لا هو هي هم هن انا نحن انت غير حول خلال ضمن عبر وفق حسب بشان وهي وهو وفي ومن وعلى وعن ولا وما فهو فهي تم يتم به بها له لها حيث ايضا أيضا فقط اكثر أكثر اقل أقل جدا أي اي _ the a an of and or in on for to with by from at as is are was were be been being that this these those it its not no but if then than into about over under we you they he she i do does did has have had will would can could should may might must also more most other such only own same so too very s t just don now'''.split())
PREFIX = ['وال', 'بال', 'كال', 'فال', 'لل', 'ال']
SUFFIX = ['ات', 'ون', 'ين', 'ان', 'ها', 'هم', 'ه', 'ي', 'ة']

def norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = DIACRITICS.sub('', s)
    return ''.join(MAP.get(c, c) for c in s).lower()

def tokens(s):
    for raw in re.split(r'[^0-9a-z\u0600-\u06FF]+', norm(s)):
        if len(raw) < 2 or raw in STOP:
            continue
        yield raw

def variants(tok):
    out = [tok]
    for p in PREFIX:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            out.append(tok[len(p):]); break
    for b in list(out):
        for s in SUFFIX:
            if b.endswith(s) and len(b) - len(s) >= 4:
                out.append(b[:len(b) - len(s)]); break
    return out

def shard_file(key):
    return '_'.join(format(ord(c), 'x') for c in key)

def key_for(tok, split):
    if not split or len(tok) <= 2:
        return tok if len(tok) <= 2 else tok[:2]
    for p, ln in split:
        if tok.startswith(p):
            return tok[:min(ln, len(tok))]
    return tok[:2]

def record_postings(row):
    """{token: mask} كما يبنيها index-from-meta.py لسجل واحد."""
    has_pdf = 1 if ((len(row) > 10 and row[10]) or (len(row) > 11 and row[11])) else 0
    seen = {}
    for t in tokens(row[1] if len(row) > 1 else ''):
        for v in variants(t): seen[v] = 8
    for t in tokens(row[2] if len(row) > 2 else ''):
        for v in variants(t): seen.setdefault(v, 3)
    for t in tokens(row[8] if len(row) > 8 else ''):
        for v in variants(t): seen.setdefault(v, 2)
    return {tok: w | (has_pdf << 4) for tok, w in seen.items()}

# ---------- هاش work (من works.mjs + text.js norm) ----------
def norm_js(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = DIACRITICS.sub('', s)
    s = ''.join(MAP.get(c, c) for c in s)
    s = ''.join(str(ord(c) - 0x660) if '\u0660' <= c <= '\u0669'
                else str(ord(c) - 0x6f0) if '\u06f0' <= c <= '\u06f9' else c for c in s)
    return s.lower()

ENT = {'&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&nbsp;': ' '}
def group_key(title, author):
    t = re.sub(r'&[a-z#0-9]+;', lambda m: ENT.get(m.group(0).lower(), ' '),
               title or '', flags=re.I)
    t = re.sub(r'[\s=:،,.;·\-–—]+$', '', t).strip()
    m = re.match(r'^(.*?)\s*[:：]\s*(.+)$', t)
    main = m.group(1).strip() if m else t
    tt = re.sub(r'\s+', '', norm_js(main))
    aa = re.sub(r'\s+', '', norm_js(re.split(r'[;,،]', author or '')[0]))
    return (tt or norm_js(title or '')) + '|' + aa

def hash32(s):
    h = 2166136261
    b = s.encode('utf-16-le')
    for i in range(0, len(b), 2):
        h ^= (b[i] | (b[i + 1] << 8))
        h = (h * 16777619) & 0xFFFFFFFF
    return h

# ---------- قراءة/كتابة أزواج json/gz ----------
def read_json(path):
    if path.endswith('.gz'):
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            return json.load(f)
    with open(path, encoding='utf-8') as f:
        return json.load(f)

def write_pair(base_path, obj, formats):
    """base_path بلا امتداد (.json يُضاف). formats: مجموعة من {'json','gz'}."""
    data = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    written = []
    if 'json' in formats:
        with open(base_path + '.json', 'wb') as f:
            f.write(data)
        written.append(base_path + '.json')
    if 'gz' in formats:
        with open(base_path + '.json.gz', 'wb') as raw:
            with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=9, mtime=0) as gz:
                gz.write(data)
        written.append(base_path + '.json.gz')
    return written

def existing_formats(base_path):
    fmts = set()
    if os.path.exists(base_path + '.json'):
        fmts.add('json')
    if os.path.exists(base_path + '.json.gz'):
        fmts.add('gz')
    return fmts

FIELDS = ['id', 'title', 'author', 'publisher', 'place', 'date', 'language',
          'pages', 'subject', 'handle', 'pdf_lo', 'pdf_hi', 'provider',
          'sizes', 'file_kind', 'extra1', 'extra2']

def to_row(rec):
    if isinstance(rec, list):
        row = list(rec) + [''] * (17 - len(rec))
        return row[:17]
    return [str(rec.get(f, '') or '') for f in FIELDS]

def shard_of(rid):
    return hashlib.md5(rid.encode('utf-8')).hexdigest()[:2]

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--batch', required=True, help='JSON: قائمة سجلات (dict أو مصفوفة 17 حقلًا)')
    ap.add_argument('--data-dir', required=True, help='نسخة محلية من data/books')
    ap.add_argument('--new-ix-keys', default='', help='مفاتيح ix جديدة مؤكدة 404، مفصولة بفواصل')
    ap.add_argument('--today', default=datetime.date.today().isoformat())
    ap.add_argument('--report', default='', help='مسار تقرير JSON للملفات المتغيرة')
    args = ap.parse_args()
    bk = args.data_dir
    batch = [to_row(r) for r in json.load(open(args.batch, encoding='utf-8'))]
    if not batch:
        sys.exit('دفعة فارغة')

    # بوابات
    idmap = read_json(os.path.join(bk, 'idmap.json.gz')
                      if os.path.exists(os.path.join(bk, 'idmap.json.gz'))
                      else os.path.join(bk, 'idmap.json'))
    for row in batch:
        rid = row[0]
        if not rid or not row[1]:
            sys.exit(f'سجل بلا معرّف/عنوان: {row[:2]}')
        # بلا مقارنة: لا فحص وجود/تكرار للمعرّف إطلاقًا (أمر أسامة)
        if not (row[10] or row[11]):
            sys.exit(f'سجل بلا رابط ملف (pdf_lo/pdf_hi): {rid}')

    by_shard = {}
    for row in batch:
        by_shard.setdefault(shard_of(row[0]), []).append(row)

    # وجود الشظايا المحلية المطلوبة
    for sh in by_shard:
        for sub in ('meta', 'idmap', 'work'):
            if not existing_formats(os.path.join(bk, sub, sh)):
                sys.exit(f'شظية {sub}/{sh} غير موجودة محليًا — نزّلها من المنشور أولًا')
    ix_mf = read_json(os.path.join(bk, 'ix', 'manifest.json'))
    split = ix_mf.get('split') or []
    new_ix_keys = {k for k in args.new_ix_keys.split(',') if k}
    postings_by_key = {}   # key -> {token: [posting,...]}
    positions = {}         # id -> (shard, idx) تُحسم بعد قراءة meta
    # المواضع تحتاج أطوال meta الحالية
    meta_rows = {}
    for sh in by_shard:
        base = os.path.join(bk, 'meta', sh)
        meta_rows[sh] = read_json(base + ('.json.gz' if os.path.exists(base + '.json.gz') else '.json'))
    for sh, rows in by_shard.items():
        start = len(meta_rows[sh])
        for j, row in enumerate(rows):
            positions[row[0]] = (sh, start + j)
            for tok, mask in record_postings(row).items():
                key = key_for(tok, split)
                postings_by_key.setdefault(key, {}).setdefault(tok, []).append(
                    [sh, start + j, mask, -1])
    for key in postings_by_key:
        if key in new_ix_keys:
            continue
        if not existing_formats(os.path.join(bk, 'ix', shard_file(key))):
            sys.exit(f'شظية ix للمفتاح «{key}» ({shard_file(key)}) غير موجودة محليًا — '
                     'نزّلها، أو أكّد 404 وأعلنها بـ--new-ix-keys')

    changed = []
    # 1) meta + work + idmap shards
    for sh, rows in sorted(by_shard.items()):
        base = os.path.join(bk, 'meta', sh)
        changed += write_pair(base, meta_rows[sh] + rows, existing_formats(base) | {'json', 'gz'})
        wbase = os.path.join(bk, 'work', sh)
        work = read_json(wbase + '.json.gz')
        assert len(work) == len(meta_rows[sh]), f'work/{sh} طوله لا يطابق meta'
        work += [hash32(group_key(r[1], r[2])) for r in rows]
        changed += write_pair(wbase, work, existing_formats(wbase))
        ibase = os.path.join(bk, 'idmap', sh)
        ishard = read_json(ibase + ('.json.gz' if os.path.exists(ibase + '.json.gz') else '.json'))
        for r in rows:
            ishard[r[0]] = f'{sh}:{positions[r[0]][1]}'
        changed += write_pair(ibase, ishard, existing_formats(ibase) | {'json', 'gz'})
    # 2) idmap العام
    for r in batch:
        sh, idx = positions[r[0]]
        idmap[r[0]] = f'{sh}:{idx}'
    changed += write_pair(os.path.join(bk, 'idmap'), idmap, {'json', 'gz'})
    # 3) manifest الكتب (دلالات ingest.py)
    mf = read_json(os.path.join(bk, 'manifest.json'))
    prov = dict(mf['providers']); lang = dict(mf['languages']); years = dict(mf['years'])
    for r in batch:
        prov[r[12]] = prov.get(r[12], 0) + 1
        lang[r[6]] = lang.get(r[6], 0) + 1
        y = (r[5] or '')[:4]
        if y.isdigit():
            years[y] = years.get(y, 0) + 1
    mf['count'] += len(batch)
    mf['withPdf'] += sum(1 for r in batch if r[10] or r[11])
    mf['providers'] = sorted(prov.items(), key=lambda kv: -kv[1])
    mf['languages'] = sorted(lang.items(), key=lambda kv: -kv[1])
    mf['years'] = dict(sorted(years.items()))
    cand = list(mf['latest']) + [[r[0], r[1], r[2], r[5], r[6], r[7],
                                   1 if r[10] else 0, r[12], shard_of(r[0])] for r in batch]
    mf['latest'] = sorted(cand, key=lambda e: (e[3] or '', e[0]), reverse=True)[:120]
    mf['updated'] = args.today
    changed += write_pair(os.path.join(bk, 'manifest'), mf, {'json', 'gz'})
    # 4) فهرس ix جراحيًا
    added_postings = 0; new_shards = 0
    for key, tokmap in sorted(postings_by_key.items()):
        base = os.path.join(bk, 'ix', shard_file(key))
        fmts = existing_formats(base)
        if not fmts:
            obj = {}; fmts = {'json', 'gz'}; new_shards += 1
        else:
            obj = read_json(base + ('.json.gz' if 'gz' in fmts else '.json'))
        for tok, posts in tokmap.items():
            obj.setdefault(tok, []).extend(posts)
            added_postings += len(posts)
        changed += write_pair(base, obj, fmts)
    ix_mf['count'] += len(batch); ix_mf['records'] += len(batch)
    ix_mf['postings'] += added_postings
    ix_mf['files'] += new_shards; ix_mf['keys'] += new_shards
    ix_mf['updated'] = args.today
    changed += write_pair(os.path.join(bk, 'ix', 'manifest'), ix_mf, {'json', 'gz'})

    # تقرير الملفات المتغيرة + دفعات دفع نصية بسقف 16MiB
    rel = [os.path.relpath(p, os.path.dirname(os.path.abspath(bk))) for p in changed]
    info = [{'path': r, 'bytes': os.path.getsize(os.path.join(os.path.dirname(os.path.abspath(bk)), r)),
             'kind': 'binary-gz' if r.endswith('.gz') else 'text'} for r in sorted(set(rel))]
    text_files = [i for i in info if i['kind'] == 'text']
    batches, cur, cur_bytes = [], [], 0
    for i in text_files:
        if cur and cur_bytes + i['bytes'] > 15 * 1024 * 1024:
            batches.append(cur); cur, cur_bytes = [], 0
        cur.append(i['path']); cur_bytes += i['bytes']
    if cur:
        batches.append(cur)
    report = {'added': len(batch), 'positions': {k: f'{v[0]}:{v[1]}' for k, v in positions.items()},
              'added_postings': added_postings, 'new_ix_shards': new_shards,
              'changed_files': info,
              'text_bytes': sum(i['bytes'] for i in text_files),
              'gz_bytes': sum(i['bytes'] for i in info if i['kind'] == 'binary-gz'),
              'suggested_text_push_batches': batches,
              'oversize_text_files_over_16MiB': [i['path'] for i in text_files
                                                 if i['bytes'] > 16 * 1024 * 1024],
              'note': 'ملفات .gz ثنائية: snapshot-push لا يقبلها؛ العميل يقرأ .gz أولًا، '
                      'فدفع .json وحده يترك بيانات قديمة ظاهرة. الطريق: workflow في ريبو البيانات.'}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if args.report:
        json.dump(report, open(args.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main()
