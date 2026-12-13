"""Reproducible end-to-end demonstration with the original source revisions."""

import argparse
import asyncio
import json
import tempfile
from uuid import uuid4
import httpx
from cdms.config import url
from cdms.store import Database
from cdms.poll import scan
from cdms.workbooks import export


async def demonstrate(inv, api, db):
    prefix = "demo" + uuid4().hex[:10]
    a = {"product_id": prefix + "A", "name": "Book", "quantity": 3}
    b = {**a, "product_id": prefix + "B"}

    async def write(row):
        result = await inv.post("/lab/products", json=row)
        result.raise_for_status()
        return result.json()

    one = await write(a)
    counts = await scan(inv, db)
    two = await write({**a, "quantity": 8})
    callback = await api.post("/webhooks/products", json=two)
    callback.raise_for_status()
    second = await write(b)
    data = export([two, second])

    async def upload():
        response = await api.post(
            "/imports/products", files={"file": ("demo.xlsx", data)}
        )
        response.raise_for_status()
        return response.json()["counts"]

    first_upload = await upload()
    replay = await upload()
    stale = await api.post("/webhooks/products", json=one)
    await scan(inv, db)
    with db.transaction() as run:
        history = run(
            "SELECT product_id,revision,quantity FROM history WHERE product_id LIKE %s ORDER BY entry_id",
            (prefix + "%",),
        )
    assert sorted((r["product_id"], r["revision"], r["quantity"]) for r in history) == [
        (a["product_id"], 1, 3),
        (a["product_id"], 2, 8),
        (b["product_id"], 1, 3),
    ]
    assert replay == {"duplicate": 2} and stale.json()["outcome"] == "stale"
    return dict(
        poll=counts,
        callback=callback.json(),
        excel=first_upload,
        replay=replay,
        late=stale.json(),
        history=history,
    )


async def main(offline):
    if offline:
        from tests.harness import harness

        with tempfile.TemporaryDirectory() as path:
            async with harness(path) as (_, db, inv, api):
                result = await demonstrate(inv, api, db)
    else:
        async with (
            httpx.AsyncClient(
                base_url=url("INVENTORY_URL", "http://127.0.0.1:18081")
            ) as inv,
            httpx.AsyncClient(
                base_url=url("CDMS_URL", "http://127.0.0.1:18080")
            ) as api,
        ):
            result = await demonstrate(inv, api, Database("change"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    offline = parser.parse_args().offline
    if offline:
        from tests.local_loop import run

        run(main(True))
    else:
        asyncio.run(main(False))
