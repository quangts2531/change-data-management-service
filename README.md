# CDMS learning lab

A Python inventory emulator and change service for practicing product ingestion on one machine. The emulator exposes a local Products contract. Two PostgreSQL stores persist source state and accepted changes. A scheduled worker, a callback client and a workbook importer share the same change rules. This is an AI-assisted learning project.

## Quick start in this workspace

From the directory containing this README, use the prepared Python environment. The offline demo initializes fresh PostgreSQL databases, calls both applications through HTTPX ASGI transport, prints the exact change history and closes the processes.

```sh
.venv/bin/python -m scripts.demo --offline
.venv/bin/python -m pytest -q
```

On a fresh Linux checkout with Python 3.11, PostgreSQL server tools (initdb, postgres, pg_config), libpq headers, a C compiler and GNU stdbuf on PATH, create an environment first. Run as an ordinary user. The standalone harness uses two temporary data directories and works without network listeners.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -c constraints.txt -r requirements-test.txt
.venv/bin/python -m pip check
.venv/bin/python -m scripts.demo --offline
```

## Single-host deployment

Use a dedicated Compose project and available loopback ports. These commands require Docker Engine, Compose and access to the listed images and Python packages. The current workspace validated the Compose model; runtime evidence is in evidence/compose.md. Disposable example credentials are defined in compose.yaml.

```sh
docker compose -p ksx_lab config --quiet
docker compose -p ksx_lab up --build -d
docker compose -p ksx_lab ps -a
curl -fsS http://127.0.0.1:18081/health/ready
curl -fsS http://127.0.0.1:18080/health/ready
docker compose -p ksx_lab exec inventory python -m cdms.manage seed
docker compose -p ksx_lab logs --tail=30 worker
```

Migration runs after both database health checks pass. It is safe to run again. Seed inserts missing keys and preserves existing revisions. The worker starts another full scan five seconds after the previous scan finishes. Inspect changes and replay the demonstration through the network using the host environment and change database port.

```sh
set -a
. ./.env.example
set +a
.venv/bin/python -m scripts.demo
docker compose -p ksx_lab exec change-db psql -U change -d lab_change -c 'TABLE heads'
docker compose -p ksx_lab exec change-db psql -U change -d lab_change -c 'SELECT * FROM history ORDER BY entry_id'
```

To try each client with the same source-issued snapshot, keep the JSON until delivery is confirmed. Make the following mutation on the local emulator.

```sh
mkdir -p .run
curl -fsS -X POST http://127.0.0.1:18081/lab/products -H 'Content-Type: application/json' -d '{"product_id":"book-001","name":"Book","quantity":4}' > .run/product.json
.venv/bin/python -m clients.send callback .run/product.json
.venv/bin/python -m clients.send export .run/product.json
.venv/bin/python -m clients.send upload .run/product.xlsx
```

Run one scan on demand using `.venv/bin/python -m cdms.poll --once` in the configured host environment. The HTTP reply includes X-Request-ID. Enable uvicorn debug logging to correlate it with method outcome and path. Use worker logs and the history queries to distinguish an accepted duplicate from an unprocessed change. After replay, stop the project while retaining its volumes.

```sh
docker compose -p ksx_lab stop
docker compose -p ksx_lab start
docker compose -p ksx_lab down
```

## Running without Compose on a socket-capable host

Provision separate, dedicated source and change databases and set SOURCE_DSN and CHANGE_DSN accordingly. Source ordering uses the C collation on product_id. Run migration and seed once, then run the three long-lived commands in separate terminals with the same environment.

```sh
.venv/bin/python -m cdms.manage migrate
.venv/bin/python -m cdms.manage seed
.venv/bin/python -m uvicorn cdms.api:inventory --host 127.0.0.1 --port 18081
.venv/bin/python -m uvicorn cdms.api:cdms --host 127.0.0.1 --port 18080
.venv/bin/python -m cdms.poll
```

## Verification and learning

* Run `.venv/bin/python -m scripts.spike --offline --smoke --output .run/small.json` for the short ASGI load exercise. Create .run first. Omit --smoke for the two-minute exercise including setup. Omit --offline only on an isolated local live stack with the environment above. Stop the standard worker first so the load driver's own timed scans are the sole poller, then restart it afterwards.
* To exercise production lock contention on a dedicated test DB, set CDMS_RACE_TEST_DSN to its PostgreSQL DSN, then run `.venv/bin/python -m pytest -q tests/test_recovery.py -k live_lock_race`. The test creates uniquely named keys and opens 20 independent connections.
* Read [Vietnamese study guide](docs/hoc-lai.md), [design diagrams](docs/design.md), [change decisions](docs/decisions.md), [contracts](docs/contracts.md), [tests](docs/testing.md) and [demo](docs/demo.md). The [result summary](evidence/summary.md) points to measured results and outstanding checks.

For an automated live rehearsal on a Docker-enabled host, run `.venv/bin/python -m scripts.verify_compose` from lab. It allocates separate loopback ports, creates a uniquely named Compose project, tests automatic polling, database downtime, volume retention, demo, independent writers and a small live spike. It removes that project's containers on exit and retains the volumes. Inspect the printed project name to identify them.
