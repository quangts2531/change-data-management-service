from collections import Counter
import logging
from uuid import uuid4
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
import psycopg2
from .config import positive
from .model import Product, Snapshot
from .store import Database, page, save, upsert
from .workbooks import parse, WorkbookError

log = logging.getLogger("uvicorn.error")


def application(role, database=None):
    db = database or Database(role)
    max_bytes = positive("MAX_BYTES", 5 * 1024**2)
    max_rows = positive("MAX_ROWS", 5000)
    app = FastAPI(title="CDMS practice / " + role)

    @app.middleware("http")
    async def trace(request, call_next):
        request_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        log.debug(
            "id=%s path=%s status=%d",
            request_id,
            request.url.path,
            response.status_code,
        )
        return response

    @app.exception_handler(psycopg2.InterfaceError)
    @app.exception_handler(psycopg2.OperationalError)
    def unavailable(request, exc):
        return JSONResponse(
            status_code=503,
            content={"detail": "Database unavailable; replay original input"},
        )

    @app.get("/health/live")
    def live():
        return {"live": True}

    @app.get("/health/ready")
    def ready():
        with db.transaction() as run:
            run(
                "SELECT product_id FROM "
                + ("products" if role == "source" else "heads")
                + " LIMIT 0"
            )
        return {"ready": True}

    if role == "source":

        @app.post("/lab/products")
        def mutate(item: Product):
            return upsert(db, item)

        @app.get("/lab/products")
        def listing(after: str = "", limit: int = Query(10, ge=1, le=500)):
            return page(db, after, limit)
    else:

        @app.post("/webhooks/products")
        def webhook(item: Snapshot):
            outcome = save(db, item)
            if outcome == "conflict":
                raise HTTPException(409, "Different content at same revision")
            return {"outcome": outcome}

        @app.post("/imports/products")
        def upload(file: UploadFile = File(...)):
            if not (file.filename or "").lower().endswith(".xlsx"):
                raise HTTPException(422, "Expected .xlsx")
            data = file.file.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise HTTPException(413, "Workbook too large")
            try:
                rows = parse(data, max_rows)
            except WorkbookError as exc:
                raise HTTPException(422, str(exc)) from exc
            results = []
            for index, item, error in rows:
                outcome = "invalid" if error else save(db, item)
                results.append({"row": index, "outcome": outcome, "error": error})
            return {
                "rows": results,
                "counts": dict(Counter(r["outcome"] for r in results)),
            }

    return app


inventory = application("source")
cdms = application("change")
