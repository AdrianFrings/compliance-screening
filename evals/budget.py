"""Counts every AI call of the tests in data/spend.jsonl and refuses more once the limit is reached."""

import json

from server import ai, config

BOOK = config.DATA / "spend.jsonl"
LIMIT_USD = 5.00
RESERVE_USD = 0.02  # per call that is still running
_spent, _read, _open, _real, what = 0.0, 0, 0, ai._post, ""


def spent():
    """Reads what was added to the book since the last look, also by runs at the same time."""
    global _spent, _read
    if BOOK.exists():
        with BOOK.open("rb") as f:
            f.seek(_read)
            new = f.read()
        new = new[:new.rfind(b"\n") + 1]
        _read += len(new)
        _spent += sum(json.loads(x)["usd"] for x in new.splitlines())
    return _spent


async def _post(path, body, seconds):
    global _open
    if spent() + RESERVE_USD * (_open + 1) > LIMIT_USD:
        raise SystemExit(f"Stopped: ${spent():.2f} of ${LIMIT_USD:.2f} are spent.")
    _open += 1
    try:
        data = await _real(path, body, seconds)
        usd = (data.get("usage") or {}).get("cost") or 0.0
        with BOOK.open("a") as f:
            f.write(json.dumps({"what": what, "model": body["model"], "usd": usd}) + "\n")
        return data
    finally:
        _open -= 1


def watch(name):
    global what
    what, ai._post = name, _post
