"""``python -m core.worker``: see ``core.worker.main``, and ``core.worker.health`` for
``--check``. Each is imported only when it runs, so the check stays cheap."""

import asyncio
import sys

if "--check" in sys.argv:
    from core.worker.health import check

    sys.exit(asyncio.run(check()))

from core.worker.main import main

sys.exit(asyncio.run(main()))
