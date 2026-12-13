import argparse
import os
from faker import Faker
from .store import Database


def products(count=23, seed=17, prefix=""):
    fake = Faker("en_US")
    fake.seed_instance(seed)
    for i in range(count):
        yield {
            "product_id": f"{prefix}{i:05d}",
            "name": fake.word(),
            "quantity": fake.random_int(0, 100),
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["migrate", "seed"])
    parser.add_argument("--count", type=int, default=23)
    args = parser.parse_args()
    if args.action == "migrate":
        for role in ["source", "change"]:
            Database(role).migrate()
    else:
        with Database("source").transaction() as run:
            for row in products(args.count, int(os.getenv("SEED", 17))):
                run(
                    "INSERT INTO products(product_id,name,quantity,revision) VALUES (%s,%s,%s,1) ON CONFLICT DO NOTHING",
                    (row["product_id"], row["name"], row["quantity"]),
                )


if __name__ == "__main__":
    main()
