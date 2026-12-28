#!/usr/bin/env python3
"""Rebuild the sharded article search index from data/art/meta shards.

The posting reference is (meta shard file name, record position inside that
file), taken from the actual current meta layout, so references cannot drift
from the records they point at.

Mirrors assets/js/text.js in the main site repo (norm / tokenize / variants /
shardKey / shardFile / keyFor): variants strip only a leading prefix
(ال، وال، بال…) and never strip suffixes.

Out: <out>/<hexkey>.json.gz  {"tok": [[shard, idx, mask], ...]}
     <out>/manifest.json     {"count", "files", "postings", "split", "updated"}
     <out>/manifest.json.gz

mask = weight(0..15) | hasPdf<<4 | (year-1970)<<5 | lang<<12
weight: title 8, author 3.
"""
import argparse
import concurrent.futures
import datetime
import gzip
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request

LANGS = {'ar': 0, 'en': 1, 'other': 2}

DIACRITICS = re.compile('[ً-ْٰـۖ-ࣰۭ-ࣿ]')
MAP = {'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ٲ': 'ا', 'ٳ': 'ا', 'ۀ': 'ه', 'ة': 'ه',
       'ى': 'ي', 'ئ': 'ي', 'ؤ': 'و', 'گ': 'ك', 'پ': 'ب', 'چ': 'ج', 'ڤ': 'ف', 'ژ': 'ز',
       'ڭ': 'ك', 'ں': 'ن', 'ﻻ': 'لا'}
STOP = set('''في من على عن الي الى مع هذا هذه ذلك تلك التي الذي الذين اللاتي ان انه أنها أو او ثم قد كان كانت يكون تكون بين عند كل بعد قبل كما منذ حتي حتى اذا إذا لم لن هل ما لا هو هي هم هن انا أنا نحن انت أنت غير حول خلال ضمن عبر وفق حسب بشان بشأن وهي وهو وفي ومن وعلى وعن والي والى ولا وما فهو فهي تم يتم به بها له لها بهذا بهذه حيث ايضا أيضا فقط اكثر أكثر اقل أقل جدا أي اي _ the a an of and or in on for to with by from at as is are was were be been being that this these those it its not no but if then than into about over under we you they he she i do does did has have had will would can could should may might must also more most other such only own same so too very s t just don now'''.split())
PREFIX = ['وال', 'بال', 'كال', 'فال', 'لل', 'ال']
WORD = re.compile(r'[^\W_]+', re.U)


def norm(s):
    if not s:
        return ''
    t = unicodedata.normalize('NFKC', str(s))
    t = DIACRITICS.sub('', t)
    t = ''.join(MAP.get(c, c) for c in t)
    t = re.sub('[٠-٩]', lambda m: chr(ord(m.group(0)) - 0x0660 + 48), t)
    t = re.sub('[۰-۹]', lambda m: chr(ord(m.group(0)) - 0x06F0 + 48), t)
    return t.lower()


def tokens(text):
    # Mirror text.js tokenize: split on anything that is not a letter/number.
    for raw in WORD.findall(norm(text)):
        parts = [raw]
        if any(unicodedata.category(c)[0] not in 'LN' for c in raw):
            parts, cur = [], []
            for c in raw:
                if unicodedata.category(c)[0] in 'LN':
                    cur.append(c)
                elif cur:
                    parts.append(''.join(cur))
                    cur = []
            if cur:
                parts.append(''.join(cur))
        for p in parts:
            if len(p) < 2 or p in STOP:
                continue
            yield p


def variants(tok):
    # Prefix stripping only, exactly like text.js variants().
    out = [tok]
    for p in PREFIX:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            out.append(tok[len(p):])
            break
    return out


def shard_file(key):
    return '_'.join(format(ord(c), 'x') for c in key)


def key_for(tok, split):
    if not split or len(tok) <= 2:
        return tok if len(tok) <= 2 else tok[:2]
    for p, length in split:
        if tok.startswith(p):
            return tok[:min(length, len(tok))]
    return tok[:2]


def mask(w, has_pdf, year, lang):
    try:
        y = int(year)
    except Exception:
        y = 1970
    if y < 1970 or y > 2097:
        y = 1970
    return (w & 15) | ((1 if has_pdf else 0) << 4) | ((y - 1970) << 5) | ((LANGS.get(lang, 2) & 3) << 12)


def meta_shards(meta_dir):
    names = sorted(n for n in os.listdir(meta_dir)
                   if n.endswith('.json') and not n.endswith('.json.gz'))
    if not names:
        raise SystemExit('no meta shards found in %s' % meta_dir)
    return names


def load_meta(meta_dir, name):
    with open(os.path.join(meta_dir, name), encoding='utf-8') as f:
        rows = json.load(f)
    if not isinstance(rows, list):
        raise SystemExit('meta shard %s is not a list' % name)
    return rows


