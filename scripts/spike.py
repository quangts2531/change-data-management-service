"""Paced, replayable three-channel load. Only run on an isolated lab dataset."""

import argparse
import asyncio
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile
import resource
from time import process_time
from time import monotonic
from uuid import uuid4
from urllib.parse import urlsplit
import httpx
from cdms.config import url
from cdms.manage import products
from cdms.poll import scan
from cdms.store import Database
from cdms.workbooks import export


async def trial(inv, api, db, phases, interval=5):
    cpu_start = process_time()
    retries = Counter()
    expected = {}
    prefix = "sp" + uuid4().hex[:10] + "-"
    counts = Counter()
    durations = defaultdict(list)
    sources = {}
    started = {}
    errors = Counter()
    timeline = []
    first_seen = {}
    start = monotonic()
    intervals = defaultdict(list)

    async def record(channel, operation):
        t = monotonic()
        try:
            value = await operation
            counts[channel] += 1
            return value
        except Exception as exc:
            errors[channel + " " + type(exc).__name__] += 1
            return None
        finally:
            end = monotonic()
            durations[channel].append(end - t)
            intervals[channel].append((t - start, end - start))

    async def post(client, path, **kw):
        res = await client.post(path, **kw)
        res.raise_for_status()
        return res.json()

    async def batch(rows):
        async def emit(item):
            started[item["product_id"]] = monotonic()
            val = await record("source", post(inv, "/lab/products", json=item))
            if val:
                sources[val["product_id"]] = val

            return val

        result = await asyncio.gather(*(emit(item) for item in rows))
        accepted = [r for r in result if r]
        if accepted:
            await asyncio.gather(
                record(
                    "excel",
                    post(
                        api,
                        "/imports/products",
                        files={"file": ("batch.xlsx", export(accepted))},
                    ),
                ),
                *(
                    record("callback", post(api, "/webhooks/products", json=row))
                    for row in accepted
                ),
            )

    def observed():
        with db.transaction() as run:
            return run(
                "SELECT product_id,revision,name,quantity,entry_id FROM history WHERE product_id LIKE %s ORDER BY entry_id",
                (prefix + "%",),
            )

    stop = asyncio.Event()

    async def retry_pause(delay):
        retries["poll"] += 1
        await asyncio.sleep(delay)

    async def poller():
        while not stop.is_set():
            await record("poll", scan(inv, db, size=100, pause=retry_pause))
            try:
                await asyncio.wait_for(stop.wait(), interval)
            except TimeoutError:
                pass

    async def sample():
        while not stop.is_set():
            rows = await asyncio.to_thread(observed)
            for row in rows:
                first_seen.setdefault(row["product_id"], monotonic())
            timeline.append([round(monotonic() - start, 2), len(sources), len(rows)])
            await asyncio.sleep(1)

    poll = asyncio.create_task(poller())
    observer = asyncio.create_task(sample())
    jobs = []
    total = sum(rate * seconds for rate, seconds in phases)
    stream = iter(products(total, prefix=prefix))
    tick = 0
    for rate, seconds in phases:
        for _ in range(seconds):
            await asyncio.sleep(max(0, start + tick - monotonic()))
            if sum(not job.done() for job in jobs) >= 12:
                await asyncio.gather(*jobs)
                stop.set()
                await asyncio.gather(poll, observer)
                raise RuntimeError(
                    "Backlog exceeded twelve batches; load generation stopped"
                )
            batch_rows = [next(stream) for _ in range(rate)]
            expected.update(
                {row["product_id"]: {**row, "revision": 1} for row in batch_rows}
            )
            jobs.append(asyncio.create_task(batch(batch_rows)))
            tick += 1
    await asyncio.gather(*jobs)
    drain_start = monotonic()
    while (
        len(await asyncio.to_thread(observed)) < len(sources)
        and monotonic() - drain_start < 120
    ):
        await asyncio.sleep(0.2)
    drain_wait = monotonic() - drain_start
    stop.set()
    await asyncio.gather(poll, observer)
    rows = observed()
    for row in rows:
        first_seen.setdefault(row["product_id"], monotonic())
    keys = [r["product_id"] for r in rows]
    heads = {}
    with db.transaction() as run:
        heads = {
            r["product_id"]: r["watermark"]
            for r in run(
                "SELECT * FROM heads WHERE product_id LIKE %s", (prefix + "%",)
            )
        }
    bad = sum(
        any(
            r[k] != sources[r["product_id"]][k]
            for k in ("revision", "name", "quantity")
        )
        for r in rows
        if r["product_id"] in sources
    )

    def percentiles(values):
        ordered = sorted(values)
        return (
            {
                f"p{p}_ms": round(
                    1000 * ordered[round((len(ordered) - 1) * p / 100)], 2
                )
                for p in (50, 95, 99)
            }
            if values
            else {}
        )

    common = any(
        max(p[0], c[0], e[0]) < min(p[1], c[1], e[1])
        for p in intervals["poll"]
        for e in intervals["excel"]
        if max(p[0], e[0]) < min(p[1], e[1])
        for c in intervals["callback"]
    )
    return dict(
        prefix=prefix,
        target=total,
        source_accepted=len(sources),
        stored=len(rows),
        missing=len(set(sources) - set(keys)),
        extra=len(set(keys) - set(sources)),
        duplicate=len(keys) - len(set(keys)),
        wrong_payload=bad,
        wrong_head=sum(heads.get(k) != v["revision"] for k, v in sources.items()),
        phases=phases,
        source_mismatches=sum(expected[key] != sources.get(key) for key in expected),
        retries=dict(retries),
        driver_cpu_seconds=round(process_time() - cpu_start, 3),
        driver_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        successful_calls=dict(counts),
        errors=dict(errors),
        three_channel_overlap=common,
        total_s=round(monotonic() - start, 3),
        drain_wait_s=round(drain_wait, 3),
        latency={k: percentiles(v) for k, v in durations.items()},
        observed_commit_upper_bound=percentiles(
            [t - started[k] for k, t in first_seen.items()]
        ),
        observed_keys=len(first_seen),
        samples_seconds_sent_stored=timeline,
    )


