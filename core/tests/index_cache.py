"""The code index's cache for unit tests (ADR 0018 task 6): ``index_store`` configured
on a temporary cache and a bucket that holds nothing, so a test reads only what it
seeded (a hit never calls the bucket) and a miss is ``IndexMissing``. No emulator.

    use_cache(tmp)                                   the cache, at tmp/index-cache
    seed(tree, nodes, project, connection, ref, sha) text.db built where fetch finds it
"""

from collections.abc import Sequence
from pathlib import Path
from typing import cast

from core import codetext, index_store
from core.blobs import BlobMissing, Bucket
from core.indexer import IndexedNode


class EmptyBucket:
    """A bucket with no objects that accepts every upload and keeps none."""

    def __init__(self) -> None:
        self.put: list[str] = []

    def check(self) -> None:
        return None

    def put_file(self, name: str, src: Path) -> bool:
        del src
        self.put.append(name)
        return True

    def get_file(self, name: str, dest: Path) -> int:
        del name, dest
        raise BlobMissing

    def exists(self, name: str) -> bool:
        return name in self.put

    def delete_prefix(self, prefix: str) -> int:
        gone = [n for n in self.put if n.startswith(prefix)]
        self.put = [n for n in self.put if n not in gone]
        return len(gone)


def use_cache(tmp: Path) -> EmptyBucket:
    cache = tmp / "index-cache"
    cache.mkdir(exist_ok=True)
    bucket = EmptyBucket()
    index_store.configure(cast("Bucket", bucket), cache)
    return bucket


def seed(
    tree: Path,
    nodes: Sequence[IndexedNode],
    project_id: object,
    connection_id: object,
    ref: str,
    sha: str,
) -> Path:
    """Build ``tree``'s ``text.db`` at its cached path, as a sync's store leaves it."""
    dest = index_store.cached_path(str(project_id), str(connection_id), ref, sha)
    dest.parent.mkdir(parents=True, exist_ok=True)
    codetext.build(tree, dest, nodes)
    return dest
