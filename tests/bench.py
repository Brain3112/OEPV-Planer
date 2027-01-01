# SPDX-License-Identifier: EUPL-1.2
"""Synthetic local benchmark. No sockets."""

import asyncio
import time
import tracemalloc
from unittest.mock import patch

from test_core import s


class Mock:
    status = 200

    def __init__(self, n):
        self.body = b"<timetable>" + b'<s id="1"><dp cs="c"/></s>' * n + b"</timetable>"
        self.content = self
        self.calls = 0

    async def iter_chunked(self, n):
        yield self.body

    def get(self, *a, **kw):
        self.calls += 1
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


async def run(count=2000):
    api = Mock(count)
    svc = s.Service(api, "test@example.org", s.Log([], lambda: None))
    with patch.object(s, "unpack", wraps=s.unpack) as spy:
        tracemalloc.start()
        start = time.perf_counter()

        def fetch():
            return svc.fetch("fchg/1234567", {}, "xml")

        await asyncio.gather(*(fetch() for _ in range(20)))
        for _ in range(5):
            await fetch()
        print(
            "bytes",
            len(api.body),
            "loads",
            api.calls,
            "parses",
            spy.call_count,
            "ms",
            round((time.perf_counter() - start) * 1000),
            "peak KiB",
            tracemalloc.get_traced_memory()[1] // 1024,
        )
        tracemalloc.stop()
        assert api.calls == 1
        assert spy.call_count == (1 if len(api.body) <= s.XML_INPUT_BUDGET else 6)
        await svc.fetch("fchg/1234567", {}, "xml", True)
        assert api.calls == 2


if __name__ == "__main__":
    for n in (2000, 5000, 11000):
        asyncio.run(run(n))
