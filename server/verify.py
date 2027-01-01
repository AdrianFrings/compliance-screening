"""The check after the AI: sources must exist, numbers and names must appear in them, and nobody is called listed who isn't."""

import re

from server.names import plain

WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDS |= {w: str(i) for i, w in enumerate("null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split())}
WORDS |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "ninety": "90", "hundred": "100", "einen": "1", "einem": "1", "dreißig": "30", "zwanzig": "20"}
MONTHS = {m: str(i % 12 + 1) for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec jan feb mär apr mai jun jul aug sep okt nov dez".split())}


GERMAN = re.compile(r"\b(?:der|die|das|den|dem|des|und|ist|sind|hat|eine?[mnrs]?|nicht|für|mit|von|zu|als|im|auf|laut|es)\b", re.I)


def numbers(text):
    found = set()
    for n in re.findall(r"\d+(?:[.,:]\d+)*", text):
        n = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", n).replace(",", ".")
        found.add(n.lstrip("0") or "0")
    for part in list(found):  # 2026-12-28 is read as three numbers already; 08:00 also counts as 8
        if ":" in part:
            found.add(part.split(":")[0].lstrip("0") or "0")
    return found


def known(text):
    """Numbers a source supports, including number words and rounded percentages."""
    words = re.findall(r"[a-zäöüß]+", text.lower())
    out = numbers(text) | {WORDS[w] for w in words if w in WORDS} | {MONTHS[w[:3]] for w in words if w[:3] in MONTHS}
    return out | {n[:-2] for n in out if n.endswith(".0")}


def problems(text, sources, question):
    """Return a list of complaints about an answer; empty means it passed."""
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    out = []
    if missing := sorted(cited - set(sources)):
        out.append(f"These sources do not exist: {missing}. Cite only sources you were given.")
    if not cited:
        out.append("The answer cites no source. Put the source number, such as [1], after each statement it supports.")
    backing = " ".join(sources[n] for n in cited if n in sources)
    plain = re.sub(r"\[\d+\]", " ", text)
    plain = re.sub(r"(?m)^\s*\d+\.\s", " ", plain)
    if loose := sorted(numbers(plain) - known(backing) - known(question)):
        out.append(f"These numbers are not in the cited sources: {', '.join(loose)}. Cite the source that states them, or leave them out. Don't calculate yourself.")
    return out


USUAL = set("""european union court justice member state states council commission regulation article paragraph annex data money funds official journal list
    german germany russia russian belarus iran iranian greek greece finnish lithuanian czech indian france french italian the this that these those there they their its
    shareholder shareholders company companies ownership control trustee asset freeze freezes transaction english lithuania finland india czechia italy moscow""".split()) | set(
    "january february march april may june july august september october november december".split())


def strange_names(text, known_text):
    """Capitalised words inside a sentence that no source contains."""
    there = set(re.findall(r"\w+", known_text.lower())) | USUAL
    text = re.sub(r"\*\*|\s*\[\d+\]", "", text)
    if len(GERMAN.findall(text)) > 2:  # every German noun is capitalised, so only full names such as "Erika Muster" stand out
        pairs = re.findall(r"(?<=[a-zäöüß0-9,;)] )([A-ZÄÖÜ][\wäöüß-]{2,}) ([A-ZÄÖÜ][\wäöüß-]{2,})", text)
        return sorted({f"{a} {b}" for a, b in pairs if not {*re.findall(r"\w+", f"{a} {b}".lower())} & there})
    found = re.findall(r"(?<=[a-z0-9,;)\]] )[A-ZÄÖÜ][\wäöüß]{3,}", text)
    return sorted({w for w in found if w.lower() not in there and re.sub("e?s$", "", w.lower()) not in there})


def false_listing(text, unlisted):
    """Names of companies that are not on the list but are described as if they were."""
    out = []
    text = " ".join(s for s in re.split(r"(?<=[.!?\]])\s+", text) if not re.search(r"\b(?:none|neither|nor|no|not|whether|unless|if)\b", s, re.I))
    for name in unlisted:
        short = re.escape(re.sub(r"\s*\(.*?\)|,? (LLC|PJSC|OJSC|CJSC|JSC|GmbH|AG|SE|s\.r\.o\.|S\.A\.|Ltd|Inc\.?)$", "", name).strip())
        if len(plain(name)) > 2 and re.search(rf"(?<![\w-]){short}(?![\w-])[^.,;:]{{0,25}}? (?:is|are|was|were|has been) (?:itself |also |therefore )?(?:listed|sanctioned|on the EU (?:asset|sanctions|list))", text, re.I):
            out.append(name)
    return out


def evidence(text, sources, question):
    """For each number in an answer: every cited source that contains it; 0 stands for the question itself."""
    cited = [n for n in dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", text)) if n in sources]
    places = [(n, known(sources[n])) for n in cited] + [(0, known(question))]
    out = {}
    for raw in re.findall(r"\d+(?:[.,:]\d+)*", re.sub(r"\[\d+\]", " ", text)):
        out.setdefault(raw, [n for n, there in places if numbers(raw) <= there])
    return out


def quote(answer, passage, limit=320):
    """The sentences of a passage that best match the answer."""
    clean = re.sub(r"[*_`#|]+", " ", passage)
    parts = [s.strip(" -") for s in re.split(r"(?<=[.!?])\s+|\n+", clean) if len(s.strip(" -")) > 3]
    terms = set(re.findall(r"\w{4,}", answer.lower())) | numbers(answer)
    rank = lambda s: len(terms & (set(re.findall(r"\w{4,}", s.lower())) | numbers(s))) + 2 * len(numbers(answer) & numbers(s))
    if not parts:
        return ""
    best = max(range(len(parts)), key=lambda i: rank(parts[i]))
    out = re.sub(r"\s+", " ", parts[best])
    if best + 1 < len(parts) and len(out) + len(parts[best + 1]) < limit and rank(parts[best + 1]) > 1:
        out += " " + re.sub(r"\s+", " ", parts[best + 1])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + " …"


FREEZE = re.compile(r"\b(?:frozen|freez\w*|block(?:s|ed)?|eingefroren|einfrier\w*|gesperrt|50 ?%[ -]?(?:rule|regel))\b", re.I)
TURNED = re.compile(r"\b(?:not|nicht|kein\w*|never|without|exempt\w*|unless)\b|n['’]t\b", re.I)


def wrong_way(text, question, status):
    """The first word against the calculation: "Yes" to "is it frozen?" although no listed owner reaches 50%, or "No" although one does.

    Only for plain questions about one company. "So it isn't frozen, right?" can be answered either way.
    """
    start = re.match(r"\W*(yes|ja|no|nein)\b", text, re.I)
    if not start or not FREEZE.search(question) or TURNED.search(question):
        return False
    yes = start[1].lower() in ("yes", "ja")
    return status in ("below", "none", "no_owners") if yes else status in ("owned", "listed")
