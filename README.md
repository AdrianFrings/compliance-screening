# Compliance screening

Ask about a company: what it does, who owns it, and whether EU sanctions reach it. The tool works with real ownership and legal data, applies the EU's 50% rule deterministically in code, and shows its sources and every reasoning step.

**Live demo:** [screening.adrianfrings.com](https://screening.adrianfrings.com) *(demo, not legal advice)*

| Highlight | Detail |
|---|---|
| **Held-out accuracy** | **89%** (94% dev) across real OpenSanctions ownership chains & EU law |
| **Cost & latency** | **$0.49 / 1,000 answers** (down **9x** from $4.53) · **3.3s p50** (search 0.9s with 8-bit ONNX) |
| **Verification** | Deterministic EU 50% ownership math + post-generation claim/verdict checks (caught 10/32 flawed live drafts) |
| **Stack & hygiene** | FastAPI, PostgreSQL (`pgvector` + `pg_trgm`), React/TypeScript, Docker Compose, **138 pytest tests**, Ruff, GitHub Actions CI |

![An answer with sources, owner graph and steps](docs/answer.png)

## What it does
1. **Read the question:** a short AI call names the companies and what is needed (owners, business facts, rules).
2. **Match the name:** Cyrillic letters, legal forms, typos and look-alikes (Postgres with pg_trgm).
3. **Follow the owners:** one recursive SQL query, up to six steps.
4. **Collect the evidence:** revenue, staff, industry, holdings, public documents.
5. **Add up the shares:** plain code, never the AI. Only if the question is about sanctions.
6. **Find the rule:** two searches by meaning and keywords in EU regulations, guidance and court rulings. A small AI picks from the best 20 passages. Also only for sanctions.
7. **Ask the AI:** it answers from these sources. It can search again or look up another company.
8. **Check every claim:** code checks sources, numbers and names. Failed drafts go back to the AI.

There are also 13 example cases: the visitor decides first whether a company's funds are frozen, then compares.

## Test results
40 held-out questions, two runs per version. Before: baseline pipeline with GPT-6.1 Terra. Now: pipeline after the first round with GPT-6 Luna. Paired sign test on accuracy: 6 questions better, 5 worse, p = 1.00.

| | Before | Now |
|---|---|---|
| Accuracy | 88% | **89%** |
| Cost per 1,000 answers | $4.53 | **$0.49** |
| Latency p50 / p95 | 5.2 / 17.3 s | **3.3 / 9.1 s** |

Pipeline changes on 80 development questions, two or three runs each:

| Configuration | Accuracy | Retrieval hit rate | $ per 1,000 |
|---|---|---|---|
| Baseline, GPT-6.1 Terra: tool-calling loop, one rewritten query, hybrid search (e5-large + BM25, RRF k = 20), top 5 | 89% | 81% | 4.27 |
| Baseline, GPT-6 Luna: only the model changed | 75% | 67% | 0.34 |
| + Query fusion and LLM reranking: question and legal query searched separately, top 16 reranked, up to 4 kept | 76% | 88% | 0.47 |
| + Multi-entity query planning: up to three companies, references resolved from the last two turns | 85% | 90% | 0.45 |
| + Answer prompt: every link with its share, the supported conclusion, `not_found` only if no source answers any part | 91% | 97% | 0.45 |
| + Entity ranking and name check | 91% | 92% | 0.43 |

Luna from baseline to last row: 28 questions better, 3 worse, p < 0.001. No single pipeline change is significant on its own.

Rejected: embedding timeout of 2.5 s (86%), reasoning effort medium (91%, $0.71), cascade to Terra after `not_found` or a failed check (91%, $0.62).

### Second round
40 new held-out questions, written before the changes, four runs per version: accuracy 91% before and 91% after (4 better, 7 worse, p = 0.55). The 80 development questions went from 91% to 94% (p = 0.55). The round removed single failures. It did not raise the average.

| Change | Effect |
|---|---|
| Verdict check: a draft whose first word contradicts the 50% calculation goes back to the model (added after the held-out runs) | 9 of 2,018 recorded answers flagged, all with a wrong first word. Live: 10 of 32 drafts caught, no wrong verdict left |
| Local embeddings: e5-large as 8-bit ONNX on two server cores | Search step p50 from 1.9 to 0.9 s, total p50 unchanged at 3.4 s |
| 20 instead of 16 candidates for the reranker | Reference passage among them: 125 instead of 122 of 129 |
| Richer context: country of owners, regulation and date of their listing | Cost per 1,000 answers from $0.35 to $0.42 |

Rejected: notes before the answer (92%, without them 94%), a second legal query (124 instead of 125 of 129), local rerankers (77 to 80 of 89 hits, Luna 85).

Limits:
- Claude Haiku 5.5 grades with a reference answer. A second reading by Claude Opus agreed on 25 of 30 answers; the five others were rejected by the grader.
- The unchanged Luna baseline ranged from 66% to 80% over three runs.
- Development and held-out questions have the same author.
- The held-out questions ran twice on the new pipeline: 90% first, then 89% after one instruction was added because a German question had been answered in English. The table shows the second run.

Component tests:

| Component | Baseline | Now |
|---|---|---|
| Entity matching | 10 of 26 | **26 of 26** |
| Rule retrieval, five runs | 16 of 24 | **23 to 24 of 24** |
| Case verdicts | 9 of 13 | **13 of 13** |
| Regression questions | 28 of 41 | **40 of 41** |

The 13 cases and the rule questions were also used during development.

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
Tests & CI:
```sh
make check                                                    # ruff + pytest (138 tests) + web build
uv run pytest
uv run python -m evals.run --save                             # live AI, about $0.10
uv run python -m evals.climb run NAME                         # 80 practice questions, about $0.05
uv run python -m evals.climb compare OLD NEW                  # question by question
uv run python -m evals.cases --save                           # records the findings of the 13 cases
uv run python checks/recount.py path/to/entities.ftm.json     # second calculation from the raw file
```
The raw file is the OpenSanctions "default" collection of 26 December 2026 (`entities.ftm.json`, 2.6 GB). It is not in Git. Its licence is CC BY-NC 4.0.

## Run it on a server
Two containers with fixed limits (app 1.5 GB, database 768 MB). The app listens on `127.0.0.1:8095` only, the database is not reachable from outside.
```sh
# next to compose.yaml: .env with DB_PASSWORD and APP_DB_PASSWORD, secrets/openrouter_key (readable for user 10001),
# data/ from the import, and models/e5 with model.onnx and tokenizer.json:
#   huggingface.co/intfloat/multilingual-e5-large, onnx/model_qint8_avx512_vnni.onnx (needs AVX-512 VNNI)
docker compose build app
docker compose up -d db
docker compose run --rm tools python -m server.load           # about 90 seconds on two cores
docker compose up -d app
ssh -L 8095:127.0.0.1:8095 SERVER                             # then open http://localhost:8095
```
Without `EMBED_FOLDER` the vectors come from OpenRouter.

For a public address put `COMPOSE_FILE=compose.yaml:compose.public.yaml` into `.env`. This connects the app to the reverse proxy (host `screening`, port 8000) and reads visitor addresses from Cloudflare. The proxy entry is `deploy/proxy.conf`. It accepts requests from Cloudflare only.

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
- **Matched by official number** (LEI or Russian register number), never by a name search. That gives about 3,450 companies. Four companies of the example cases were matched by hand (`cases/wikidata.yaml`).
- **About 110 well-known companies** were checked by hand and are linked to a fixed Wikidata entry (`cases/wellknown.yaml`). Many are in no ownership register of the collection, so their answers say that no owners are recorded.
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
