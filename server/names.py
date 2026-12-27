"""Company names: Cyrillic to Latin, legal forms, spelling variants. Plain code, no AI."""

import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

CYRILLIC = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґў", [
    "a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh",
    "shch", "", "y", "", "e", "yu", "ya", "i", "yi", "ye", "g", "u"], strict=True))
SPECIAL = str.maketrans({"ß": "ss", "ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe", "ı": "i"})

# Written-out and short legal forms, with the short English form shown on the page.
FORMS = [
    (r"общество с ограниченной ответственностью|товариство з обмеженою відповідальністю|limited liability company", "LLC"),
    (r"публичное акционерное общество|публічне акціонерне товариство|public joint[ -]stock company", "PJSC"),
    (r"непубличное акционерное общество", "JSC"),
    (r"закрытое акционерное общество|закрите акціонерне товариство|closed joint[ -]stock company", "CJSC"),
    (r"открытое акционерное общество|відкрите акціонерне товариство|open joint[ -]stock company", "OJSC"),
    (r"приватне акціонерне товариство|private joint[ -]stock company", "PrJSC"),
    (r"акционерное общество|акціонерне товариство|joint[ -]stock company", "JSC"),
    (r"федеральное государственное унитарное предприятие", "FSUE"),
    (r"ооо|тов|ooo", "LLC"), (r"пао|пат|pao", "PJSC"), (r"зао|zao", "CJSC"), (r"оао|ват|oao", "OJSC"), (r"прат", "PrJSC"), (r"ао|ат|ao", "JSC"),
]
FORMS = [(re.compile(rf"(?<!\w)(?:{p})(?!\w)", re.I), short) for p, short in FORMS]
FORM_WORDS = re.compile(
    r"(?<!\w)(?:llc|pjsc|cjsc|ojsc|prjsc|jsc|fsue|ltd|limited|inc|incorporated|corp|corporation|co|company|plc|llp|lp|gmbh|kg|kgaa|ag|se|sa|s\.a|s\.a\.r\.l|"
    r"sarl|spa|s\.p\.a|srl|s\.r\.l|s\.r\.o|sro|bv|b\.v|nv|n\.v|oy|oyj|ab|as|a\.s|a/s|aps|sia|uab|ou|d\.o\.o|doo|pte|pty|pvt|private|public|the|"
    r"i\.l|anonim|sirketi|ticaret|sanayi|ve)\.?(?!\w)", re.I)


def latin(text):
    """Cyrillic letters to Latin ones; accents removed. Keeps upper case."""
    out = []
    for c in text:
        low = c.lower()
        if low in CYRILLIC:
            t = CYRILLIC[low]
            out.append(t.capitalize() if c != low else t)
        else:
            out.append(c)
    text = unicodedata.normalize("NFKD", "".join(out).translate(SPECIAL))
    return "".join(c for c in text if not unicodedata.combining(c))


def plain(text):
    """The name without legal form, punctuation and capitals: 'АО «АЛЬФА-БАНК»' becomes 'alfa bank'."""
    text = text.lower()
    for pattern, short in FORMS:
        text = pattern.sub(f" {short} ", text)
    text = latin(text).lower().replace("&", " and ")
    bare = re.sub(r"[^a-z0-9]+", " ", FORM_WORDS.sub(" ", text)).strip()
    return bare or re.sub(r"[^a-z0-9]+", " ", text).strip()


SOUNDS = [("ph", "f"), ("kh", "h"), ("ck", "k"), ("x", "ks"), ("tz", "ts"), ("cz", "ch"), ("q", "k"), ("w", "v"), ("yu", "u"), ("ju", "u"),
          ("ya", "a"), ("ja", "a"), ("ye", "e"), ("je", "e"), ("j", "i"), ("y", "i"), ("c", "k"), ("dzh", "g"), ("gh", "g")]


def key(text):
    """A rougher form for finding: different spellings of the same sound become equal."""
    text = plain(text)
    text = text.replace("ch", "4").replace("sh", "5")
    for a, b in SOUNDS:
        text = text.replace(a, b)
    return re.sub(r"([a-z])\1+", r"\1", text)


COUNTRIES = json.loads((Path(__file__).parent / "countries.json").read_text())


