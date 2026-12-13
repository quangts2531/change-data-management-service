CREATE TABLE IF NOT EXISTS history (
  entry_id bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
  product_id text NOT NULL,
  revision bigint NOT NULL CHECK (revision > 0),
  name text NOT NULL,
  quantity integer NOT NULL CHECK (quantity >= 0),
  PRIMARY KEY(product_id, revision)
);
CREATE TABLE IF NOT EXISTS heads (
  product_id text PRIMARY KEY,
  watermark bigint NOT NULL DEFAULT 0 CHECK (watermark >= 0),
  content_revision bigint CHECK (content_revision <= watermark),
  FOREIGN KEY(product_id, content_revision) REFERENCES history(product_id, revision)
);
