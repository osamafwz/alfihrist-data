"""Shared normalization rules for alfihrist data build (Bundle 3, preparation only).

Pure functions, no I/O, no deletion. Used by dry-run scripts and intended to be
copied into the data-repo build (see BUNDLE.md for exact push list).
"""
import re, unicodedata

# ---------- Arabic / generic text ----------
_AR_DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u0640]")
def norm_text(s):
    if not s: return ""
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    s = _AR_DIACRITICS.sub("", s)
    s = (s.replace("إ","ا").replace("أ","ا").replace("آ","ا").replace("ٱ","ا")
           .replace("ى","ي").replace("ة","ه").replace("ؤ","و").replace("ئ","ي"))
    s = re.sub(r"[^\w\u0600-\u06ff]+", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()

def norm_title(s):
    """Title key for exact-duplicate detection (conservative)."""
    return norm_text(s)

# ---------- Language -> ISO 639-1 (fallback 639-2/3 code kept) ----------
# Keys are norm_text() forms. Covers the fragmented values seen in books facets
# (ar / Arabic / ara / العربية / arabic ...). Unknown values are returned
# lowercased as-is and reported by the dry-run, never silently dropped.
_LANG = {
 # arabic
 "ar":"ar","ara":"ar","arabic":"ar","العربيه":"ar","عربي":"ar","العربي":"ar","arab":"ar",
 "arb":"ar","arabe":"ar","arabisch":"ar","arabe ":"ar","لغه عربيه":"ar","اللغه العربيه":"ar",
 # english
 "en":"en","eng":"en","english":"en","الانجليزيه":"en","انجليزي":"en","anglais":"en","englisch":"en",
 # french / german / spanish / italian / portuguese / dutch
 "fr":"fr","fra":"fr","fre":"fr","french":"fr","francais":"fr","الفرنسيه":"fr",
 "de":"de","deu":"de","ger":"de","german":"de","deutsch":"de","الالمانيه":"de",
 "es":"es","spa":"es","spanish":"es","espanol":"es","الاسبانيه":"es",
 "it":"it","ita":"it","italian":"it","italiano":"it","الايطاليه":"it",
 "pt":"pt","por":"pt","portuguese":"pt","portugues":"pt","البرتغاليه":"pt",
 "nl":"nl","nld":"nl","dut":"nl","dutch":"nl","nederlands":"nl",
 # turkish / persian / urdu / hebrew
 "tr":"tr","tur":"tr","turkish":"tr","turkce":"tr","التركيه":"tr","عثماني":"ota","ottoman":"ota","ota":"ota",
 "fa":"fa","fas":"fa","per":"fa","persian":"fa","farsi":"fa","الفارسيه":"fa",
 "ur":"ur","urd":"ur","urdu":"ur","الارديه":"ur",
 "he":"he","heb":"he","hebrew":"he","العبرية":"he","العبريه":"he",
 # russian / chinese / japanese / korean / hindi / bengali / indonesian / malay
 "ru":"ru","rus":"ru","russian":"ru","الروسيه":"ru",
 "zh":"zh","zho":"zh","chi":"zh","chinese":"zh","الصينيه":"zh",
 "ja":"ja","jpn":"ja","japanese":"ja","اليابانيه":"ja",
 "ko":"ko","kor":"ko","korean":"ko","الكوريه":"ko",
 "hi":"hi","hin":"hi","hindi":"hi","الهنديه":"hi",
 "bn":"bn","ben":"bn","bengali":"bn","البنغاليه":"bn",
 "id":"id","ind":"id","indonesian":"id","الاندونيسيه":"id","bahasa indonesia":"id",
 "ms":"ms","msa":"ms","may":"ms","malay":"ms","الملايويه":"ms","bahasa melayu":"ms",
 # latin / greek / syriac / coptic / amharic / kurdish / pashto / azerbaijani
 "la":"la","lat":"la","latin":"la","اللاتينيه":"la",
 "el":"el","ell":"el","gre":"el","greek":"el","اليونانيه":"el",
 "syr":"syr","syriac":"syr","السريانيه":"syr",
 "cop":"cop","coptic":"cop","القبطيه":"cop",
 "am":"am","amh":"am","amharic":"am","الامهريه":"am",
 "ku":"ku","kur":"kur","kurdish":"ku","الكرديه":"ku",
 "ps":"ps","pus":"ps","pashto":"ps","البشتو":"ps",
 "az":"az","aze":"az","azerbaijani":"az","الاذربيجانيه":"az",
 "sw":"sw","swa":"sw","swahili":"sw","السواحيليه":"sw",
 "ha":"ha","hau":"ha","hausa":"ha","الهوسا":"ha",
 "yo":"yo","yor":"yo","yoruba":"yo",
 "so":"so","som":"som","somali":"so","الصوماليه":"so",
 "ti":"ti","tir":"ti","tigrinya":"ti",
 "ug":"ug","uig":"ug","uyghur":"ug","uighur":"ug",
 "kk":"kk","kaz":"kk","kazakh":"kk",
 "uz":"uz","uzb":"uz","uzbek":"uz",
 "tg":"tg","tgk":"tg","tajik":"tg",
 "ckb":"ckb","sorani":"ckb",
 "ary":"ary","moroccan arabic":"ary",
 "apc":"apc","arz":"arz","egyptian arabic":"arz",
 "mul":"mul","multiple":"mul","متعدد":"mul","und":"und","unknown":"und","غير محدد":"und","":"und",
 "other":"other","اخرى":"other","أخرى":"other","zxx":"zxx","undetermined":"und","mis":"und",
 "chg":"chg","gsw":"gsw","syc":"syr","grc":"grc","roh":"rm","snd":"sd","rum":"ro","ron":"ro",
 "jav":"jv","arm":"hy","hye":"hy","pushto":"ps","ukr":"uk","estonian":"et","est":"et","ave":"ae",
 "geo":"ka","kat":"ka","georgian":"ka","tam":"ta","tamil":"ta","tel":"te","telugu":"te",
 "kan":"kn","kannada":"kn","mal":"ml","mayalam":"ml","mar":"mr","marathi":"mr","pan":"pa",
 "guj":"gu","ori":"or","asm":"as","nep":"ne","nepali":"ne","sin":"si","sinhala":"si",
 "khm":"km","khmer":"km","lao":"lo","bur":"my","mya":"my","burmese":"my","tha":"th","thai":"th",
 "vie":"vi","vietnamese":"vi","mon":"mn","mongolian":"mn","tib":"bo","bod":"bo","tibetan":"bo",
 "chi":"zh","kor":"ko","jpn":"ja","ind":"id","may":"ms","per":"fa","fre":"fr","ger":"de",
 "dut":"nl","cze":"cs","ces":"cs","czech":"cs","pol":"pl","polish":"pl","hun":"hu","hungarian":"hu",
 "gre":"el","ell":"el","swe":"sv","swedish":"sv","dan":"da","danish":"da","nor":"no","nob":"nb",
 "fin":"fi","finnish":"fi","ice":"is","isl":"is","icelandic":"is","gle":"ga","irish":"ga",
 "wel":"cy","cym":"cy","welsh":"cy","baq":"eu","eus":"eu","basque":"eu","cat":"ca","catalan":"ca",
 "glg":"gl","galician":"gl","alb":"sq","sqi":"sq","albanian":"sq","bul":"bg","bulgarian":"bg",
 "hrv":"hr","croatian":"hr","srp":"sr","serbian":"sr","bos":"bs","slv":"sl","slk":"sk","slo":"sk",
 "lit":"lt","lav":"lv","ukrainian":"uk","bel":"be","mac":"mk","mkd":"mk","arm":"hy",
 "مترجم":"und","translated":"und",
}
LANG_DISPLAY_AR = {"ar":"العربية","en":"الإنجليزية","fr":"الفرنسية","de":"الألمانية",
 "es":"الإسبانية","it":"الإيطالية","pt":"البرتغالية","nl":"الهولندية","tr":"التركية",
 "fa":"الفارسية","ur":"الأردية","he":"العبرية","ru":"الروسية","zh":"الصينية","ja":"اليابانية",
 "ko":"الكورية","hi":"الهندية","bn":"البنغالية","id":"الإندونيسية","ms":"الملايوية",
 "la":"اللاتينية","el":"اليونانية","und":"غير محددة","mul":"متعددة","ota":"العثمانية"}
def norm_language(raw):
    """Return (iso_code, known_bool). Multi-value strings split on ;,/| take first known."""
    if raw is None: return ("und", True)
    parts = re.split(r"[;/|،]", str(raw))
    for p in parts:
        k = norm_text(str(p).replace("_", " ").split(" ")[0] if "_" in str(p) else p)
        if k in _LANG: return (_LANG[k], True)
        k = norm_text(p)
        # strip trailing qualifiers e.g. "arabic (egypt)" -> arabic
        k2 = re.sub(r"\(.*?\)", "", k).strip()
        for cand in (k, k2, k.split(" ")[0] if k else ""):
            if cand in _LANG:
                return (_LANG[cand], True)
    k = norm_text(parts[0]) if parts else ""
    return (k or "und", False)

# ---------- Provider merging ----------
_PROVIDER_RULES = [
 (re.compile(r"archive\.?org|internet archive|ارشيف الانترنت|أرشيف الإنترنت|archive org", re.I), "archive.org"),
 (re.compile(r"hindawi|هنداوي", re.I), "مؤسسة هنداوي"),
 (re.compile(r"gutenberg", re.I), "Project Gutenberg"),
 (re.compile(r"open ?library", re.I), "Open Library"),
 (re.compile(r"google ?books", re.I), "Google Books"),
 (re.compile(r"hathitrust", re.I), "HathiTrust"),
 (re.compile(r"noor[- ]?book|نور بوك|مكتبة نور", re.I), "مكتبة نور"),
 (re.compile(r"foulabook|فولة بوك|فوله بوك", re.I), "فولة بوك"),
 (re.compile(r"kotobati|كتباتي", re.I), "كتباتي"),
 (re.compile(r"books4arab|كتب للعرب", re.I), "Books4Arab"),
]
def norm_provider(raw):
    if not raw: return ("", False)
    s = str(raw).strip()
    for rx, canon in _PROVIDER_RULES:
        if rx.search(s): return (canon, canon != s)
    # generic cleanup: collapse spaces, strip trailing punctuation/domain slash
    c = re.sub(r"\s+", " ", s).strip(" .-/")
    return (c, c != s)

# ---------- Year quarantine ----------
# Valid display/filter range. Articles: 1500..current+1 (audit saw 1013, 2520, "211-").
# Books may legitimately be older (manuscripts/incunabula) and Hijri years exist:
# keep separate, wider rule + explicit hijri tag instead of quarantining history.
import datetime
CUR_YEAR = datetime.date.today().year
def parse_year(raw, family="articles"):
    """Return (year_int_or_None, status) status in ok|empty|quarantine|hijri_suspect.
    Never invents a year; quarantined values are excluded from display/filter/sort
    but retained in the raw record (year_raw) for audit."""
    if raw is None or str(raw).strip() in ("", "0", "null", "None"):
        return (None, "empty")
    s = str(raw).strip()
    m = re.fullmatch(r"(\d{3,4})(?:\s*[-–/]\s*\d{2,4})?\s*(هـ|ه|ah|hijri)?", s, re.I)
    if not m:
        # extract a plausible 4-digit year embedded in text, else quarantine
        m2 = re.search(r"(1[5-9]\d\d|20\d\d)", s)
        if m2 and family != "articles":
            return (int(m2.group(1)), "ok")
        return (None, "quarantine")
    y = int(m.group(1))
    if m.group(2):  # explicit Hijri marker
        return (y, "hijri")
    if family == "articles":
        return (y, "ok") if 1500 <= y <= CUR_YEAR + 1 else (None, "quarantine")
    if family == "books":
        # 1000..1449 ambiguous (could be Hijri unmarked): flag, do not convert silently
        if 1000 <= y <= 1449: return (y, "hijri_suspect")
        return (y, "ok") if 1450 <= y <= CUR_YEAR + 1 else (None, "quarantine")
    return (y, "ok") if 1000 <= y <= CUR_YEAR + 1 else (None, "quarantine")

# ---------- Journal name key ----------
_JOURNAL_STOP = {"the","of","and","journal","مجلة","مجله","دورية","دوريه"}
def journal_key(name):
    """Key for grouping journal name variants. Conservative: full normalized name,
    leading 'the/مجلة' dropped. Truncated names are NOT merged by prefix here;
    see rebuild_journals.py for the audited prefix-merge report (needs approval)."""
    k = norm_text(name)
    toks = k.split()
    while toks and toks[0] in _JOURNAL_STOP:
        toks = toks[1:]
    return " ".join(toks)

# Non-journal sources that must not be labelled «مجلة» (audit §5)
NON_JOURNAL_PATTERNS = [
 (re.compile(r"arxiv", re.I), "مستودع مسودات (arXiv)"),
 (re.compile(r"who[_ ]?emro|world health organization|منظمة الصحة", re.I), "منظمة دولية"),
 (re.compile(r"university|جامعة|جامعه|polytechnic|institute of technology", re.I), "جامعة/مؤسسة"),
 (re.compile(r"researchgate|ssrn|preprint|repository|مستودع", re.I), "مستودع أبحاث"),
]
def source_kind(name):
    if not name or not str(name).strip(): return "بدون مصدر"
    s = str(name).strip()
    if re.fullmatch(r"iasj-journal-\d+", s): return "معرّف مجلة IASJ (يحتاج اسمًا)"
    if re.match(r"https?://", s): return "رابط مصدر (يحتاج اسمًا)"
    if s in ("عرض المجلة", "عرض المجلّة"): return "اسم ناقص من الواجهة"
    for rx, kind in NON_JOURNAL_PATTERNS:
        if rx.search(str(name)): return kind
    return "مجلة"
