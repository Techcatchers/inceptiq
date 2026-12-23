"""A small synthetic business database, the same on every engine: ``customer`` and
``invoice`` (a foreign key, a code list, a decimal, a date, a personal column and a
binary one), plus a view. Names hold a space and a quote, as real ones do."""

import sqlite3
from decimal import Decimal

CUSTOMERS = [
    (f"C-{n:03d}", f"Client {n}", f"buyer{n}@client{n}.example") for n in range(1, 7)
]
STATUSES = ("paid", "unpaid", "on_account")
INVOICES = [
    (
        f"SI-{n:04d}",
        CUSTOMERS[n % 6][0],
        STATUSES[n % 3],
        Decimal(1000 + n * 37) / 100,
        f"2027-01-{1 + n % 28:02d}",
    )
    for n in range(1, 61)
]
TABLES = ("customer", "invoice", "open invoice")

SQLITE = """
CREATE TABLE customer (name TEXT PRIMARY KEY, customer_name TEXT NOT NULL, email TEXT,
  photo BLOB);
CREATE TABLE invoice (name TEXT PRIMARY KEY,
  customer TEXT NOT NULL REFERENCES customer(name), status TEXT NOT NULL,
  "grand total" NUMERIC(12, 2) NOT NULL, posted DATE NOT NULL);
CREATE VIEW "open invoice" AS SELECT name, status FROM invoice WHERE status <> 'paid';
"""
POSTGRES = """
CREATE SCHEMA sales;
CREATE TABLE sales.customer (name text PRIMARY KEY, customer_name text NOT NULL,
  email text, photo bytea);
COMMENT ON TABLE sales.customer IS 'Who buys';
CREATE TABLE sales.invoice (name text PRIMARY KEY,
  customer text NOT NULL REFERENCES sales.customer(name), status text NOT NULL,
  "grand total" numeric(12, 2) NOT NULL, posted date NOT NULL);
COMMENT ON COLUMN sales.invoice.status IS 'paid, unpaid or on_account';
CREATE VIEW sales."open invoice" AS SELECT name, status FROM sales.invoice
  WHERE status <> 'paid';
ANALYZE sales.customer; ANALYZE sales.invoice;
"""
MYSQL = [
    """CREATE TABLE customer (name VARCHAR(20) PRIMARY KEY,
      customer_name VARCHAR(80) NOT NULL, email VARCHAR(80), photo BLOB)
      COMMENT 'Who buys'""",
    """CREATE TABLE invoice (name VARCHAR(20) PRIMARY KEY, customer VARCHAR(20) NOT NULL,
      status ENUM('paid', 'unpaid', 'on_account') NOT NULL,
      `grand total` DECIMAL(12, 2) NOT NULL, posted DATE NOT NULL,
      CONSTRAINT fk_customer FOREIGN KEY (customer) REFERENCES customer (name))""",
    """CREATE VIEW `open invoice` AS SELECT name, status FROM invoice
      WHERE status <> 'paid'""",
]


def sqlite_bytes() -> bytes:
    """The world as a SQLite file's bytes, built in memory."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(SQLITE)
    conn.executemany("INSERT INTO customer VALUES (?, ?, ?, x'00')", CUSTOMERS)
    conn.executemany(
        "INSERT INTO invoice VALUES (?, ?, ?, ?, ?)",
        [(*row[:3], str(row[3]), row[4]) for row in INVOICES],
    )
    conn.commit()
    content = conn.serialize()
    conn.close()
    return content
