"""The embedding model on this machine: multilingual-e5-large as 8-bit ONNX. About 70 ms per question on two server cores.

The vectors of the library come from the full model. The 8-bit version is close enough to search in them (cosine above 0.99).
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from server import config

_worker = ThreadPoolExecutor(1)  # one at a time: the model is loaded once and uses both cores itself


@cache
def _model():
    import onnxruntime
    from tokenizers import Tokenizer

    folder, options = Path(config.EMBED_FOLDER), onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2
    options.enable_cpu_mem_arena = False  # keeps the memory flat
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(512)
    return onnxruntime.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]), tokenizer


def _vector(text):
    import numpy as np

    session, tokenizer = _model()
    ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
    given = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)}
    states = session.run(None, {i.name: given[i.name] for i in session.get_inputs()})[0][0]
    mean = states.mean(axis=0)
    return (mean / np.linalg.norm(mean)).tolist()


async def embed(texts):
    """In a thread, so that the server keeps answering."""
    loop = asyncio.get_running_loop()
    return [await loop.run_in_executor(_worker, _vector, t) for t in texts]
