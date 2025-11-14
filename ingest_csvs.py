#!/usr/bin/env python3
"""
ingest_csvs.py

Reads CSV files from ./data and ingests them into an SQLite database named ecommerce.db
Usage:
    python ingest_csvs.py
Prerequisites:
    pandas must be installed (pip install pandas)

This script:
 - Reads: products.csv, customers.csv, orders.csv, order_items.csv, reviews.csv from ./data
 - Creates/connects to ecommerce.db in the script directory
 - Enables PRAGMA foreign_keys = ON
 - Creates explicit tables (if not exists) with the specified column types and primary keys
 - Validates required columns and numeric columns (reports problems)
 - Loads data inside a transaction (clears tables first, then bulk-inserts)
 - Creates indexes if not present
 - Performs simple referential integrity checks and prints counts
"""

import os
import sys
import sqlite3
import logging
from typing import Dict, List
import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)
log = logging.getLogger("ingest_csvs")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(BASE_DIR, "ecommerce.db")

# Table -> file -> schema details
TABLES = {
    "products": {
        "file": "products.csv",
        "required_columns": ["product_id", "name", "category", "price", "cost", "stock", "created_at"],
        "numeric_columns": ["price", "cost", "stock"],
        "date_columns": ["created_at"],
        "pk": "product_id",
    },
    "customers": {
        "file": "customers.csv",
        "required_columns": ["customer_id", "first_name", "last_name", "email", "join_date", "country"],
        "numeric_columns": [],
        "date_columns": ["join_date"],
        "pk": "customer_id",
    },
    "orders": {
        "file": "orders.csv",
        "required_columns": ["order_id", "customer_id", "order_date", "total_amount", "status"],
        "numeric_columns": ["total_amount"],
        "date_columns": ["order_date"],
        "pk": "order_id",
    },
    "order_items": {
        "file": "order_items.csv",
        "required_columns": ["order_item_id", "order_id", "product_id", "quantity", "unit_price"],
        "numeric_columns": ["quantity", "unit_price"],
        "date_columns": [],
        "pk": "order_item_id",
    },
    "reviews": {
        "file": "reviews.csv",
        "required_columns": ["review_id", "product_id", "customer_id", "rating", "comment", "review_date"],
        "numeric_columns": ["rating"],
        "date_columns": ["review_date"],
        "pk": "review_id",
    },
}


def abort(msg: str, exit_code: int = 1):
    log.error(msg)
    sys.exit(exit_code)


def check_data_dir():
    if not os.path.isdir(DATA_DIR):
        abort(f"Data directory not found: {DATA_DIR}")


def read_csv_for_table(table_name: str, meta: Dict) -> pd.DataFrame:
    file_path = os.path.join(DATA_DIR, meta["file"])
    log.info("Reading %s -> %s", table_name, file_path)
    if not os.path.isfile(file_path):
        abort(f"Missing CSV file for table '{table_name}': {file_path}")

    parse_dates = meta.get("date_columns", []) or None
    try:
        if parse_dates:
            df = pd.read_csv(file_path, parse_dates=parse_dates, keep_default_na=False, na_values=["", "NULL", "null"])
        else:
            df = pd.read_csv(file_path, keep_default_na=False, na_values=["", "NULL", "null"])
    except Exception as e:
        abort(f"Failed to read CSV for '{table_name}': {e}")

    # Normalize column names (strip)
    df.columns = [c.strip() if isinstance(c, str) else c for c in df.columns]
    return df


def validate_required_columns(table_name: str, df: pd.DataFrame, required_columns: List[str]):
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        abort(f"Table '{table_name}' is missing required columns: {missing}")


def coerce_and_validate_numerics(table_name: str, df: pd.DataFrame, numeric_columns: List[str]):
    if not numeric_columns:
        return

    problem_rows = {}
    for col in numeric_columns:
        if col not in df.columns:
            problem_rows[col] = "missing column"
            continue
        df[col] = pd.to_numeric(df[col], errors="coerce")
        na_count = df[col].isna().sum()
        if na_count > 0:
            # capture indices (small sample)
            indices = df[df[col].isna()].index.tolist()[:10]
            problem_rows[col] = {"na_count": int(na_count), "sample_indices": indices}

    if problem_rows:
        messages = []
        for k, v in problem_rows.items():
            if v == "missing column":
                messages.append(f"  - Numeric column '{k}' missing")
            else:
                messages.append(f"  - Numeric column '{k}' has {v['na_count']} NaNs (sample indices: {v['sample_indices']})")
        abort(f"Numeric validation failed for '{table_name}':\n" + "\n".join(messages))


