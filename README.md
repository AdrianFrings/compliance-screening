# Compliance screening

Ask about a company: what it does, who owns it, and whether EU sanctions reach it. The tool works with real data, applies the EU's 50% rule and shows its sources and every step.

![The owner graph of one case](docs/graph.png)

Demo, not legal advice. The app runs locally and is not online yet.

## What it does
1. **Read the question:** a short AI call names the company and what is needed (owners, business facts, rules).
2. **Match the name:** Cyrillic letters, legal forms, typos and look-alikes (Postgres with pg_trgm).
3. **Follow the owners:** one recursive SQL query, up to six steps.
4. **Collect the evidence:** revenue, staff, industry, holdings, public documents.
5. **Add up the shares:** plain code, never the AI. Only if the question is about sanctions.
6. **Find the rule:** search by meaning and keywords in EU regulations, guidance and court rulings. Also only for sanctions.
7. **Ask the AI:** it answers from these sources. It can search again or look up another company.
8. **Check every claim:** code checks sources, numbers and names. Failed drafts go back to the AI.

There are also 13 practice cases: the visitor decides first whether a company's funds are frozen, then compares.

## Test results
| Part | Simple version | Final version |
|---|---|---|
| Find a company | 10 of 26 | **25 of 26** |
| Find the rule | 16 of 24 | **20 of 24** |
| Judge the 13 cases | 9 of 13 | **13 of 13** |
| Answer questions | 32 of 41 | **40 of 41** |

The simple version is the obvious first attempt at each part. The mistakes of the final version are listed in the app under "How it works". The 13 cases were used while building, the questions for the rule search were written after it was finished.

What the tests changed: the first keyword search made the rule search worse than searching by meaning alone. BM25 and AI-written everyday questions for each legal passage fixed that. The first run with business questions scored 37 of 41. It showed that the name check rejected correct German answers, because German capitalises every noun. That bug, one prompt line and two unfair scoring patterns were fixed before the final run.

## Run it
```sh
uv sync
docker run -d --name screening-dev-db -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=screening \
  -p 127.0.0.1:5440:5432 pgvector/pgvector:pg17
export OPENROUTER_API_KEY_FILE=path/to/key

uv run python -m pipeline.extract path/to/entities.ftm.json   # about 10 seconds
uv run python -m pipeline.facts                               # Wikidata and Wikipedia, about 15 minutes, can be interrupted
uv run python -m pipeline.summaries                           # AI shortens the introductions, about $0.80
uv run python -m server.load                                  # about 30 seconds, more the first time
cd web && npm install && npm run build && cd ..
uv run uvicorn server.main:app --port 8091
```
Tests:
```sh
uv run pytest
uv run python -m evals.run --save                             # live AI, about $0.30
uv run python -m evals.cases --save                           # records the findings of the 13 cases
uv run python checks/recount.py path/to/entities.ftm.json     # second calculation from the raw file
```
The raw file is the OpenSanctions "default" collection of 26 December 2026 (`entities.ftm.json`, 2.6 GB). It is not in Git. Its licence is CC BY-NC 4.0.

## How the calculation works
- **50% or more counts.** Shares of several listed owners are added up.
- **Shares are not multiplied along the chain.** A company that counts as owned passes its whole share on.
- **Missing information is never an all-clear.** "No owners recorded" and "share unknown" are separate results.
- **Ranges count with their lower end**, for example 75 for "75% or more".

## What the import does
- **Names:** people who are not on an EU asset-freeze list lose their name and ID before anything is stored. The database refuses them as well.
- **EU list:** the EU's downloadable list lags behind. New entries come from the Official Journal data, such as those of 17 December 2026. Freezes that are over a year old and missing from the EU's list are not used.
- **Duplicates:** the same link from several sources counts once.

## Company facts
- **Matched by official number only** (LEI or Russian register number), never by name. That gives about 3,450 companies. Four practice companies were matched by hand (`cases/wikidata.yaml`).
- **Figures always carry a year.** Entries that can't be right, such as a revenue of 16 yuan, are left out.
- **No names of people.** The AI shortens the Wikipedia introductions without them, and code checks every number and name against the original.
- Wikidata is CC0, Wikipedia is CC BY-SA 4.0. Each text links to its article.

## Files
| Path | Content |
|---|---|
| `pipeline/` | Raw file to small tables, company facts, legal texts, everyday questions |
| `library/` | The legal texts, as Markdown |
| `server/ownership.py`, `graph.py` | The 50% rule, and the owners of one company |
| `server/names.py`, `search.py` | Name matching, search in companies and texts |
| `server/profile.py` | Business facts and holdings of a company |
| `server/assistant.py`, `verify.py` | The AI's work, and the check of every claim |
| `server/main.py`, `limits.py` | Web server, spending limits |
| `web/` | The page (React, own SVG graph) |
| `cases/` | The 13 prepared cases, notes from public documents, recorded findings |
| `evals/` | Test questions, comparison with the simple version, results |
| `checks/recount.py` | Separate second calculation from the raw file |
