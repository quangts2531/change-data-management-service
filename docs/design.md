# Design
```mermaid
flowchart LR
  subgraph Host[One host]
    Callback -->|POST product| API
    Excel -->|multipart xlsx| API
    Worker -->|GET page| Inventory
    Inventory --> Source[(Source DB)]
    Worker --> Writer
    API --> Writer
    Writer --> Changes[(Change DB)]
    Config --> Worker
    Config --> API
  end
```

```mermaid
erDiagram
   SOURCE_PRODUCT {
          text product_id PK
                     bigint revision
                     text name
                     int quantity
   }
   HEAD {
          text product_id PK
          bigint watermark
          bigint content_revision
   }
   HISTORY {
          text product_id PK
             bigint revision PK
             text name
             int quantity
             bigint entry_id
   }
   HEAD ||--|{ HISTORY : tracks
```

```mermaid
sequenceDiagram
 Worker->>Inventory: Read next page after last key
 Inventory-->>Worker: Products in key order
 loop Each validated row
 Worker->>DB: Lock head and commit change
 end
 Note over Worker: Advance cursor after page; restart scans from first key
```

```mermaid
sequenceDiagram
 Client->>API: POST retained revision
 API->>DB: Commit
 API--xClient: Lost response
 Client->>API: Replay original revision
 API->>DB: Lock and classify duplicate
 API-->>Client: Durable outcome
```

```mermaid
sequenceDiagram
 Client->>API: Upload workbook
 API->>API: Check workbook and columns
 loop Rows
 API->>DB: Commit each valid row
 Note over API: Record validation errors by row number
 end
 API-->>Client: Outcomes or temporary failure prompting replay
```

## Physical layout
Two separate PostgreSQL instances in Compose each receive a named volume. The migration job temporarily knows both connection strings. The inventory process receives SOURCE_DSN, the CDMS API receives CHANGE_DSN, and the worker receives CHANGE_DSN and INVENTORY_URL. The callback client and workbook client use CDMS_URL. The core implementation uses cdms/model.py for validation and decisions, cdms/store.py for transaction boundaries and cdms/workbooks.py for file parsing. Direct SQL keeps the small number of statements and lock boundaries visible. Schema v1 is bootstrapped idempotently; future schema changes need new migration scripts.
