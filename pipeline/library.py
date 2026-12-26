"""Turn the downloaded legal texts into the Markdown files in library/. Only needed when a text changes.

    uv run python -m pipeline.library path/to/downloads

The EU texts come from the Publications Office, for example
http://publications.europa.eu/resource/celex/02014R0269-20261116 (Accept: application/xhtml+xml, Accept-Language: eng).
"""

import html
import re
import sys
from pathlib import Path

from server.config import ROOT

EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:"


# The asset-freeze article of the other regulations that listed owners in the data fall under.
OTHERS = [("r267", "267/2012", "23", "Iran"), ("r36", "36/2012", "14", "Syria"), ("r2642", "2024/2642", "2", "Russia's destabilising activities"),
          ("r1509", "2017/1509", "34", "North Korea"), ("r888", "2023/888", "2", "Moldova"), ("r1998", "2020/1998", "3", "human rights violations"),
          ("r1485", "2024/1485", "6", "repression in Russia"), ("r401", "401/2013", "4a", "Myanmar")]


def lines(page):
    page = re.sub(r"<(script|style|head).*?</\1>", "", page, flags=re.S | re.I)
    page = re.sub(r"</(p|div|tr|h\d|table|li|dd|dt)>", "\n", page, flags=re.I)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return [x for x in (re.sub(r"\s+", " ", line).strip() for line in page.split("\n")) if x]


def join(parts):
    """Put list marks such as "1." and "(a)" back in front of their text."""
    out, mark = [], ""
    for p in parts:
        if re.match(r"[▼►]|▼.*—|◄$", p) or re.fullmatch(r"[—\s]+", p):
            continue
        p = re.sub(r"[►▼][A-Z]\d+\s*|◄", "", p).strip()
        if re.fullmatch(r"\(?[0-9]{0,2}[a-z]{0,4}[.)]|\(\d+\)|[—–-]", p):
            mark += p + " "
        elif p:
            out.append(mark + p)
            mark = ""
    return "\n".join(out)


def articles(page, wanted=None):
    """{number: text} of a consolidated regulation, annexes left out."""
    text = lines(page)
    begin = next(i for i, x in enumerate(text) if re.fullmatch(r"Article 1", x))
    end = next((i for i, x in enumerate(text) if i > begin and re.match(r"ANNEX I\b", x)), len(text))
    out, now = {}, None
    for x in text[begin:end]:
        if m := re.fullmatch(r"Article (\d+[a-z]*)", x):
            now = m[1]
            out[now] = []
        elif now:
            out[now].append(x)
    return {n: join(t) for n, t in out.items() if (wanted is None or n in wanted) and t}


def annex(page, number):
    text = lines(page)
    begin = max(i for i, x in enumerate(text) if x == f"ANNEX {number}")
    end = next(i for i, x in enumerate(text) if i > begin and x.startswith("ANNEX"))
    return join(text[begin + 1:end])


def numbered(items):
    """Cut articles into their paragraphs: "Article 5aa(2f)". Definitions become "Article 1(i)"."""
    out = []
    for n, text in items:
        now, body = f"Article {n}", []
        for line in text.split("\n"):
            m = re.match(r"(\d+[a-z]*)\. ", line) or re.match(r"\(([a-z]+)\) ‘", line)
            if m:
                out.append((now, body))
                now, body = f"Article {n}({m[1]})", []
            body.append(line)
        out.append((now, body))
    return [(place, "\n".join(body)) for place, body in out if len(" ".join(body).split()) > 3]


def ruling(page):
    """{paragraph number: text}, plus the operative part under "ruling"."""
    text = lines(page)
    out, now = {}, 0
    for i, x in enumerate(text):
        m = re.match(r"(\d{1,3})(?:\s+(.*))?$", x)
        if m and int(m[1]) == now + 1:
            now += 1
            out[str(now)] = [m[2]] if m[2] else []
        elif re.match(r"Consideration of the questions? referred", x):
            out["findings from"] = str(now + 1)
        elif re.match(r"On those grounds, the Court", x):
            rest = text[i + 1:]
            stop = next((j for j, y in enumerate(rest) if y.startswith("[Signatures]")), len(rest))
            out["ruling"] = rest[:stop]
            break
        elif now:
            out[str(now)].append(x)
    first = int(out.pop("findings from"))  # before that, the court only repeats facts, laws and what others said
    place = lambda n: "Ruling" if n == "ruling" else f"Paragraph {n}" + (", background" if int(n) < first else "")
    return [(place(n), join(t)) for n, t in out.items() if t]


def best_practices(text):
    """{paragraph number: (heading, text)} from the PDF's plain text."""
    text = re.sub(r"\n[^\n]*11623/24[^\n]*\n(?:[^\n]*(?:RELEX\.1|LIMITE)[^\n]*\n)?", "\n", text)
    text = text.replace("\f", "\n")
    text = text[text.index("1.   On 8 December 2003"):]
    out, now, heading, buffer = {}, 0, "Introduction", []

    def close():
        if now:
            body = re.sub(r"\s+", " ", " ".join(buffer)).strip()
            out[str(now)] = (heading, re.sub(r"(?<=[a-z.,;:’”)])\d{1,2}(?=[\s.,;]|$)", "", body))

    for line in text.split("\n"):
        m = re.match(r" *(\d{1,3})\.(?: +(\S.*)| *)$", line)
        h = re.match(r"(?:[A-E]|[IVX]+)\. +[‘“]?([A-Z][A-Za-z ,\-’()]{4,90})[”’]?$", line)
        if m and int(m[1]) in (now + 1, now + 2):  # one number is swallowed by a page break now and then
            close()
            now, buffer = int(m[1]), [m[2] or ""]
        elif h:
            close()
            heading, buffer = h[1], []
        elif re.match(r" *\d{1,2} {2,}(?:See|OJ|Council|Regulation|Judgment|Case|In |For|This|e\.g|Article|Doc)", line):
            buffer.append("")  # footnotes add nothing here
        else:
            buffer.append(line)
    close()
    return out


