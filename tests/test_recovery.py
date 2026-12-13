import asyncio
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import psycopg2
import pytest
from cdms.api import application
from cdms.manage import products
from cdms.poll import scan, scheduled
from cdms.store import Database, save
from cdms.workbooks import export
from clients.send import deliver
from tests.harness import harness
from tests.local_loop import run
from tests.test_core import records, snap
from tests.standalone import Standalone


class LoseFirstResponse(httpx.AsyncBaseTransport):
    def __init__(self, app):
        self.inner = httpx.ASGITransport(app=app)
        self.responses = 0

    async def handle_async_request(self, request):
        reply = await self.inner.handle_async_request(request)
        self.responses += 1
        if self.responses == 1:
            assert reply.status_code == 200
            raise httpx.ReadTimeout(
                "reply lost after application committed", request=request
            )
        return reply


def test_lost_reply_and_partial_file(tmp_path, monkeypatch):
    async def exercise():
        async with harness(tmp_path) as (_, db, inv, api):
            transport = LoseFirstResponse(application("change", db))
            async with httpx.AsyncClient(
                base_url="http://lab", transport=transport
            ) as client:
                path = tmp_path / "pending.json"
                path.write_text(snap().model_dump_json())
                assert (await deliver(client, path, "callback"))[
                    "outcome"
                ] == "duplicate"
            assert transport.responses == 2 and len(records(db, "history")) == 1
            from cdms import api as module

            def unavailable(db, item):
                if item.product_id == "003":
                    raise psycopg2.OperationalError("test outage")
                return save(db, item)

            file = {
                "file": (
                    "valid.xlsx",
                    export([snap("002").model_dump(), snap("003").model_dump()]),
                )
            }
            with monkeypatch.context() as ctx:
                ctx.setattr(module, "save", unavailable)
                assert (
                    await api.post("/imports/products", files=file)
                ).status_code == 503
            assert len(records(db, "history")) == 2
            assert (await api.post("/imports/products", files=file)).json()[
                "counts"
            ] == {"duplicate": 1, "new": 1}

    run(exercise())


def test_periodic_restart(tmp_path, caplog):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            source.close()
            cycle = 0

            class Done(Exception):
                pass

            async def tick(seconds):
                nonlocal cycle
                cycle += 1
                if cycle == 1:
                    source.start()
                    await inv.post(
                        "/lab/products",
                        json={"product_id": "k", "name": "Book", "quantity": 0},
                    )
                if cycle == 3:
                    raise Done()

            with pytest.raises(Done):
                await scheduled(inv, db, 0.001, 10, 1, tick)
            assert len(records(db, "history")) == 1 and cycle == 3

    run(exercise())


def test_page_restart_boundaries(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):

            async def add(key):
                return await inv.post(
                    "/lab/products",
                    json={"product_id": key, "name": "N", "quantity": 0},
                )

            for k in ["B", "D", "F", "H"]:
                await add(k)
            calls = 0

            async def interrupt(request):
                nonlocal calls
                calls += 1
                if calls == 2:
                    await add("A")
                    await add("E")
                    raise httpx.ReadTimeout("lost page")
                return await inv.get(request.url.path, params=request.url.params)

            async with httpx.AsyncClient(
                base_url="http://test", transport=httpx.MockTransport(interrupt)
            ) as client:
                with pytest.raises(httpx.ReadTimeout):
                    await scan(client, db, size=2, attempts=1)
            assert len(records(db, "history")) == 2
            assert (await scan(inv, db, size=2)) == {"new": 4, "duplicate": 2}
            assert len(records(db, "history")) == 6

    run(exercise())


