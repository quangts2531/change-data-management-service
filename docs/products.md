# Product mapping
On 2026-12-13 the [published Products page](https://ext.stg.vnfai.com/doc/index.html#tag/Products) exposed no readable schema to the web reader. Shell DNS failed. Paths, authentication, keys, versioning, timestamps, pagination, nullability and field names of the upstream API remain unverified. All names below belong to the emulator.

JSON source/webhook | Excel cell | PostgreSQL | Meaning
---|---|---|---
product_id | text | text | Stable source key; preserve leading zeros, reject empty or padded keys
revision | integer | bigint | Positive source-issued order per product
name | text | text | Nonempty business field
quantity | integer | integer | Nonnegative stock, including zero

Example snapshots: {"product_id":"001","revision":1,"name":"Book","quantity":0} then {"product_id":"001","revision":2,"name":"Book","quantity":3}. No timestamps participate in ordering. The snapshot emulator uses keyset pagination by product_id. A later adapter can map a verified upstream contract to these four fields.
