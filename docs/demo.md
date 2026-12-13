# Ten-minute rehearsal

1. Draw inventory → polling worker → change DB and the two push paths. Show the source-issued revision on one product.
2. Run the offline demo from README on a fresh temporary cluster. Opening poll produces one new row. The callback changes quantity from 3 to 8. The workbook repeats the change and adds a second product.
3. Inspect the second upload and delayed callback. Expect duplicate twice and stale once. Verify history is exactly (A,1,3), (A,2,8), (B,1,3).
4. Run `.venv/bin/python -m pytest -q tests/test_recovery.py -k 'lost_reply or process_exits or failure_of_all'`. Explain the commit boundary and which payloads clients retain.
5. Read evidence/load.md. Compare latency of one callback with a whole workbook and a full scan. Describe the single-session limit.
6. On a Docker-enabled host follow the single-host README sequence and repeat through TCP. A running poller may accept a revision before a callback, which changes the reported channel outcome but preserves the final history.
