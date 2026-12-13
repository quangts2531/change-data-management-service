# Test guide

Run `.venv/bin/python -m pytest -q -rs` from lab. Each integration test creates its own temporary PostgreSQL cluster(s), applies migrations and closes its backends. The default harness calls production domain, SQL and HTTP handlers through HTTPX ASGI transport and a single-user SQL adapter. This validates database outcomes and application routing with sockets unavailable. A separate opt-in test uses the production psycopg2 connector and independent server connections.

| Question | Test or experiment | Artifact |
|---|---|---|
| Which fields constitute a change? | test_pure_branches, test_matrix_and_rollback, boundary cases | [Change log](../evidence/changes.md) |
| Does an uncommitted write disappear after process exit? | test_writer_process_exits_mid_transaction, test_process_crash_before_commit | [Failure report](../evidence/failures.md) |
| Do scans resume after failed pages? | test_periodic_restart, test_poll_errors, test_page_restart_boundaries | [Poll results](../evidence/poll.md) |
| Can a client replay a lost acknowledgement? | test_lost_reply_and_partial_file | [Callback](../evidence/webhook.md) |
| Does a renamed workbook insert duplicates? | test_webhook_excel_recovery, test_workbook | [Excel results](../evidence/excel.md) |
| Can three concurrent channels agree? | test_overlap_and_reconciliation and the two load runs | [Load results](../evidence/load.md) |
| Can two real DB sessions safely race on a new key? | test_live_lock_race using CDMS_RACE_TEST_DSN | [Environment limits](../evidence/environment.md) |
| Does the live stack survive restarts? | scripts.verify_compose on a socket-capable host | [Compose results](../evidence/compose.md) |

Unit inputs include zero, invalid booleans, overflowing integers, empty keys and malformed workbook rows. The overlap test ingests 100 source keys, replays them and updates 30; assertions require 100 → 100 → 130 history rows. Spike records include the independent expected source payload, final payload and watermark for every key. To reproduce each level use scripts.spike with --smoke or the default full profile. Read [the raw pytest result](../evidence/test-run.txt) and [the clean checkout result](../evidence/clean.txt).