def build(meta_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for n in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, n))

    tmp = os.path.join(out_dir, '_postings.tsv')
    nrec = 0
    with open(tmp, 'w', encoding='utf-8') as out:
        for name in meta_shards(meta_dir):
            shard = name[:-len('.json')]
            for i, r in enumerate(load_meta(meta_dir, name)):
                if not isinstance(r, list):
                    continue
                nrec += 1
                title = r[1] if len(r) > 1 else ''
                authors = r[2] if len(r) > 2 else ''
                year = r[8] if len(r) > 8 else ''
                lang = r[9] if len(r) > 9 else ''
                pdf = r[10] if len(r) > 10 else ''
                m_t = mask(8, pdf, year, lang)
                m_a = mask(3, pdf, year, lang)
                seen = {}
                for t in tokens(title):
                    for v in variants(t):
                        seen[v] = m_t
                for t in tokens(authors):
                    for v in variants(t):
                        seen.setdefault(v, m_a)
                for tok, m in seen.items():
                    key = tok if len(tok) <= 2 else tok[:2]
                    out.write('%s\t%s\t%s\t%d\t%d\n' % (key, tok, shard, i, m))

    env = dict(os.environ, LC_ALL='C.UTF-8')
    res = subprocess.run(['sort', '-S', '512M', '-T', '/tmp', '-k1,1', '-k2,2',
                          '-o', tmp, tmp], capture_output=True, text=True, env=env)
    if res.returncode != 0:
        print(res.stderr[:2000], file=sys.stderr)
        raise SystemExit(1)

    # Oversized shards (e.g. every token starting with «ال») split to longer
    # keys up to a 50KB payload; the manifest tells the client which key
    # splits and at what length (same scheme as the previous index).
    LIMIT = 50 * 1024
    split_rules = []
    files = postings = 0

    def write_group(key, obj):
        nonlocal files
        payload = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
        size = len(payload.encode('utf-8'))
        if size <= LIMIT or len(key) >= 8:
            path = os.path.join(out_dir, shard_file(key) + '.json.gz')
            with gzip.open(path, 'wt', encoding='utf-8', compresslevel=6) as o:
                o.write(payload)
            files += 1
            return
        depth = len(key) + 1
        parts = {}
        for tok, pl in obj.items():
            k = tok[:depth] if len(tok) > len(key) else tok
            parts.setdefault(k, {})[tok] = pl
        if len(parts) <= 1:
            path = os.path.join(out_dir, shard_file(key) + '.json.gz')
            with gzip.open(path, 'wt', encoding='utf-8', compresslevel=6) as o:
                o.write(payload)
            files += 1
            return
        split_rules.append([key, depth])
        for k, sub in parts.items():
            write_group(k, sub)

    cur_key = None
    cur = {}
    with open(tmp, encoding='utf-8') as f:
        for line in f:
            key, tok, s, i, m = line.rstrip('\n').split('\t')
            if key != cur_key:
                if cur_key is not None:
                    write_group(cur_key, cur)
                cur_key, cur = key, {}
            cur.setdefault(tok, []).append([s, int(i), int(m)])
            postings += 1
    if cur_key is not None:
        write_group(cur_key, cur)
    os.remove(tmp)

    mf = {'count': nrec, 'files': files, 'postings': postings,
          'split': split_rules,
          'updated': datetime.datetime.now(datetime.timezone.utc).date().isoformat()}
    payload = json.dumps(mf, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as o:
        o.write(payload)
    with gzip.open(os.path.join(out_dir, 'manifest.json.gz'), 'wt',
                   encoding='utf-8', compresslevel=6) as o:
        o.write(payload)
    print(json.dumps({k: mf[k] for k in ('count', 'files', 'postings', 'updated')},
                     ensure_ascii=False))
    return mf


def verify(meta_dir, ix_dir, words):
    with open(os.path.join(ix_dir, 'manifest.json'), encoding='utf-8') as f:
        mf = json.load(f)
    split = sorted(mf.get('split') or [], key=lambda x: -len(str(x[0])))

    meta_cache = {}

    def record(shard, idx):
        if shard not in meta_cache:
            meta_cache[shard] = load_meta(meta_dir, shard + '.json')
        rows = meta_cache[shard]
        return rows[idx] if 0 <= idx < len(rows) else None

    total_meta = sum(len(load_meta(meta_dir, n)) for n in meta_shards(meta_dir))
    if mf['count'] != total_meta:
        raise SystemExit('manifest count %d != meta records %d'
                         % (mf['count'], total_meta))
    print('manifest count matches meta records: %d' % total_meta)

    for word in words:
        toks = list(tokens(word))
        if not toks:
            continue
        checked = found = 0
        for tok in toks:
            for v in variants(tok):
                key = key_for(v, split)
                path = os.path.join(ix_dir, shard_file(key) + '.json.gz')
                if not os.path.exists(path):
                    continue
                with gzip.open(path, 'rt', encoding='utf-8') as f:
                    obj = json.load(f)
                for shard, idx, m in obj.get(v, []):
                    found += 1
                    if checked >= 300:
                        continue
                    r = record(shard, idx)
                    if r is None:
                        raise SystemExit('posting %s:%d for %r has no record'
                                         % (shard, idx, v))
                    title_vars = {x for t in tokens(r[1] if len(r) > 1 else '')
                                  for x in variants(t)}
                    author_vars = {x for t in tokens(r[2] if len(r) > 2 else '')
                                   for x in variants(t)}
                    if v in title_vars:
                        want = 8
                    elif v in author_vars:
                        want = 3
                    else:
                        raise SystemExit(
                            'posting %s:%d for %r points at a record without '
                            'the token in title/author: %r' % (shard, idx, v, r[1:3]))
                    if (m & 15) != want:
                        raise SystemExit('posting %s:%d for %r weight %d != %d'
                                         % (shard, idx, v, m & 15, want))
                    checked += 1
        print('word %r: %d postings, %d sampled postings verified exact'
              % (word, found, checked))
    print('verification OK')


# ---------- خرائط أعمال الكتب (data/books/work) ----------
# الخرائط المنشورة قديمة من زمن كانت شظية meta فيها ~٢٢٢ سجلًا، بينما
# الشظية الحالية ~٢٩١٥ سجلًا؛ فكل عدّ أعمال كان يصطدم بفهارس خارج الخريطة
# ويعلن العدد مجهولًا للأبد. نعيد بناءها من meta الحالية بنفس منطق
# build/works.mjs حرفيًا (groupKey + hash32 على وحدات UTF-16)، وندفعها
# من داخل نفس مهمة Actions القائمة حتى لا نحتاج ملف workflow جديدًا.
ENT = {'&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&nbsp;': ' '}


def decode_ent(s):
    return re.sub(r'&[a-z#0-9]+;', lambda m: ENT.get(m.group(0).lower(), ' '), str(s or ''), flags=re.I)


def book_group_key(title, author):
    t = re.sub(r'[\s=:،,.;·\-–—]+$', '', decode_ent(title)).strip()
    m = re.match(r'^(.*?)\s*[:：]\s*(.+)$', t, flags=re.S)
    main = m.group(1).strip() if m else t
    tt = re.sub(r'\s+', '', norm(main))
    aa = re.sub(r'\s+', '', norm(re.split(r'[;,،]', str(author or ''))[0]))
    return (tt or re.sub(r'\s+', '', norm(t))) + '|' + aa


def hash32(s):
    h = 2166136261
    data = s.encode('utf-16-le', 'surrogatepass')
    for i in range(0, len(data), 2):
        h ^= data[i] | (data[i + 1] << 8)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def git(*args, check=True):
    res = subprocess.run(['git'] + list(args), capture_output=True, text=True)
    if check and res.returncode != 0:
        raise SystemExit('git %s failed: %s' % (' '.join(args), (res.stderr or res.stdout)[:500]))
    return res


def fetch_gz_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'alfihrist-rebuild'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(gzip.decompress(r.read()))


def rebuild_books_work():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return
    for attempt in range(3):
        head = git('rev-parse', 'HEAD').stdout.strip()
        base = 'https://raw.githubusercontent.com/osamafwz/alfihrist-data/%s/data/books/' % head
        shards = ['%02x' % i for i in range(256)]
        with concurrent.futures.ThreadPoolExecutor(16) as ex:
            metas = list(ex.map(lambda sh: fetch_gz_json(base + 'meta/%s.json.gz' % sh), shards))
        total = sum(len(m) for m in metas)
        outdir = os.path.join('data', 'books', 'work')
        git('sparse-checkout', 'add', 'data/books/work', check=False)
        os.makedirs(outdir, exist_ok=True)
        works = set()
        for sh, rows in zip(shards, metas):
            arr = [hash32(book_group_key(r[1] if len(r) > 1 else '', r[2] if len(r) > 2 else ''))
                   if isinstance(r, list) else hash32('|') for r in rows]
            works.update(arr)
            payload = json.dumps(arr, separators=(',', ':')).encode('utf-8')
            with open(os.path.join(outdir, sh + '.json.gz'), 'wb') as raw:
                with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=6, mtime=0) as gz:
                    gz.write(payload)
            plain = os.path.join(outdir, sh + '.json')
            if os.path.exists(plain):
                os.remove(plain)
        git('add', '-A', '--sparse', 'data/books/work')
        if git('diff', '--cached', '--quiet', check=False).returncode == 0:
            print('books work maps already up to date: %d rows, %d works' % (total, len(works)))
            return
        git('commit', '-m', 'إعادة بناء خرائط أعمال الكتب من شظايا meta الحالية')
        push = git('push', 'origin', 'HEAD:main', check=False)
        if push.returncode == 0:
            print('books work maps rebuilt and pushed: %d rows, %d works, 256 shards' % (total, len(works)))
            return
        print('books work push rejected, retrying on latest main:', (push.stderr or '')[:300])
        git('fetch', '--depth=1', 'origin', 'main')
        git('reset', '--hard', 'FETCH_HEAD')
    raise SystemExit('could not land rebuilt books work maps after 3 attempts')


