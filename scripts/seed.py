"""Generate the synthetic Maison Veloce OMS database (fixed seed)."""

from __future__ import annotations

import argparse
import os
import sqlite3

from dotenv import load_dotenv

from oms.seed import SEED, generate


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=os.getenv("OMS_DB_PATH", "var/oms.sqlite"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    path = generate(args.db, args.seed)
    conn = sqlite3.connect(path)
    counts = {
        t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in (
            "orders",
            "order_lines",
            "fulfilments",
            "locations",
            "products",
            "customers",
            "returns",
            "refunds",
        )
    }
    print(f"seeded {path} (seed {args.seed}): " + ", ".join(f"{v} {k}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
