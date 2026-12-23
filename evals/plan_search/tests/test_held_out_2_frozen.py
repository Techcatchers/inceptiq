"""``held_out_2.yaml`` is ADR 0016 §7's fresh held-out set, frozen on 20 Nov after the
user reviewed it. It is never read while tuning and runs once; an edit must fail here
so nobody tunes on it unnoticed."""

import hashlib
from pathlib import Path

FROZEN = "2d40f78ddefe88f5e65500c75e8d44e2d9cae4431d1e99524d956564ebd38d58"


def test_the_fresh_held_out_set_is_unchanged() -> None:
    path = Path(__file__).parents[1] / "held_out_2.yaml"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == FROZEN
