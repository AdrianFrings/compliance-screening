"""Calls to OpenRouter: answers and embeddings. Only providers that neither store nor train on the text."""

import asyncio

import httpx

from server import config

PRIVATE = {"zdr": True, "data_collection": "deny"}
_client = None


class AIError(Exception):
    pass


async def _post(path, body, seconds):
    global _client
    if not config.API_KEY:
        raise AIError("no API key")
    if _client is None:
        _client = httpx.AsyncClient(base_url="https://openrouter.ai/api/v1")
    for attempt in range(3):
        try:
            r = await _client.post(path, json=body, timeout=seconds, headers={"Authorization": f"Bearer {config.API_KEY}"})
            data = r.json()
        except (httpx.HTTPError, ValueError) as e:
            error, again = type(e).__name__, True
        else:
            if r.status_code == 200 and "error" not in data:
                return data
            error = f"{r.status_code} {data.get('error', {}).get('message', '')}"[:300]
            again = r.status_code in (408, 429, 500, 502, 503) or r.status_code == 200
        if not again:
            break
        await asyncio.sleep(1 + 2 * attempt)
    raise AIError(error)


async def chat(messages, tools, model=None, effort="low", usage=None):
    """One model turn. Returns (message, cost in US dollars) and notes the tokens in usage."""
    data = await _post("/chat/completions", {
        "model": model or config.MODEL, "messages": messages, "tools": tools, "tool_choice": "auto",
        "max_tokens": 2500, "reasoning": {"effort": effort}, "provider": {**PRIVATE, "require_parameters": True},
    }, 45)
    if not data.get("choices"):
        raise AIError("empty answer")
    used = data.get("usage") or {}
    if usage is not None:
        usage.update(read=used.get("prompt_tokens") or 0, written=used.get("completion_tokens") or 0, cached=(used.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    return data["choices"][0]["message"], used.get("cost") or 0.0


async def embed(texts, model=None):
    data = await _post("/embeddings", {"model": model or config.EMBED_MODEL, "input": texts, "provider": PRIVATE}, 40)
    return [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]
