# Feature status
Implemented and exercised locally: deterministic source records, source revisions, pagination, scheduled scan and replay, webhook and client, multipart workbook validation and per-row commits, real PostgreSQL history/head consistency, bounded retries, process interruption, recovery, overlapping ASGI application paths, Git checkout and an automated demonstration.

Implemented with outstanding runtime validation: networked Uvicorn and psycopg2 path, independent PostgreSQL sessions, Compose lifecycle, persistent volumes and a live TCP benchmark. See evidence/summary.md. Upstream Products contract remains an assumption pending a readable vendor specification.

Considered extensions: deletion events require a tombstone contract; every intermediate revision requires a durable change feed; production-facing authentication, an ingress upload limit before parsing, shared connection pooling and multi-host operation would require separate design and measurement. This exercise uses one trusted local machine and scoped example credentials.
