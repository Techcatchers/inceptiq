"""The demo's business database (ADR 0013 §12, decision 2): a MariaDB ``erp_demo``
shaped like the ERPNext fork's tables, so PROTOLAB's frame maps to the names the fork's
code reads. Standard library only: it writes SQL.

``python -m synthetic.erp_db`` writes ``synthetic/out/erp_db.sql``, which compose's
``demo-erpdb`` (profile ``dbs``) runs at its first start. It holds the tables, their
foreign keys (ERPNext itself declares none; joins need them here), the deterministic
rows, a read-only user ``iq_reader`` and, for QA's read-only tests, ``iq_writer``,
who may write. Every value is synthetic: no real company, person or deal. The story
still reads CR-1042: ``DL-4471`` is invoiced at $300,000 and credited $75,000, and
``DL-4502`` carries the $50,000 on-account credit note ``CM-2207``.
"""

import argparse
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

SEED = 1042
OUT = Path(__file__).resolve().parent / "out" / "erp_db.sql"
READER_PASSWORD = "iq-reader-local"  # noqa: S105 - a local, synthetic demo database
WRITER_PASSWORD = "iq-writer-local"  # noqa: S105 - as above, for QA only
"""Local values for a database that holds synthetic rows only, as ``.env.example``'s."""

SCHEMA = """
CREATE TABLE `tabCustomer` (
  `name` VARCHAR(140) PRIMARY KEY,
  `customer_name` VARCHAR(140) NOT NULL,
  `customer_group` VARCHAR(140) NOT NULL,
  `territory` VARCHAR(140) NOT NULL,
  `email_id` VARCHAR(140),
  `mobile_no` VARCHAR(40),
  `creation` DATETIME NOT NULL
) COMMENT 'Customers, as ERPNext names them';
CREATE TABLE `tabSales Person` (
  `name` VARCHAR(140) PRIMARY KEY,
  `sales_person_name` VARCHAR(140) NOT NULL,
  `employee` VARCHAR(140),
  `enabled` TINYINT(1) NOT NULL DEFAULT 1
);
CREATE TABLE `tabSales Invoice` (
  `name` VARCHAR(140) PRIMARY KEY,
  `customer` VARCHAR(140) NOT NULL,
  `deal_id` VARCHAR(40),
  `posting_date` DATE NOT NULL,
  `currency` VARCHAR(3) NOT NULL,
  `net_total` DECIMAL(18, 2) NOT NULL,
  `grand_total` DECIMAL(18, 2) NOT NULL,
  `status` VARCHAR(40) NOT NULL,
  `is_return` TINYINT(1) NOT NULL DEFAULT 0,
  `return_against` VARCHAR(140),
  `docstatus` INT NOT NULL,
  CONSTRAINT `fk_si_customer` FOREIGN KEY (`customer`) REFERENCES `tabCustomer` (`name`),
  CONSTRAINT `fk_si_return` FOREIGN KEY (`return_against`)
    REFERENCES `tabSales Invoice` (`name`)
) COMMENT 'Invoices; a return (credit note) has is_return = 1';
CREATE TABLE `tabSales Invoice Item` (
  `name` VARCHAR(140) PRIMARY KEY,
  `parent` VARCHAR(140) NOT NULL,
  `item_code` VARCHAR(140) NOT NULL,
  `qty` DECIMAL(18, 3) NOT NULL,
  `rate` DECIMAL(18, 2) NOT NULL,
  `amount` DECIMAL(18, 2) NOT NULL,
  CONSTRAINT `fk_sii_parent` FOREIGN KEY (`parent`) REFERENCES `tabSales Invoice` (`name`)
);
CREATE TABLE `tabSales Team` (
  `name` VARCHAR(140) PRIMARY KEY,
  `parent` VARCHAR(140) NOT NULL,
  `sales_person` VARCHAR(140) NOT NULL,
  `allocated_percentage` DECIMAL(9, 2) NOT NULL,
  `allocated_amount` DECIMAL(18, 2) NOT NULL,
  CONSTRAINT `fk_st_parent` FOREIGN KEY (`parent`) REFERENCES `tabSales Invoice` (`name`),
  CONSTRAINT `fk_st_person` FOREIGN KEY (`sales_person`)
    REFERENCES `tabSales Person` (`name`)
);
CREATE TABLE `tabPayment Entry` (
  `name` VARCHAR(140) PRIMARY KEY,
  `party` VARCHAR(140) NOT NULL,
  `payment_type` VARCHAR(40) NOT NULL,
  `posting_date` DATE NOT NULL,
  `paid_amount` DECIMAL(18, 2) NOT NULL,
  `reference_no` VARCHAR(140),
  CONSTRAINT `fk_pe_party` FOREIGN KEY (`party`) REFERENCES `tabCustomer` (`name`)
);
"""
USERS = f"""
CREATE USER IF NOT EXISTS 'iq_reader'@'%' IDENTIFIED BY '{READER_PASSWORD}';
GRANT SELECT, SHOW VIEW ON erp_demo.* TO 'iq_reader'@'%';
CREATE USER IF NOT EXISTS 'iq_writer'@'%' IDENTIFIED BY '{WRITER_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON erp_demo.* TO 'iq_writer'@'%';
"""
GROUPS = ("Commercial", "Enterprise", "Government", "Non Profit")
TERRITORIES = ("North", "South", "East", "West")
STATUSES = ("Paid", "Unpaid", "Overdue", "Partly Paid")
ITEMS = ("SUB-ANNUAL", "SUB-MONTHLY", "SVC-ONBOARD", "SVC-TRAINING")
PEOPLE = (
    "Ada Brandt",
    "Ravi Okafor",
    "Mina Castell",
    "Theo Lindqvist",
    "Lena Duarte",
    "Sam Whitlock",
    "Iris Novak",
    "Omar Fenwick",
)
START = date(2026, 10, 1)


