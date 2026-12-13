# Spike and overlap
The driver generates products with Faker seed 17 and an isolated key prefix per trial. It publishes source snapshots, dispatches callbacks and workbook uploads and starts another complete poll five seconds after the previous one ends. Page size 100. One workbook per tick. Each full profile offers 10 keys/s for 30 seconds, 100 keys/s for 15 seconds, then 10 keys/s for 30 seconds. The sample loop observes source and committed counts about once per second. The driver checks every key's contents and final watermark.

Execution model: HTTPX ASGI in the Python process, a real PostgreSQL 18.3 standalone child per database, and one SQL session per child. The fixture serializes connections. Timing includes parsing, handler scheduling and SQL transactions. Network handshakes, independent DB connections and container limits require the live run. Host reported 8 logical CPUs, AMD Ryzen 7 3750H, approximately 22.4 GiB RAM. Python 3.11.18. No connection pool. Three attempts for transient polling errors, zero automatic submission retries in the load generator, 120-second drain limit. A backlog of twelve outstanding batches stops further injection.

The initial two runs (load-a.json and load-b.json) stored all 2100 keys. Their three-way timing check was false because workbook uploads followed callback completion. After dispatching both pushes together, both repeat experiments (spike-final-1.json and spike-final-2.json) observed simultaneous channel lifetimes and zero data mismatches. The separate application test forces 100 → 100 → 130 history rows, including old revisions and duplicate workbook data. The final instrumented results below also measure source payload mismatches, retry counts and Python-process memory. Per-second observed rates can be computed from adjacent timestamp/count samples in each JSON.

## Measured runs

Trial | Keys sent / stored | Three-way overlap | Missing / duplicate / wrong payload / wrong head | HTTP failures / poll retries | Callback p95 | Workbook p95 | Scan p95 | Driver CPU / peak RSS | Total time
---|---|---|---|---|---|---|---|---|---
[smoke-final](smoke-final.json) | 38 / 38 | True | 0 / 0 / 0 / 0 | 0 / 0 | 31.0 ms | 47.63 ms | 82.33 ms | 0.41 s / 65.8 MiB | 6.063 s
[run-1](run-1.json) | 2100 / 2100 | True | 0 / 0 / 0 / 0 | 0 / 0 | 265.56 ms | 564.45 ms | 7183.85 ms | 15.001 s / 82.2 MiB | 80.461 s
[run-2](run-2.json) | 2100 / 2100 | True | 0 / 0 / 0 / 0 | 0 / 0 | 287.35 ms | 538.57 ms | 9163.35 ms | 16.273 s / 81.7 MiB | 76.452 s

Full run rates include setup of batches and final drain inside the measured trial. A callback handles one key, Excel handles one batch, and a poll scans the entire catalog. Larger scan times at higher cardinality explain why a fixed delay does not enforce a fixed start-to-start period. The JSON also reports p50/p99 and an upper bound on commit visibility from sampled queries.

Trial | Observed average unique keys/s over whole trial | Largest observed gain in unique stored keys/s between samples
---|---:|---:
run-1 | 26.10 | 170.37
run-2 | 27.47 | 152.29
