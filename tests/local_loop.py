"""Bound selector sleeps on restricted hosts where executor wakeups are lost."""

import asyncio
import selectors


class BoundedSelector(selectors.DefaultSelector):
    def select(self, timeout=None):
        return super().select(min(timeout, 0.002) if timeout is not None else 0.002)


def run(coroutine):
    def loop_factory():
        return asyncio.SelectorEventLoop(BoundedSelector())

    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(coroutine)