# ---------- تقسيم شظية «ال» في فهرس الكتب ----------
# فهرس الكتب بلا قواعد تقسيم: كل كلمة معرّفة بـ«ال» في شظية واحدة
# 627_644 حجمها ١٢ ميجا مضغوطة، فأي بحث فيه كلمة معرّفة يستنى تنزيلها
# وفكّها وعدّها قبل أول كارت كتاب (قياس حي: ١١٫٧ ثانية للشظية وحدها،
# وكروت الكتب بعد ~٢٩ ثانية). نقسمها بأول ٤ حروف مثل فهرس المقالات
# ونضيف قاعدة split في المانيفست، والأصلية تبقى لكلمة «ال» نفسها
# ولعملاء الكاش القديم.
def shard_file(key):
    return '_'.join(format(ord(c), 'x') for c in key)


def split_books_al():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return
    for attempt in range(3):
        head = git('rev-parse', 'HEAD').stdout.strip()
        base = 'https://raw.githubusercontent.com/osamafwz/alfihrist-data/%s/data/books/ix/' % head
        req = urllib.request.Request(base + 'manifest.json',
                                     headers={'User-Agent': 'alfihrist-rebuild'})
        with urllib.request.urlopen(req, timeout=60) as r:
            manifest = json.loads(r.read())
        split = manifest.get('split') or []
        if any(p == 'ال' for p, _ in split):
            print('books al shard already split: %r' % (split,))
            return
        shard = fetch_gz_json(base + '627_644.json.gz')
        groups = {}
        for tok, post in shard.items():
            key = tok[:4] if len(tok) >= 4 else tok
            groups.setdefault(key, {})[tok] = post
        outdir = os.path.join('data', 'books', 'ix')
        git('sparse-checkout', 'add', 'data/books/ix/manifest.json', check=False)
        os.makedirs(outdir, exist_ok=True)
        written = []
        for key, part in groups.items():
            if key == 'ال':
                continue
            name = shard_file(key) + '.json.gz'
            payload = json.dumps(part, ensure_ascii=False,
                                 separators=(',', ':')).encode('utf-8')
            with open(os.path.join(outdir, name), 'wb') as raw:
                with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=6, mtime=0) as gz:
                    gz.write(payload)
            written.append(os.path.join(outdir, name))
        manifest['split'] = split + [['ال', 4]]
        manifest['files'] = int(manifest.get('files') or 0) + len(written)
        manifest['keys'] = int(manifest.get('keys') or 0) + len(written)
        with open(os.path.join(outdir, 'manifest.json'), 'w', encoding='utf-8') as f:
            json.dump(manifest, f, ensure_ascii=False)
        git('add', '-A', '--sparse', 'data/books/ix/manifest.json', *written)
        if git('diff', '--cached', '--quiet', check=False).returncode == 0:
            print('books al split already up to date')
            return
        git('commit', '-m', 'تقسيم شظية «ال» في فهرس الكتب بأول ٤ حروف')
        push = git('push', 'origin', 'HEAD:main', check=False)
        if push.returncode == 0:
            sizes = sorted((os.path.getsize(p) for p in written), reverse=True)
            print('books al shard split and pushed: %d files, largest %d bytes'
                  % (len(written), sizes[0] if sizes else 0))
            return
        print('books al split push rejected, retrying on latest main:',
              (push.stderr or '')[:300])
        git('fetch', '--depth=1', 'origin', 'main')
        git('reset', '--hard', 'FETCH_HEAD')
    raise SystemExit('could not land books al shard split after 3 attempts')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--meta', required=True)
    ap.add_argument('--out')
    ap.add_argument('--ix')
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--words', nargs='*',
                    default=['الشعر', 'النحو', 'الزبير', 'energy', 'tractor'])
    ap.add_argument('--skip-books-work', action='store_true')
    args = ap.parse_args()
    if args.verify:
        verify(args.meta, args.ix or args.out, args.words)
    else:
        if not args.out:
            ap.error('--out is required when building')
        build(args.meta, args.out)
        if not args.skip_books_work:
            rebuild_books_work()
            split_books_al()


if __name__ == '__main__':
    main()
