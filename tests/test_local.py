import asyncio
import time

from server import local


def test_the_model_is_loaded_once(monkeypatch):
    """Two first questions at the same time must not load it twice: that took all the memory of the server."""
    loads = []

    @local.cache
    def model():
        loads.append(1)
        time.sleep(0.05)

    monkeypatch.setattr(local, "_model", model)
    monkeypatch.setattr(local, "_vector", lambda text: [local._model(), text][1:])

    async def ask():
        return await asyncio.gather(*(local.embed([str(n)]) for n in range(5)))

    assert asyncio.run(ask()) == [[[str(n)]] for n in range(5)] and loads == [1]