def _quote(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, Decimal)):
        return str(value)
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def _insert(table: str, rows: list[tuple[object, ...]]) -> str:
    values = ",\n".join("(" + ", ".join(_quote(v) for v in row) + ")" for row in rows)
    return f"INSERT INTO `{table}` VALUES\n{values};\n"


def _customers(rng: random.Random) -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for n in range(1, 61):
        name = f"CUST-{n:04d}"
        rows.append(
            (
                name,
                f"Kestrel Client {n:02d}",
                rng.choice(GROUPS),
                rng.choice(TERRITORIES),
                f"buyer{n:02d}@client{n:02d}.example",
                f"+1-555-01{n:02d}",
                f"2026-0{1 + n % 9}-1{n % 10} 09:00:00",
            )
        )
    return rows


def _people() -> list[tuple[object, ...]]:
    return [
        (f"R-{n:03d}", person, f"HR-EMP-{n:05d}", 1)
        for n, person in zip((17, 22, 31, 40, 41, 52, 63, 77), PEOPLE, strict=True)
    ]


def _money(cents: int) -> Decimal:
    return Decimal(cents) / 100


def _invoices(rng: random.Random) -> list[tuple[object, ...]]:
    """120 invoices, then the story's two: DL-4471's and its credit, DL-4502's
    on-account credit note."""
    rows: list[tuple[object, ...]] = []
    for n in range(1, 121):
        cents = rng.randrange(500_000, 9_000_000, 100)
        day = START + timedelta(days=rng.randrange(0, 150))
        rows.append(
            (
                f"SINV-{n:05d}",
                f"CUST-{rng.randrange(1, 61):04d}",
                f"DL-{4000 + n}",
                day.isoformat(),
                "USD",
                _money(cents),
                _money(cents),
                rng.choice(STATUSES),
                0,
                None,
                1,
            )
        )
    hero = ("SINV-4471", "CUST-0007", "DL-4471", "2027-01-12", "USD")
    rows += [
        (*hero, _money(30_000_000), _money(30_000_000), "Paid", 0, None, 1),
        (
            "SINV-4471-RET",
            "CUST-0007",
            "DL-4471",
            "2027-02-03",
            "USD",
            _money(-7_500_000),
            _money(-7_500_000),
            "Return",
            1,
            "SINV-4471",
            1,
        ),
        (
            "SINV-4502",
            "CUST-0012",
            "DL-4502",
            "2027-01-20",
            "USD",
            _money(30_000_000),
            _money(30_000_000),
            "Paid",
            0,
            None,
            1,
        ),
        (
            "CM-2207",
            "CUST-0012",
            "DL-4502",
            "2027-01-28",
            "USD",
            _money(-5_000_000),
            _money(-5_000_000),
            "Credit Note Issued",
            1,
            None,
            1,
        ),
    ]
    return rows


def _children(
    rng: random.Random, invoices: list[tuple[object, ...]]
) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    """One item and one sales-team row per invoice, credited to a rep."""
    reps = [str(p[0]) for p in _people()]
    items: list[tuple[object, ...]] = []
    team: list[tuple[object, ...]] = []
    for n, invoice in enumerate(invoices, 1):
        total = invoice[6]
        assert isinstance(total, Decimal)  # noqa: S101 - built above
        items.append((f"SII-{n:05d}", invoice[0], rng.choice(ITEMS), 1, total, total))
        rep = "R-017" if invoice[2] == "DL-4471" else rng.choice(reps)
        team.append((f"ST-{n:05d}", invoice[0], rep, Decimal(100), total))
    return items, team


def _payments(rng: random.Random) -> list[tuple[object, ...]]:
    return [
        (
            f"PE-{n:05d}",
            f"CUST-{rng.randrange(1, 61):04d}",
            "Receive",
            (START + timedelta(days=rng.randrange(0, 160))).isoformat(),
            _money(rng.randrange(500_000, 9_000_000, 100)),
            f"WIRE-{rng.randrange(10_000, 99_999)}",
        )
        for n in range(1, 81)
    ]


def table_rows(seed: int = SEED) -> dict[str, list[tuple[object, ...]]]:
    """Deterministic rows shared by the MariaDB and BigQuery synthetic loaders."""
    rng = random.Random(seed)  # noqa: S311 - synthetic rows, not security
    customers = _customers(rng)
    invoices = _invoices(rng)
    items, team = _children(rng, invoices)
    return {
        "tabCustomer": customers,
        "tabSales Person": _people(),
        "tabSales Invoice": invoices,
        "tabSales Invoice Item": items,
        "tabSales Team": team,
        "tabPayment Entry": _payments(rng),
    }


def render(seed: int = SEED) -> str:
    """The whole script, the same for the same seed."""
    rows = table_rows(seed)
    parts = [
        "-- Generated by synthetic/erp_db.py: synthetic rows only.\n",
        "USE erp_demo;\n",
        SCHEMA,
        *(_insert(name, values) for name, values in rows.items()),
        USERS,
    ]
    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the demo database's SQL.")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    out: Path = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(), encoding="utf-8")


if __name__ == "__main__":
    main()
