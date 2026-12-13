"""Isolated ASGI applications backed by two persistent PostgreSQL instances."""

from contextlib import asynccontextmanager
import httpx
from cdms.api import application
from tests.standalone import Standalone


@asynccontextmanager
async def harness(root):
    source = Standalone(root, "source")
    change = Standalone(root, "change")
    try:
        source.migrate()
        change.migrate()
        async with httpx.AsyncClient(
            base_url="http://inventory",
            transport=httpx.ASGITransport(app=application("source", source)),
        ) as inv:
            async with httpx.AsyncClient(
                base_url="http://cdms",
                transport=httpx.ASGITransport(app=application("change", change)),
            ) as api:
                yield source, change, inv, api
    finally:
        source.close()
        change.close()
