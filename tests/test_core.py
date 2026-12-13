import asyncio
import json
from io import BytesIO
import httpx
import pytest
from openpyxl import Workbook
from pydantic import ValidationError
from cdms.config import dsn, positive, url
from cdms.manage import products
from cdms.model import Snapshot, decide
from cdms.poll import scan
from cdms.store import save
from cdms.workbooks import COLUMNS, WorkbookError, export, parse
from clients.send import deliver
from tests.harness import harness
from tests.local_loop import run
from tests.standalone import Standalone


def snap(key="001", v=1, name="A", quantity=0):
    return Snapshot(product_id=key, revision=v, name=name, quantity=quantity)


def records(db, table):
    with db.transaction() as run:
        return run("SELECT * FROM " + table + " ORDER BY 1")


def test_configuration(monkeypatch):
    monkeypatch.delenv("CHANGE_DSN", raising=False)
    with pytest.raises(ValueError):
        dsn("change")
    monkeypatch.setenv("PAGE_SIZE", "-1")
    with pytest.raises(ValueError):
        positive("PAGE_SIZE", 10, 500)
    monkeypatch.setenv("CDMS_URL", "file:///tmp/catalog")
    with pytest.raises(ValueError):
        url("CDMS_URL", "")


@pytest.mark.parametrize(
    "data",
    [
        dict(revision=0),
        dict(name=" "),
        dict(product_id=1),
        dict(quantity=True),
        dict(quantity=-1),
        dict(quantity="0"),
        dict(revision=2**63),
        dict(product_id=" 01"),
    ],
)
def test_boundary(data):
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**snap().model_dump(), **data})


def test_matrix_and_rollback(tmp_path):
    db = Standalone(tmp_path, "change")
    try:
        db.migrate()
        db.migrate()
        for v, name, outcome, count, mark in [
            (1, "A", "new", 1, 1),
            (1, "A", "duplicate", 1, 1),
            (2, "B", "changed", 2, 2),
            (1, "A", "stale", 2, 2),
            (4, "B", "unchanged", 2, 4),
            (3, "C", "stale", 2, 4),
            (4, "C", "conflict", 2, 4),
            (5, "A", "changed", 3, 5),
        ]:
            assert save(db, snap(v=v, name=name)) == outcome
            assert len(records(db, "history")) == count
            assert records(db, "heads")[0]["watermark"] == mark
        with pytest.raises(ValidationError):
            Snapshot.model_validate({"product_id": "001", "name": "A", "quantity": 0})
        assert [r["revision"] for r in records(db, "history")] == [1, 2, 5]

        def interrupt():
            raise InterruptedError()

        with pytest.raises(InterruptedError):
            save(db, snap("002"), after_insert=interrupt)
        assert len(records(db, "heads")) == 1
        assert save(db, snap("002")) == "new"
        for sql in [
            "INSERT INTO history(product_id,revision,name,quantity) VALUES ('001',1,'A',0)",
            "INSERT INTO history(product_id,revision,name,quantity) VALUES ('invalid',1,NULL,0)",
        ]:
            with pytest.raises(RuntimeError):
                with db.transaction() as run:
                    run(sql)
        db.close()
        db.start()
        db.migrate()
        assert len(records(db, "history")) == 4
    finally:
        db.close()


def test_pure_branches():
    for mark, v, name, result in [
        (0, 1, "A", "new"),
        (2, 1, "A", "stale"),
        (1, 1, "A", "duplicate"),
        (1, 1, "B", "conflict"),
        (1, 2, "A", "unchanged"),
        (1, 2, "B", "changed"),
    ]:
        assert (
            decide(snap(v=v, name=name), dict(watermark=mark, name="A", quantity=0))
            == result
        )


def workbook(rows, headers=COLUMNS):
    book = Workbook()
    sheet = book.active
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def test_workbook():
    assert parse(export([snap().model_dump()]), 1)[0][1] == snap()
    assert parse(workbook([("01", 1, "=A1", 0)]), 1)[0][2]
    for blob, limit in [
        (b"not a zip", 5),
        (workbook([], ["wrong"]), 5),
        (workbook([("01", 1, "X", 0), ("02", 1, "Y", 0)]), 1),
    ]:
        with pytest.raises(WorkbookError):
            parse(blob, limit)


