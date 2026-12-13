"""SQL test fixture for hosts that permit processes and deny sockets.

Every query reaches a real PostgreSQL backend. Each instance has exactly one
session; the test lock serializes clients. This cannot measure row-lock races.
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import threading
from select import select
import psycopg2
from psycopg2.extensions import adapt
from cdms.store import ROOT


class Standalone:
    def __init__(self, root, role):
        self.root = Path(root) / role
        self.role = role
        self.lock = threading.RLock()
        self.process = None
        if not self.root.exists():
            subprocess.run(
                [
                    "initdb",
                    "-D",
                    str(self.root),
                    "--no-locale",
                    "-E",
                    "UTF8",
                    "-A",
                    "trust",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        self.start()

    def start(self):
        self.process = subprocess.Popen(
            [
                "stdbuf",
                "-oL",
                "-eL",
                "postgres",
                "--single",
                "-D",
                str(self.root),
                "postgres",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.prompt()
        self.raw("SET standard_conforming_strings=on")

    def close(self):
        if self.process:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            self.process.stdout.read()
            self.process.wait(timeout=15)
            self.process.stdout.close()
            self.process = None

    def prompt(self):
        chunks = bytearray()
        fd = self.process.stdout.fileno()
        while not chunks.endswith(b"backend> "):
            if not select([fd], [], [], 15)[0]:
                raise RuntimeError("Timed out waiting for PostgreSQL prompt")
            data = os.read(fd, 65536)
            if not data:
                raise RuntimeError("PostgreSQL exited: " + chunks.decode())
            chunks.extend(data)
        return chunks.decode()

    def raw(self, statement):
        if self.process is None:
            raise psycopg2.OperationalError("standalone engine stopped")
        self.process.stdin.write(statement + "\n")
        self.process.stdin.flush()
        output = self.prompt()
        if re.search(r"\b(ERROR|FATAL|PANIC):", output):
            raise RuntimeError(output)
        return output

    def migrate(self):
        with self.lock:
            self.raw(
                " ".join(
                    (ROOT / "migrations" / (self.role + ".sql"))
                    .read_text()
                    .splitlines()
                )
            )

    def execute(self, sql, args=()):
        # Queries are application constants. Encode fixture text as hex so newlines
        # cannot become input commands in postgres --single's line protocol.
        def literal(value):
            if isinstance(value, str):
                return "convert_from(decode('%s','hex'),'UTF8')" % value.encode().hex()
            return adapt(value).getquoted().decode()

        query = " ".join(sql.splitlines()).strip().rstrip(";")
        if args:
            query = query % tuple(literal(v) for v in args)
        if query.upper().startswith("SELECT") or "RETURNING" in query.upper():
            query = f"WITH data AS ({query}) SELECT coalesce(jsonb_agg(data),'[]') AS ksx_json FROM data"
            output = self.raw(query)
            match = re.search(r'ksx_json = "(.*)"\s+\(typeid', output)
            if not match:
                raise RuntimeError(output)
            return json.loads(match[1])
        self.raw(query)
        return []

    @contextmanager
    def transaction(self):
        with self.lock:
            self.raw("BEGIN")
            try:
                yield self.execute
                self.raw("COMMIT")
            except BaseException:
                self.raw("ROLLBACK")
                raise
