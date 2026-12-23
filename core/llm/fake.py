"""A deterministic stand-in for ``core.llm.embed``, for tests and CI: no model call.

Each word of the text adds ±1 at a dimension picked by its hash, then the vector is
normalised, so texts that share words lie close and the same text always gives the same
vector. Patch it in with ``monkeypatch.setattr(llm, "embed", fake.embed)``.
"""

import hashlib
import math
import re
from collections.abc import Sequence

DIMENSIONS = 3072
"""The ``embed`` alias's width, as ``chunk.embedding`` stores it."""


def vector(text: str) -> list[float]:
    out = [0.0] * DIMENSIONS
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
        n = int.from_bytes(digest)
        out[n % DIMENSIONS] += 1.0 if n >> 63 else -1.0
    norm = math.sqrt(sum(x * x for x in out)) or 1.0
    return [x / norm for x in out]


async def embed(texts: Sequence[str]) -> list[list[float]]:
    return [vector(t) for t in texts]