async def main():
    args = argparse.ArgumentParser()
    args.add_argument("--offline", action="store_true")
    args.add_argument("--smoke", action="store_true")
    args.add_argument("--output", type=Path, required=True)
    opt = args.parse_args()
    phases = [(2, 2), (10, 3), (2, 2)] if opt.smoke else [(10, 30), (100, 15), (10, 30)]
    if opt.offline:
        from tests.harness import harness

        with tempfile.TemporaryDirectory() as path:
            async with harness(path) as (_, db, inv, api):
                result = await trial(inv, api, db, phases, 1 if opt.smoke else 5)
        result["transport"] = "ASGI; standalone PostgreSQL serializes writers"
    else:
        targets = [
            url("INVENTORY_URL", "http://127.0.0.1:18081"),
            url("CDMS_URL", "http://127.0.0.1:18080"),
        ]
        if any(
            urlsplit(v).hostname not in {"127.0.0.1", "localhost", "::1"}
            for v in targets
        ):
            raise ValueError("Load targets must be loopback")
        async with (
            httpx.AsyncClient(base_url=targets[0], timeout=30) as inv,
            httpx.AsyncClient(base_url=targets[1], timeout=30) as api,
        ):
            result = await trial(inv, api, Database("change"), phases)
        result["transport"] = "HTTP sockets; psycopg2"
    opt.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        {
            k: result[k]
            for k in [
                "target",
                "source_accepted",
                "stored",
                "duplicate",
                "missing",
                "errors",
                "total_s",
            ]
        }
    )
    if (
        result["source_accepted"] != result["target"]
        or result["errors"]
        or any(
            result[k]
            for k in (
                "duplicate",
                "missing",
                "extra",
                "wrong_payload",
                "wrong_head",
                "source_mismatches",
            )
        )
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    import sys

    if "--offline" in sys.argv:
        from tests.local_loop import run

        run(main())
    else:
        asyncio.run(main())