def test_failure_of_all_engines(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            await inv.post(
                "/lab/products", json={"product_id": "001", "name": "A", "quantity": 0}
            )
            await scan(inv, db)
            # Terminate both lab-only engines, reconstruct the ASGI apps and clients.
            for engine in (db, source):
                engine.process.kill()
                engine.process.wait(timeout=10)
                engine.close()
        async with harness(tmp_path) as (source, db, inv, api):
            assert (await scan(inv, db)) == {"duplicate": 1}
            assert (
                await api.post("/webhooks/products", json=snap().model_dump())
            ).json()["outcome"] == "duplicate"
            assert len(records(db, "history")) == 1

    run(exercise())


def test_process_crash_before_commit(tmp_path):
    db = Standalone(tmp_path, "change")
    try:
        db.migrate()

        def kill():
            db.process.kill()
            db.process.wait(timeout=10)
            raise InterruptedError()

        with pytest.raises((RuntimeError, OSError, InterruptedError)):
            save(db, snap(), after_insert=kill)
        db.close()
        db.start()
        assert records(db, "history") == [] and records(db, "heads") == []
        assert save(db, snap()) == "new"
    finally:
        db.close()


def test_overlap_and_reconciliation(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            first = [{**row, "revision": 1} for row in products(100)]
            for row in first:
                await inv.post(
                    "/lab/products",
                    json={k: v for k, v in row.items() if k != "revision"},
                )

            async def group(rows):
                times = {}

                async def measure(name, op):
                    t = time.monotonic()
                    result = await op
                    times[name] = (t, time.monotonic())
                    return result

                async def callbacks():
                    for row in rows:
                        (
                            await api.post("/webhooks/products", json=row)
                        ).raise_for_status()

                async def workbook():
                    (
                        await api.post(
                            "/imports/products",
                            files={"file": ("overlap.xlsx", export(rows))},
                        )
                    ).raise_for_status()

                await asyncio.gather(
                    measure("poll", scan(inv, db)),
                    measure("callback", callbacks()),
                    measure("excel", workbook()),
                )
                assert max(t[0] for t in times.values()) < min(
                    t[1] for t in times.values()
                )

            await group(first)
            assert len(records(db, "history")) == 100
            await group(first)
            assert len(records(db, "history")) == 100
            changed = []
            for row in first[:30]:
                val = {k: v for k, v in row.items() if k != "revision"}
                val["quantity"] += 1
                changed.append((await inv.post("/lab/products", json=val)).json())
            await group(changed + first[:30])
            assert len(records(db, "history")) == 130
            assert sum(r["watermark"] == 2 for r in records(db, "heads")) == 30

    run(exercise())


@pytest.mark.skipif(
    not os.getenv("CDMS_RACE_TEST_DSN"),
    reason="requires a dedicated multi-session PostgreSQL database",
)
def test_live_lock_race(monkeypatch):
    monkeypatch.setenv("CHANGE_DSN", os.environ["CDMS_RACE_TEST_DSN"])
    db = Database("change")
    db.migrate()
    key = "race-" + uuid4().hex
    gate = threading.Barrier(20)

    def submit(_):
        gate.wait(timeout=15)
        return save(db, snap(key))

    with ThreadPoolExecutor(20) as executor:
        results = list(executor.map(submit, range(20)))
    assert results.count("new") == 1 and results.count("duplicate") == 19
    for versions in [(2, 3), (5, 4)]:
        with ThreadPoolExecutor(2) as executor:
            results = list(
                executor.map(lambda v: save(db, snap(key, v, str(v))), versions)
            )
        assert set(results) <= {"changed", "stale"}
    with db.transaction() as query:
        rows = query(
            "SELECT revision FROM history WHERE product_id=%s ORDER BY entry_id", (key,)
        )
    versions = [row["revision"] for row in rows]
    assert versions == sorted(set(versions)) and versions[-1] == 5


def test_writer_process_exits_mid_transaction(tmp_path):
    import subprocess
    import sys

    db = Standalone(tmp_path, "change")
    db.migrate()
    db.close()
    # Exit the child application from the very point where history has been
    # inserted and the transaction still owns its row lock.
    program = """
import os,sys
from tests.standalone import Standalone
from cdms.store import save
from cdms.model import Snapshot
db=Standalone(sys.argv[1],"change")
save(db,Snapshot(product_id="001",name="A",quantity=0,revision=1),after_insert=lambda:os._exit(73))
"""
    result = subprocess.run([sys.executable, "-c", program, str(tmp_path)], timeout=15)
    assert result.returncode == 73
    for attempt in range(30):
        try:
            db.start()
            break
        except RuntimeError:
            db.close()
            if attempt == 29:
                raise
            time.sleep(0.1)
    try:
        assert records(db, "history") == [] and records(db, "heads") == []
        assert save(db, snap()) == "new"
    finally:
        db.close()


def test_independent_channels_and_change_outage(tmp_path, monkeypatch):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            for row in products(2):
                await inv.post("/lab/products", json=row)
            db.close()
            with pytest.raises(psycopg2.OperationalError):
                await scan(inv, db)
            db.start()
            assert await scan(inv, db) == {"new": 2}
            source.close()
            assert (
                await api.post("/webhooks/products", json=snap("external").model_dump())
            ).status_code == 200
            assert (
                await api.post(
                    "/imports/products",
                    files={"file": ("local.xlsx", export([snap("book").model_dump()]))},
                )
            ).status_code == 200
            source.start()
            assert await scan(inv, db) == {"duplicate": 2}
            assert len(records(db, "history")) == 4
            with monkeypatch.context() as ctx:
                ctx.setenv("MAX_BYTES", "16")
                async with httpx.AsyncClient(
                    base_url="http://limit",
                    transport=httpx.ASGITransport(app=application("change", db)),
                ) as limited:
                    assert (
                        await limited.post(
                            "/imports/products",
                            files={"file": ("large.xlsx", b"x" * 17)},
                        )
                    ).status_code == 413

    run(exercise())


def test_operator_commands(tmp_path, monkeypatch, caplog):
    import logging
    import sys
    from cdms import manage, poll

    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            # Run the operator entry points with their real isolated SQL stores.
            monkeypatch.setattr(
                manage, "Database", {"source": source, "change": db}.__getitem__
            )
            for command in ("migrate", "seed", "seed"):
                monkeypatch.setattr(sys, "argv", ["manage", command])
                manage.main()
            rows = records(source, "products")
            assert len(rows) == 23 and all(row["revision"] == 1 for row in rows)
            original_client = httpx.AsyncClient
            monkeypatch.setattr(poll, "Database", lambda role: db)

            def local_inventory(**kwargs):
                return original_client(
                    **kwargs,
                    transport=httpx.ASGITransport(app=application("source", source)),
                )

            monkeypatch.setattr(httpx, "AsyncClient", local_inventory)
            with caplog.at_level(logging.INFO):
                await poll.worker(once=True)
            assert "scan complete" in caplog.text
            assert len(records(db, "history")) == 23

    run(exercise())