def validate_primary_keys(table_name: str, df: pd.DataFrame, pk: str):
    if pk not in df.columns:
        abort(f"Primary key column '{pk}' missing for table '{table_name}'")
    # Check for null/empty pk
    null_mask = df[pk].isnull() | (df[pk].astype(str).str.strip() == "")
    null_count = int(null_mask.sum())
    if null_count > 0:
        sample_indices = df[null_mask].index.tolist()[:10]
        abort(f"Primary key '{pk}' contains {null_count} empty/null values in table '{table_name}' (sample indices: {sample_indices})")
    # Check duplicates
    dup_series = df[pk].duplicated()
    dup_count = int(dup_series.sum())
    if dup_count > 0:
        sample_indices = df[dup_series].index.tolist()[:10]
        abort(f"Primary key '{pk}' contains {dup_count} duplicate values in table '{table_name}' (sample indices: {sample_indices})")
    # Ensure string type for TEXT PKs
    df[pk] = df[pk].astype(str)


def normalize_dates(df: pd.DataFrame, date_columns: List[str]):
    # Convert to ISO8601-ish strings, allow empty if NaT
    for col in date_columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
            # Convert to ISO string without timezone for consistency
            df[col] = df[col].dt.strftime("%Y-%m-%dT%H:%M:%S").fillna("")


def create_tables(conn: sqlite3.Connection):
    cur = conn.cursor()
    log.info("Creating tables (if not exist) with explicit schema...")
    cur.executescript(
        """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
  product_id TEXT PRIMARY KEY,
  name TEXT,
  category TEXT,
  price REAL,
  cost REAL,
  stock INTEGER,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS customers (
  customer_id TEXT PRIMARY KEY,
  first_name TEXT,
  last_name TEXT,
  email TEXT,
  join_date TEXT,
  country TEXT
);

CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY,
  customer_id TEXT,
  order_date TEXT,
  total_amount REAL,
  status TEXT,
  FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS order_items (
  order_item_id TEXT PRIMARY KEY,
  order_id TEXT,
  product_id TEXT,
  quantity INTEGER,
  unit_price REAL,
  FOREIGN KEY(order_id) REFERENCES orders(order_id),
  FOREIGN KEY(product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS reviews (
  review_id TEXT PRIMARY KEY,
  product_id TEXT,
  customer_id TEXT,
  rating INTEGER,
  comment TEXT,
  review_date TEXT,
  FOREIGN KEY(product_id) REFERENCES products(product_id),
  FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
);
"""
    )
    conn.commit()
    log.info("Tables created/verified.")


def clear_tables(conn: sqlite3.Connection, table_order: List[str]):
    cur = conn.cursor()
    log.info("Clearing tables (DELETE FROM ...) in order: %s", table_order)
    for t in table_order:
        cur.execute(f"DELETE FROM {t};")
    # Note: don't commit here; let caller manage transaction
    log.info("Cleared existing table data.")


def insert_dataframe(conn: sqlite3.Connection, df: pd.DataFrame, table_name: str):
    # pandas.to_sql will append rows to existing table
    try:
        df.to_sql(table_name, conn, if_exists="append", index=False)
        log.info("Inserted %d rows into %s", len(df), table_name)
    except Exception as e:
        raise RuntimeError(f"Failed to insert into {table_name}: {e}")


