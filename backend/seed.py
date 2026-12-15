"""Database seed script for initial users, inventory, and sales data."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = BASE_DIR / "sample-data"
INVENTORY_SEED_FILE = SAMPLE_DATA_DIR / "inventory_seed.xlsx"
SALES_SEED_FILE = SAMPLE_DATA_DIR / "sales_seed.csv"


def main() -> None:
    """Initialize database tables and load starter data when available."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set. Configure .env before running seed.py.")
        return

    print(f"Seed script ready for database: {database_url.split('@')[-1]}")
    print(f"Expected inventory seed: {INVENTORY_SEED_FILE}")
    print(f"Expected sales seed: {SALES_SEED_FILE}")
    # TODO: Initialize SQLAlchemy engine, create tables, seed RBAC demo users,
    # and import inventory_seed.xlsx + sales_seed.csv using pandas/openpyxl.


if __name__ == "__main__":
    main()
