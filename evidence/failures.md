# Failure rehearsal

Fault | Injection | Verified result
---|---|---
Before commit | terminate the isolated backend after history INSERT | WAL recovery exposed no history/head; replay created exactly one row
Post-commit reply loss | transport throws after receiving first 200 | persistent JSON replay yielded duplicate
Interrupted file | second valid row raises transient DB error | HTTP 503; first row durable; replay completed the second
Source failure | actual source backend stopped; simulated 5xx, timeout and corrupt JSON | failed scans never advanced past failed page; restart rescanned from first key
Destination failure | stopped standalone destination | callback and Excel returned 503; original event remained available
Source DB | close and reopen only source backend | API returned 503 instead of end-of-list, then returned original product revisions
Host process loss | kill both isolated PostgreSQL engines, exit application contexts and rebuild both apps and clients over same directories | polling found one duplicate; replay found one history row

The before-commit test kills PostgreSQL. The CDMS application interruption is simulated by an exception at the same transaction boundary. All engine and ASGI restarts ran locally. Unverified scopes include real power loss, Docker volumes and live network partitions. See tests/test_recovery.py and test-run.txt for executable assertions.

Additional checks: test_writer_process_exits_mid_transaction runs the writer in a child and exits it at the history/head boundary. The recovered database contains neither row; replay succeeds. test_independent_channels_and_change_outage stops the change backend during a scan, recovers and observes two new keys; while only the source is unavailable, both independent push routes continue to commit.
