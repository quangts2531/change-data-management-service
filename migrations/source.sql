CREATE TABLE IF NOT EXISTS products (
  product_id text COLLATE "C" PRIMARY KEY,
  revision bigint NOT NULL CHECK (revision > 0),
  name text NOT NULL,
  quantity integer NOT NULL CHECK (quantity >= 0)
);