def countries(codes):
    """'ae,ru' -> 'United Arab Emirates and Russia'"""
    found = [COUNTRIES.get(c, c.upper()) for c in (codes or "").split(",") if c]
    return ", ".join(found[:-1]) + (" and " if len(found) > 1 else "") + found[-1] if found else "country unknown"


# How countries appear in the names of their companies.
AT_HOME = {"germany": "deutschland", "austria": "osterreich", "switzerland": "schweiz", "italy": "italia", "spain": "espana", "poland": "polska", "france": "france",
           "netherlands": "nederland", "sweden": "sverige", "norway": "norge", "denmark": "danmark", "finland": "suomi", "hungary": "magyarorszag", "romania": "romania",
           "lithuania": "lietuva", "latvia": "latvija", "estonia": "eesti", "turkey": "turkiye", "czech republic": "ceska republika", "brazil": "brasil"}


def spellings(query):
    """The name as typed, and with a country in its own language: "Rosneft Germany" is "Rosneft Deutschland"."""
    out, text = [query], plain(query)
    for english, home in AT_HOME.items():
        for a, b in ((english, home), (home, english)):
            if a != b and re.search(rf" {a}\b", text):
                out.append(re.sub(rf" {a}\b", f" {b}", text))
    return out


def likeness(query, name):
    """0 to 1: how close two names are as written. Decides the order of what was found."""
    a, b = plain(query), plain(name)
    if a == b:
        return 1.0
    whole = SequenceMatcher(None, a, b, autojunk=False).ratio()
    words, there = a.split(), b.split()
    hit = sum(max((SequenceMatcher(None, w, t, autojunk=False).ratio() for t in there), default=0) for w in words) / max(len(words), 1)
    begins = 0.08 if b.startswith(a) else 0
    # "ZF" is enough for "ZF Friedrichshafen"
    return max(0.86 if b.startswith(a + " ") else 0, min(0.99, 0.55 * whole + 0.45 * hit + begins))


SMALL = set("the and of for und für der die das de del di et la le per on in at to by von zu".split())
SHORT = set("new oil gas air sea dr mr big red car".split())
KEEP = {"PJSC", "OJSC", "CJSC", "PRJSC", "SARL"}
FORM_CASE = {"se": "SE", "ag": "AG", "inc": "Inc.", "ltd": "Ltd", "gmbh": "GmbH", "plc": "plc", "llc": "LLC"}


def _tidy(text):
    """'GAZPROM MEDIA HOLDING' becomes 'Gazprom Media Holding'. Abbreviations stay."""
    letters = [c for c in text if c.isalpha()]
    if sum(c.isupper() for c in letters) < 0.8 * max(len(letters), 1):
        return text

    def word(m):
        w = m[0]
        if w.lower() in SMALL:
            return w.lower()
        if w.lower() in SHORT or len(w) > 3 and re.search("[aeiouy]", w, re.I) and w.upper() not in KEEP:
            return w.capitalize()
        return w

    return re.sub(r"[^\W\d_]+", word, text)


def display(caption, names=()):
    """A short name in Latin letters for the page."""
    readable = lambda t: re.search("[A-Za-z]", t) and not re.search("[Ѐ-ӿ؀-ۿ一-鿿぀-ヿ가-힯]", t)
    text = caption if readable(caption) else next(iter(sorted((n for n in names if readable(n)), key=lambda n: (n.isupper(), len(n)))), caption)
    found = ""
    for pattern, short in FORMS:
        if pattern.search(text):
            text, found = pattern.sub(" ", text), found or short
    text = _tidy(re.sub(r'["«»“”„‘’]|\(\s*\)', " ", latin(text)))
    text = re.sub(r"\s+", " ", text).strip(" ,-") or latin(caption)
    text = text if re.search(r"\w\.\w+\.$|\b(?:Inc|Co|Corp|Ltd)\.$", text) else text.rstrip(".")
    text = re.sub(r"(?i)(?<=\s)(se|ag|inc|ltd|gmbh|plc|llc)$", lambda m: FORM_CASE[m[0].lower()], text)
    if found and not re.search(rf"\b{found}\b", text):
        text += f" {found}"
    return text[0].upper() + text[1:]
