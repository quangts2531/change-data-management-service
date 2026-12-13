"""The input JSON or workbook is the replay file; it survives a client crash."""

import argparse
import asyncio
import json
from pathlib import Path
import httpx
from cdms.config import url, positive
from cdms.workbooks import export


async def deliver(client, path, kind, attempts=3):
    data = path.read_bytes()
    for attempt in range(attempts):
        try:
            if kind == "callback":
                response = await client.post(
                    "/webhooks/products", json=json.loads(data)
                )
            else:
                response = await client.post(
                    "/imports/products", files={"file": (path.name, data)}
                )
            response.raise_for_status()
            return response.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if (
                isinstance(exc, httpx.HTTPStatusError)
                and exc.response.status_code < 500
            ):
                raise
            if attempt + 1 == attempts:
                raise
            await asyncio.sleep(0.1 * 2**attempt)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["callback", "upload", "export"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.kind == "export":
        row = json.loads(args.path.read_text())
        args.path.with_suffix(".xlsx").write_bytes(
            export(row if isinstance(row, list) else [row])
        )
        return
    async with httpx.AsyncClient(
        base_url=url("CDMS_URL", "http://127.0.0.1:18080"),
        timeout=positive("TIMEOUT_SECONDS", 5),
    ) as client:
        print(await deliver(client, args.path, args.kind, positive("ATTEMPTS", 3)))


if __name__ == "__main__":
    asyncio.run(main())
