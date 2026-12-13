import argparse
import asyncio
import logging
import os
from collections import Counter
import httpx
import psycopg2
from .config import positive, url
from .model import Snapshot
from .store import Database, save

log = logging.getLogger("poll")


async def scan(client, db, size=10, attempts=3, pause=asyncio.sleep):
    cursor = ""
    counts = Counter()
    while True:
        for attempt in range(attempts):
            try:
                response = await client.get(
                    "/lab/products", params={"after": cursor, "limit": size}
                )
                response.raise_for_status()
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code < 500
                ):
                    raise
                if attempt + 1 == attempts:
                    raise
                await pause(0.1 * 2**attempt)
        data = response.json()
        rows = [Snapshot.model_validate(row) for row in data["items"]]
        nxt = data["next"]
        if nxt is not None and (
            not rows or nxt == cursor or nxt != rows[-1].product_id
        ):
            raise ValueError("Invalid page cursor")
        # Source uses C collation, matching Unicode code point order for UTF-8.
        keys = [item.product_id for item in rows]
        if any(b <= a for a, b in zip([cursor] + keys, keys)):
            raise ValueError("Non-increasing product keys")
        for item in rows:
            outcome = await asyncio.to_thread(save, db, item)
            if outcome == "conflict":
                raise ValueError(f"Revision conflict at {item.product_id}")
            counts[outcome] += 1
        if nxt is None:
            return dict(counts)
        cursor = nxt


async def worker(once=False):
    interval = positive("POLL_SECONDS", 5)
    db = Database("change")
    async with httpx.AsyncClient(
        base_url=url("INVENTORY_URL", "http://127.0.0.1:18081"),
        timeout=positive("TIMEOUT_SECONDS", 5),
    ) as client:
        size = positive("PAGE_SIZE", 10, 500)
        attempts = positive("ATTEMPTS", 3)
        if once:
            log.info("scan complete %s", await scan(client, db, size, attempts))
        else:
            await scheduled(client, db, interval, size, attempts)


async def scheduled(client, db, interval, size, attempts, pause=asyncio.sleep):
    while True:
        try:
            counts = await scan(client, db, size, attempts)
            log.info("scan complete %s", counts)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, psycopg2.Error):
            log.exception("scan failed; next cycle starts from first key")
        await pause(interval)


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--once", action="store_true", help="Scan the current inventory and exit"
    )
    asyncio.run(worker(parser.parse_args().once))
