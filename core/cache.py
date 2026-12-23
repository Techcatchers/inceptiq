"""Cache facade (PRD 13 §3): in-process TTL caches. The only module that imports cachetools.

Use ``TTLCache[K, V](maxsize=..., ttl=...)``: a dict whose entries expire ``ttl`` seconds
after they're written.
"""

from cachetools import TTLCache

__all__ = ["TTLCache"]
