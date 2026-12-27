"""Web server: the API and the built web app."""

import asyncio
import json
import re
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from server import assistant, config, limits, local, names, profile, screen, search

DIST = config.ROOT / "web/dist"
RESULTS = config.ROOT / "evals/results.json"
IMPROVEMENT = config.ROOT / "evals/improvement.json"
RECORDED = config.ROOT / "cases/findings.json"
COOKIE = "screening_visitor"


@asynccontextmanager
async def lifespan(app):
    await search.pool.open(wait=True, timeout=60)
    app.state.recorded = json.loads(RECORDED.read_text())["findings"] if RECORDED.exists() else {}
    row = (await search.rows("""SELECT (SELECT count(*) FROM entity WHERE kind = 'company') AS companies, (SELECT count(*) FROM link) AS links,
                                (SELECT count(*) FROM entity WHERE frozen) AS listed, (SELECT count(*) FROM document) AS documents, (SELECT count(*) FROM passage) AS passages"""))[0]
    app.state.counts = row
    if config.EMBED_FOLDER:
        await local.embed(["query: ready"])  # loads the model before the first visitor
    yield
    await search.pool.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def headers(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > 40_000:
        return JSONResponse({"detail": "Too large"}, 413)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/world")
async def world():
    live = bool(config.API_KEY) and not await limits.day_is_used_up()
    labels = {r["id"]: r["label"] for r in await search.rows("SELECT id, label FROM entity WHERE id = ANY(%s)", ([c["id"] for c in screen.CASES],))}
    return {"date": config.SNAPSHOT.isoformat(), "live": live, "model": config.MODEL, "counts": app.state.counts,
            "cases": [{"n": c["n"], "id": c["id"], "name": c["name"], "label": labels[c["id"]], "country": c["country"]} for c in screen.CASES]}


Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


@app.get("/api/search")
async def find(q: Query):
    return [{"id": r["id"], "label": r["label"], "name": r["name"], "countries": r["countries"].split(",") if r["countries"] else [], "person": r["kind"] == "person",
             "exact": r["exact"], "match": r["match"], "has_owners": r["has_owners"]} for r in await search.companies(q, 8)]


@app.get("/api/company")
async def company(id: Annotated[str, StringConstraints(max_length=200)]):
    s = await screen.screen(id)
    if not s:
        raise HTTPException(404)
    written = screen.CASE_OF.get(id, {}).get("name") or s.entities[id]["name"]
    spellings = [r["name"] for r in await search.rows("SELECT DISTINCT name FROM alias WHERE entity = %s ORDER BY name", (id,))]
    alike = [c for c in await search.companies(s.name, 8) if c["id"] != id and names.plain(c["label"]) and c["match"] > 0.75]
    return {"id": id, "label": s.name, "written": written, "countries": (s.entities[id]["countries"] or "").split(",") if s.entities[id]["countries"] else [],
            "graph": await screen.graph(s), "profile": await profile.card(id), "steps": [
                {"n": 1, "kind": "match", "text": "Matching the name", "done": True, "data": {
                    "query": written, "plain": names.plain(written), "spellings": len(spellings), "hits": [{"name": s.name, "country": s.entities[id]["countries"], "chosen": True},
                    *({"name": c["label"], "country": c["countries"], "match": c["match"], "listed": c["frozen"]} for c in alike[:4])]}},
                {"n": 2, "kind": "owners", "text": "Following the owners", "done": True, "data": screen.owners_step(s)}]}


class Turn(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=4000)


class Ask(BaseModel):
    company: str | None = Field(default=None, max_length=200)  # empty: the question names it
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)] | None = None  # empty: write the findings
    history: list[Turn] = Field(default=[], max_length=3)


def event(name, data):
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def short(outcome, text):
    return {"text": text, "outcome": outcome, "sources": [], "seconds": 0, "cost_usd": 0}


@app.post("/api/ask")
async def ask(body: Ask, request: Request):
    if not body.company and not body.question:
        raise HTTPException(422)
    cookie = request.cookies.get(COOKIE, "")
    visitor = cookie if re.fullmatch(r"[A-Za-z0-9_-]{22,43}", cookie) else secrets.token_urlsafe(24)
    address = await limits.address_key(
        (request.headers.get("cf-connecting-ip") if config.TRUST_PROXY else None) or (request.client.host if request.client else "unknown"))

    async def run():
        recorded = app.state.recorded.get(body.company) if not body.question else None
        if recorded:
            for step in recorded["steps"]:
                yield event("step", step)
            yield event("answer", {**recorded["reply"], "recorded": True})
            return
        if limits.too_fast(address):
            yield event("answer", short("limit", "That was a lot of questions in one minute. Please wait a moment."))
            return
        if not config.API_KEY:
            yield event("answer", short("limit", "The AI is switched off at the moment. The prepared cases, the search and the graphs still work."))
            return
        try:
            await limits.reserve(visitor, address)
        except limits.Reached as e:
            whose = "Today's AI budget is used up." if str(e) == "day" else "You've used up your AI budget."
            yield event("answer", short("limit", f"{whose} The prepared cases, the search and the graphs still work."))
            return
        cost = config.RESERVE_USD  # kept if the visitor leaves before the real cost is known
        try:
            s = await screen.screen(body.company) if body.company else None
            if body.company and not s:
                cost = 0
                yield event("answer", short("error", "This company is not in the data."))
                return
            async for kind, data in assistant.run(s, body.question, [t.model_dump() for t in body.history]):
                if kind != "reply":
                    yield event(kind, data)
                    continue
                cost = data["cost_usd"]
                data.pop("_seen")
                yield event("answer", data)
        except Exception as e:  # the stream must always end with an answer; never log the question
            print("answer failed:", type(e).__name__, flush=True)
            yield event("answer", short("error", "Something went wrong. Please try again."))
        finally:
            await asyncio.shield(limits.settle(visitor, address, cost))

    response = StreamingResponse(run(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
    if visitor != cookie:
        response.set_cookie(COOKIE, visitor, max_age=180 * 86400, httponly=True, samesite="lax", secure=config.TRUST_PROXY)
    return response


@app.get("/api/document")
async def document(id: Annotated[str, StringConstraints(max_length=200)]):
    found = await search.rows("SELECT * FROM document WHERE id = %s", (id,))
    if not found:
        raise HTTPException(404)
    d = found[0]
    parts = await search.rows("SELECT id, place, body FROM passage WHERE document = %s ORDER BY id", (id,))
    return {k: d[k] for k in ("id", "title", "kind", "publisher", "date", "version", "url")} | {"parts": parts}


@app.get("/api/results")
async def results():
    if not RESULTS.exists():
        raise HTTPException(404)
    return json.loads(RESULTS.read_text()) | {"improvement": json.loads(IMPROVEMENT.read_text())}


@app.get("/api/health")
async def health():
    return {"ok": app.state.counts["companies"] > 0}


@app.get("/{path:path}")
async def web(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    file = (DIST / path).resolve()
    if path and file.is_relative_to(DIST.resolve()) and file.is_file():
        return FileResponse(file, headers={"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None)
    if not (DIST / "index.html").exists():
        raise HTTPException(404)
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