def test_emulator_and_poll(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            assert list(products()) == list(products())
            assert (await inv.get("/lab/products")).json() == {
                "items": [],
                "next": None,
            }
            assert (
                await inv.get("/lab/products", params={"limit": 0})
            ).status_code == 422
            for row in products():
                assert (await inv.post("/lab/products", json=row)).json()[
                    "revision"
                ] == 1
            cursor = ""
            for size in [10, 10, 3]:
                page = (await inv.get("/lab/products", params={"after": cursor})).json()
                assert len(page["items"]) == size
                cursor = page["next"]
            assert cursor is None
            assert (await scan(inv, db)) == {"new": 23}
            assert (await scan(inv, db)) == {"duplicate": 23}
            assert (
                await inv.post(
                    "/lab/products",
                    json={"product_id": "00000", "name": "Fresh", "quantity": 8},
                )
            ).json()["revision"] == 2
            await inv.post(
                "/lab/products", json={"product_id": "z", "name": "New", "quantity": 1}
            )
            assert await scan(inv, db) == {"changed": 1, "duplicate": 22, "new": 1}
            assert len(records(db, "history")) == 25
            source.close()
            assert (await inv.get("/lab/products")).status_code == 503
            with pytest.raises(httpx.HTTPStatusError):
                await scan(inv, db, attempts=1)
            source.start()
            assert (await scan(inv, db)) == {"duplicate": 24}
            assert (await api.get("/health/ready")).status_code == 200

    run(exercise())


def test_webhook_excel_recovery(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (source, db, inv, api):
            body = snap().model_dump()
            path = tmp_path / "event.json"
            path.write_text(json.dumps(body))
            assert (await deliver(api, path, "callback"))["outcome"] == "new"
            assert (await deliver(api, path, "callback"))["outcome"] == "duplicate"
            assert (
                await api.post("/webhooks/products", json={**body, "name": "other"})
            ).status_code == 409
            assert (await api.post("/webhooks/products", json={})).status_code == 422
            out = await api.post(
                "/webhooks/products", json={**body, "revision": 2, "quantity": 9}
            )
            assert out.json()["outcome"] == "changed"
            assert (await deliver(api, path, "callback"))["outcome"] == "stale"
            data = workbook(
                [
                    ("002", 1, "X", 0),
                    ("003", 1, "Y", 1),
                    ("002", 1, "X", 0),
                    ("001", 1, "A", 0),
                    (None, 1, "X", 0),
                ]
            )
            for i, filename in enumerate(["book.xlsx", "book.xlsx", "renamed.xlsx"]):
                (tmp_path / filename).write_bytes(data)
                result = await deliver(api, tmp_path / filename, "upload")
                assert result["counts"] == (
                    {"new": 2, "duplicate": 1, "stale": 1, "invalid": 1}
                    if not i
                    else {"duplicate": 3, "stale": 1, "invalid": 1}
                )
            assert len(records(db, "history")) == 4
            assert (
                await api.post(
                    "/imports/products", files={"file": ("bad.xlsx", b"bad")}
                )
            ).status_code == 422
            db.close()
            assert (await api.post("/webhooks/products", json=body)).status_code == 503
            assert (
                await api.post("/imports/products", files={"file": ("f.xlsx", data)})
            ).status_code == 503
            with pytest.raises(httpx.HTTPStatusError):
                await deliver(api, path, "callback", attempts=1)
            db.start()
            assert (await deliver(api, path, "callback"))["outcome"] == "stale"
            assert len(records(db, "history")) == 4

    run(exercise())


def test_poll_errors(tmp_path):
    async def exercise():
        async with harness(tmp_path) as (_, db, inv, api):
            calls = []

            async def pages(req):
                calls.append(req.url.params["after"])
                if len(calls) == 1:
                    raise httpx.ReadTimeout("test")
                if len(calls) == 2:
                    return httpx.Response(503)
                if len(calls) == 3:
                    return httpx.Response(
                        200, json={"items": [snap().model_dump()], "next": "001"}
                    )
                return httpx.Response(
                    200, json={"items": [snap().model_dump()], "next": "001"}
                )

            async with httpx.AsyncClient(
                base_url="http://mock", transport=httpx.MockTransport(pages)
            ) as client:
                with pytest.raises(ValueError):
                    await scan(client, db, pause=lambda s: asyncio.sleep(0))
            assert calls == ["", "", "", "001"]
            assert len(records(db, "history")) == 1
            for payload in [b"invalid", b'{"items":[{}],"next":null}']:
                async with httpx.AsyncClient(
                    base_url="http://mock",
                    transport=httpx.MockTransport(
                        lambda r: httpx.Response(200, content=payload)
                    ),
                ) as client:
                    with pytest.raises(ValueError):
                        await scan(client, db)
            assert await scan(inv, db) == {}

    run(exercise())