def awg(page):
    text = lines(page)
    begin = next(i for i, x in enumerate(text) if "Außenwirtschaftsgesetz (AWG)" in x)
    stop = next((i for i, x in enumerate(text) if i > begin and x in ("zum Seitenanfang", "Seite ausdrucken") or x.startswith("Datenschutz")), len(text))
    return re.sub(r"\n(\d+\.|[a-z]\))\n", r"\n\1 ", "\n".join(text[begin + 1:stop]))


def write(name, head, sections):
    head = "\n".join(f"{k}: {v}" for k, v in head.items())
    body = "\n\n".join(f"## {ref}\n{text}" for ref, text in sections)
    (ROOT / "library" / f"{name}.md").write_text(f"---\n{head}\n---\n\n{body}\n")
    print(f"{name}: {len(sections)} sections, {len(body.split()):,} words")


def main(folder):
    read = lambda name, encoding="utf-8": (Path(folder) / name).read_text(encoding=encoding)
    r269 = articles(read("r269.html"))
    write("reg-269-2014", {
        "title": "Regulation (EU) No 269/2014, asset freezes (Russia and Ukraine)", "short": "Regulation 269/2014", "kind": "law", "publisher": "Council of the EU",
        "date": "2026-11-16", "version": "consolidated version of 16 November 2026", "url": EURLEX + "02014R0269-20261116"},
        numbered(r269.items()))
    write("reg-833-2014", {
        "title": "Regulation (EU) No 833/2014, trade and financial restrictions (Russia)", "short": "Regulation 833/2014", "kind": "law", "publisher": "Council of the EU",
        "date": "2026-11-27", "version": "consolidated version of 27 November 2026, Articles 5a and 5aa and Annex XIX only", "url": EURLEX + "02014R0833-20261127"},
        numbered(articles(read("r833.html"), {"5a", "5aa"}).items())
        + [("Annex XIX | List for Article 5aa (transaction ban)", annex(read("r833.html"), "XIX"))])
    change = lines(read("c_32026R2828.html"))
    begin, end = change.index("Article 1"), max(i for i, x in enumerate(change) if x == "Article 2")
    write("reg-2026-2828", {
        "title": "Regulation (EU) 2026/2828, latest changes to Regulation 269/2014", "short": "Regulation 2026/2828", "kind": "law", "publisher": "Council of the EU",
        "date": "2026-12-17", "version": "Official Journal of 17 December 2026, not yet part of the consolidated version", "url": "https://eur-lex.europa.eu/eli/reg/2026/2828/oj"},
        [("Article 1", join(change[begin + 1:end]))])
    write("reg-765-2006", {
        "title": "Regulation (EC) No 765/2006, asset freezes (Belarus)", "short": "Regulation 765/2006", "kind": "law", "publisher": "Council of the EU",
        "date": "2026-10-15", "version": "consolidated version of 15 October 2026, Article 2 only", "url": EURLEX + "02006R0765-20261015"},
        numbered(articles(read("r765.html"), {"2"}).items()))
    for file, number, article, about in OTHERS:
        celex = (Path(folder) / f"{file}.celex").read_text()
        day = f"{celex[11:15]}-{celex[15:17]}-{celex[17:]}"
        write(f"reg-{number.replace('/', '-')}", {
            "title": f"Regulation (EU) {'' if number.index('/') == 4 else 'No '}{number}, asset freezes ({about})", "short": f"Regulation {number}", "kind": "law", "publisher": "Council of the EU", "date": day,
            "version": f"consolidated version of {day}, Article {article} only", "url": EURLEX + celex},
            numbered(articles(read(f"{file}.html"), {article}).items()))
    write("best-practices-2024", {
        "title": "EU Best Practices for the effective implementation of restrictive measures", "short": "EU best practices", "kind": "guidance", "publisher": "Council of the EU",
        "date": "2024-07-03", "version": "document 11623/24, not binding", "url": "https://data.consilium.europa.eu/doc/document/ST-11623-2024-INIT/en/pdf"},
        [(f"Paragraph {n} | {h}", t) for n, (h, t) in best_practices(read("bp.txt")).items()])
    for name, case, date, title in [
        ("c-84-24", "62024CJ0084", "2026-03-12", "EU Court of Justice, C-84/24 EM System"),
        ("c-147-25", "62025CJ0147", "2026-09-03", "EU Court of Justice, C-147/25 Inter Rao Lietuva"),
    ]:
        write(name, {"title": title, "short": title.split(", ")[1].split(" ")[0], "kind": "ruling", "publisher": "Court of Justice of the EU", "date": date,
                     "version": "judgment", "url": EURLEX + case}, ruling(read(f"c_{case}.html")))
    write("awg", {
        "title": "Außenwirtschaftsgesetz (German Foreign Trade Act)", "short": "AWG", "kind": "law", "publisher": "Federal Republic of Germany", "date": "2026-12-26", "lang": "de",
        "version": "as published on 26 December 2026, sections 6a and 18", "url": "https://www.gesetze-im-internet.de/awg_2013/"},
        [("§ 6a Treuhandverwaltung", awg(read("awg__6a.html", "latin-1"))), ("§ 18 Strafvorschriften", awg(read("awg__18.html", "latin-1")))])


if __name__ == "__main__":
    main(sys.argv[1])
