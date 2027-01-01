# Sanctions screening

Pick a company and find out who is really behind it. The tool follows real ownership data, applies the EU's 50% rule and shows the evidence. The visitor decides.

**Status:** data import and ownership calculation work. Search, assistant and interface are not built yet.

Demo, not legal advice.

## Run it
```sh
uv sync
docker run -d --name screening-dev-db -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=screening \
  -p 127.0.0.1:5440:5432 pgvector/pgvector:pg17

uv run python -m pipeline.extract path/to/entities.ftm.json   # about 10 seconds
uv run python -m server.load
uv run pytest
uv run python checks/recount.py path/to/entities.ftm.json     # second calculation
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

## Files
| Path | Content |
|---|---|
| `pipeline/extract.py` | Raw file to four small tables |
| `server/ownership.py` | The 50% rule |
| `server/graph.py` | Finds the owners of one company, up to six steps |
| `checks/recount.py` | Separate second calculation from the raw file |
| `cases/` | The 13 prepared cases, and companies added by hand |