def create_indexes(conn: sqlite3.Connection):
    cur = conn.cursor()
    log.info("Creating indexes (if not exists)...")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_item_order ON order_items(order_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_item_product ON order_items(product_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews(product_id);")
    conn.commit()
    log.info("Indexes ensured.")


def referential_checks(conn: sqlite3.Connection):
    cur = conn.cursor()
    summary = {}
    # Counts
    for t in TABLES.keys():
        cur.execute(f"SELECT COUNT(*) FROM {t};")
        summary[t] = int(cur.fetchone()[0])

    # Orders with missing customer
    cur.execute(
        "SELECT COUNT(*) FROM orders o LEFT JOIN customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL;"
    )
    missing_orders_customers = int(cur.fetchone()[0])

    # order_items with missing orders
    cur.execute(
        "SELECT COUNT(*) FROM order_items oi LEFT JOIN orders o ON oi.order_id = o.order_id WHERE o.order_id IS NULL;"
    )
    missing_items_orders = int(cur.fetchone()[0])

    # order_items with missing products
    cur.execute(
        "SELECT COUNT(*) FROM order_items oi LEFT JOIN products p ON oi.product_id = p.product_id WHERE p.product_id IS NULL;"
    )
    missing_items_products = int(cur.fetchone()[0])

    return summary, missing_orders_customers, missing_items_orders, missing_items_products


def main():
    log.info("Starting CSV -> SQLite ingestion")
    check_data_dir()

    # Read and validate all CSVs into dataframes
    dataframes = {}
    for table_name, meta in TABLES.items():
        df = read_csv_for_table(table_name, meta)

        # Required columns
        validate_required_columns(table_name, df, meta["required_columns"])

        # Validate primary key column presence and uniqueness/nulls
        validate_primary_keys(table_name, df, meta["pk"])

        # Coerce numeric fields and validate
        coerce_and_validate_numerics(table_name, df, meta["numeric_columns"])

        # Normalize dates to ISO strings
        normalize_dates(df, meta.get("date_columns", []))

        # Ensure PK is string type (TEXT)
        if meta["pk"] in df.columns:
            df[meta["pk"]] = df[meta["pk"]].astype(str)

        dataframes[table_name] = df

    # Connect to DB and create tables
    conn = sqlite3.connect(DB_PATH)
    # Use text_factory to ensure TEXT stays TEXT
    conn.text_factory = str
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
    except Exception:
        log.warning("Could not set PRAGMA foreign_keys (continuing)")

    create_tables(conn)

    # Load data inside a transaction
    # Deletion order: child tables first to avoid FK constraints issues (though we delete)
    deletion_order = ["order_items", "reviews", "orders", "products", "customers"]
    try:
        log.info("Beginning transaction for bulk insert...")
        conn.execute("BEGIN;")
        # Clear tables
        clear_tables(conn, deletion_order)

        # Insert in an order that respects foreign keys: products, customers, orders, order_items, reviews
        insert_order = ["products", "customers", "orders", "order_items", "reviews"]
        for t in insert_order:
            df = dataframes[t]
            # Ensure all DataFrame columns align in name and type
            insert_dataframe(conn, df, t)

        conn.commit()
        log.info("Transaction committed successfully.")
    except Exception as exc:
        conn.rollback()
        abort(f"Transaction failed and was rolled back: {exc}")

    # Create indexes
    create_indexes(conn)

    # Referential integrity checks and counts
    summary, missing_orders_customers, missing_items_orders, missing_items_products = referential_checks(conn)

    # Print summary
    log.info("Ingestion complete.")
    log.info("Row counts per table:")
    for t, c in summary.items():
        log.info("  - %s: %d", t, c)

    if missing_orders_customers == 0:
        log.info("All orders reference an existing customer: OK")
    else:
        log.warning("Orders with non-existent customer_id: %d", missing_orders_customers)

    if missing_items_orders == 0:
        log.info("All order_items reference an existing order: OK")
    else:
        log.warning("order_items with non-existent order_id: %d", missing_items_orders)

    if missing_items_products == 0:
        log.info("All order_items reference an existing product: OK")
    else:
        log.warning("order_items with non-existent product_id: %d", missing_items_products)

    # Index summary
    log.info("Created/ensured indexes: idx_orders_customer, idx_item_order, idx_item_product, idx_reviews_product")

    conn.close()
    log.info("Database connection closed.")
    print("\nIngestion complete.")  # final concise message for users


if __name__ == "__main__":
    main()
