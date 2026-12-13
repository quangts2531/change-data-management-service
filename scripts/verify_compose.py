"""Rehearse the checks requiring Docker, sockets and independent PostgreSQL sessions."""

import os
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx


def free_ports(count):
    sockets = []
    try:
        for _ in range(count):
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            sockets.append(sock)
        return [s.getsockname()[1] for s in sockets]
    finally:
        for sock in sockets:
            sock.close()


def wait_for(probe, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if probe():
                return
        except (httpx.TransportError, subprocess.CalledProcessError):
            pass
        time.sleep(0.5)
    raise TimeoutError("Timed out waiting for " + probe.__name__)


def main():
    subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], check=True)
    project = "ksx_rehearsal_" + uuid4().hex[:10]
    source_port, api_port, db_port = free_ports(3)
    env = {
        **os.environ,
        "INVENTORY_PORT": str(source_port),
        "CDMS_PORT": str(api_port),
        "CHANGE_DB_PORT": str(db_port),
        "POLL_SECONDS": "1",
        "CDMS_URL": f"http://127.0.0.1:{api_port}",
        "INVENTORY_URL": f"http://127.0.0.1:{source_port}",
        "CHANGE_DSN": f"postgresql://change:lab_change@127.0.0.1:{db_port}/lab_change",
    }

    def compose(*args, capture=False):
        return subprocess.run(
            ["docker", "compose", "-p", project, *args],
            check=True,
            env=env,
            capture_output=capture,
            text=True,
        )

    def count():
        return int(
            compose(
                "exec",
                "-T",
                "change-db",
                "psql",
                "-U",
                "change",
                "-d",
                "lab_change",
                "-Atc",
                "SELECT count(*) FROM history WHERE product_id='verify'",
                capture=True,
            ).stdout.strip()
        )

    with (
        httpx.Client(base_url=env["INVENTORY_URL"], timeout=5) as inv,
        httpx.Client(base_url=env["CDMS_URL"], timeout=5) as api,
    ):

        def ready():
            return all(c.get("/health/ready").status_code == 200 for c in (inv, api))

        # All fault commands below are scoped to the unique project we create here.
        print("Isolated project", project, flush=True)
        try:
            compose("up", "-d", "--build")
            wait_for(ready)
            event = inv.post(
                "/lab/products",
                json={"product_id": "verify", "name": "Book", "quantity": 1},
            )
            event.raise_for_status()
            wait_for(lambda: count() == 1)
            compose("stop", "change-db")
            assert api.post("/webhooks/products", json=event.json()).status_code == 503
            compose("start", "change-db")
            wait_for(ready)
            assert (
                api.post("/webhooks/products", json=event.json()).json()["outcome"]
                == "duplicate"
            )
            compose("stop", "inventory")
            assert api.post("/webhooks/products", json=event.json()).status_code == 200
            compose("start", "inventory")
            wait_for(ready)
            compose("up", "-d", "--force-recreate")
            wait_for(ready)
            assert count() == 1
            assert inv.get("/lab/products").json()["items"][0]["revision"] == 1
            subprocess.run([sys.executable, "-m", "scripts.demo"], env=env, check=True)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "tests/test_recovery.py",
                    "-k",
                    "live_lock_race",
                ],
                env={**env, "CDMS_RACE_TEST_DSN": env["CHANGE_DSN"]},
                check=True,
            )
            compose("stop", "worker")
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.spike",
                    "--smoke",
                    "--output",
                    f"evidence/{project}.json",
                ],
                env=env,
                check=True,
            )
        finally:
            compose("down")
            print("Retained named volumes for", project)


if __name__ == "__main__":
    main()
