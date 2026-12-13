# Lessons from this run

* A valid Compose configuration did not imply the daemon could start containers. Checking TCP and Unix sockets independently exposed a second restriction. Standalone PostgreSQL kept real transactions in the test path.
* A first offline adapter waited for a sentinel SELECT inside an aborted transaction. The sentinel itself could fail. Reading the interactive backend prompt made rollback observable even after a constraint violation. The test runner also bounds selector sleeps on this restricted host after executor wakeups stalled.
* The first harness failed when an aggregate printed across multiple lines. Returning a jsonb aggregate gave the fixture one parseable result. SQL constraints and transaction behavior still come from PostgreSQL.
* The initial load client sent its workbook after all callbacks in that batch. Counts were correct, but measured three-way overlap was false. Dispatching both channels together gave direct timing evidence in the final trials.
* Killing the backend during a write revealed a broken pipe in test cleanup. The fixture now closes an already-dead child's input safely. A separate writer-process exit exercise checks that a killed client also leaves no partial history.
* The head lock and the payload lookup are separate statements. A waiter at READ COMMITTED needs the fresh payload after acquiring the row lock. A dedicated live-session test is supplied for a host that can accept PostgreSQL connections.
