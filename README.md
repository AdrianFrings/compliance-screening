# Compliance screening

Ask about a company: what it does, who owns it, and whether EU sanctions reach it. The tool works with real data, applies the EU's 50% rule and shows its sources and every step.

![The owner graph of one case](docs/graph.png)

Demo, not legal advice. The app runs locally and is not online yet.

## What it does
1. **Read the question:** a short AI call names the companies and what is needed (owners, business facts, rules).
2. **Match the name:** Cyrillic letters, legal forms, typos and look-alikes (Postgres with pg_trgm).
3. **Follow the owners:** one recursive SQL query, up to six steps.
4. **Collect the evidence:** revenue, staff, industry, holdings, public documents.
5. **Add up the shares:** plain code, never the AI. Only if the question is about sanctions.
6. **Find the rule:** two searches by meaning and keywords in EU regulations, guidance and court rulings. A small AI picks from the best 16 passages. Also only for sanctions.
7. **Ask the AI:** it answers from these sources. It can search again or look up another company.
8. **Check every claim:** code checks sources, numbers and names. Failed drafts go back to the AI.

There are also 13 practice cases: the visitor decides first whether a company's funds are frozen, then compares.

## Test results
**Same quality at about a tenth of the cost.** 40 questions stayed locked while the assistant was improved. Old and new version answered them twice each:

| | Before | After |
|---|---|---|
| Right answers | 88% | **89%** |
| Cost of 1,000 answers | $4.53 | **$0.49** |
| Typical time | 5.2 s | **3.3 s** |
| Slowest 5% take over | 17.3 s | **9.1 s** |

On 80 practice questions a cheap model (GPT-6 Luna) started at 75%, the strong one (GPT-6.1 Terra) at 89%. The cheap model reached 91% in three steps:
1. **Two searches, a small AI picks the passages (76%).** The right rule was found in 88% of cases instead of 67%.
2. **Every company the question means is looked up at once (85%).** This helped comparisons and follow-up questions.
3. **Clearer instructions for the answer (91%).** The model hedged too much and said "not found" too often.

With these changes six model settings scored between 91% and 95%, so cost and speed decided. Three ideas were left out: shorter search timeouts, more thinking time, and a second try by the strong model.

**How far to trust this:**
- Every expected answer was checked against the database or the legal text.
- Claude Haiku 5.5 grades. A second reading of 30 answers by Claude Opus agreed 25 times. The other five times the grader was too strict.
- The score of the same version can move by ten points between runs, so 88% and 89% are the same.
- The same author wrote the practice and the locked questions.
- After the first locked run one instruction was added (answer in the language of the question), because a regular test failed. The locked questions were then run again, and the table shows that run.

Tests of the single parts:

| Part | Simple version | Final version |
|---|---|---|
| Find a company | 10 of 26 | **25 of 26** |
| Find the rule | 16 of 24 | **23 of 24** |
| Judge the 13 cases | 9 of 13 | **13 of 13** |
| Answer questions | 28 of 41 | **40 of 41** |

The simple version is the obvious first attempt at each part. The mistakes of the final version are listed in the app under "How it works". The 13 cases and the rule questions were also used while building.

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
uv run python -m evals.run --save                             # live AI, about $0.10
uv run python -m evals.climb run NAME                         # 80 practice questions, about $0.05
uv run python -m evals.climb compare OLD NEW                  # question by question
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
