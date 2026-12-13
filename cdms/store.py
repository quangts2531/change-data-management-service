"""Production transactions use one fresh connection per operation."""

from contextlib import contextmanager, closing
from pathlib import Path
import time
import psycopg2
from psycopg2.extras import RealDictCursor
from .config import dsn
from .model import decide

ROOT = Path(__file__).resolve().parents[1]


class Database:
    def __init__(self, role):
        self.role = role

    @contextmanager
    def transaction(self):
        with closing(psycopg2.connect(dsn(self.role), connect_timeout=3)) as connection:
            with connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:

                def execute(sql, args=()):
                    cursor.execute(sql, args)
                    return cursor.fetchall() if cursor.description else []

                yield execute

    def migrate(self):
        with self.transaction() as execute:
            execute((ROOT / "migrations" / f"{self.role}.sql").read_text())


def save(db, item, after_insert=None):
    for attempt in range(3):
        try:
            with db.transaction() as run:
                run(
                    "INSERT INTO heads(product_id) VALUES (%s) ON CONFLICT DO NOTHING",
                    (item.product_id,),
                )
                head = run(
                    "SELECT watermark,content_revision FROM heads WHERE product_id=%s FOR UPDATE",
                    (item.product_id,),
                )[0]
                if head["content_revision"] is not None:
                    # READ COMMITTED takes a fresh snapshot after waiting for the head lock.
                    previous = run(
                        "SELECT name,quantity FROM history WHERE product_id=%s AND revision=%s",
                        (item.product_id, head["content_revision"]),
                    )[0]
                    head.update(previous)
                outcome = decide(item, head)
                if outcome in {"new", "changed"}:
                    run(
                        "INSERT INTO history(product_id,revision,name,quantity) VALUES (%s,%s,%s,%s)",
                        (item.product_id, item.revision, item.name, item.quantity),
                    )
                    if after_insert:
                        after_insert()
                    run(
                        "UPDATE heads SET watermark=%s, content_revision=%s WHERE product_id=%s",
                        (item.revision, item.revision, item.product_id),
                    )
                elif outcome == "unchanged":
                    run(
                        "UPDATE heads SET watermark=%s WHERE product_id=%s",
                        (item.revision, item.product_id),
                    )
            return outcome
        except (psycopg2.errors.SerializationFailure, psycopg2.errors.DeadlockDetected):
            if attempt == 2:
                raise
            time.sleep(0.025 * 2**attempt)


def upsert(db, item):
    with db.transaction() as run:
        return run(
            """INSERT INTO products(product_id,revision,name,quantity) VALUES (%s,1,%s,%s)
                      ON CONFLICT(product_id) DO UPDATE SET revision=products.revision+1,
                      name=EXCLUDED.name, quantity=EXCLUDED.quantity RETURNING *""",
            (item.product_id, item.name, item.quantity),
        )[0]


def page(db, after, limit):
    with db.transaction() as run:
        rows = run(
            "SELECT * FROM products WHERE product_id > %s ORDER BY product_id LIMIT %s",
            (after, limit + 1),
        )
    return {
        "items": rows[:limit],
        "next": rows[limit - 1]["product_id"] if len(rows) > limit else None,
    }
