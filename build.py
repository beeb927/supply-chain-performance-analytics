"""Build SQL-based Power BI inputs from the original Olist ZIP."""
import argparse
import csv
import io
import sqlite3
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

TABLES = {
    "customers": ("olist_customers_dataset.csv", ("customer_id", "customer_state"), 1),
    "orders": ("olist_orders_dataset.csv", (
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ), 1),
    "order_items": ("olist_order_items_dataset.csv", ("order_id", "order_item_id", "product_id"), 2),
    "products": ("olist_products_dataset.csv", ("product_id", "product_category_name"), 1),
    "category_names": ("product_category_name_translation.csv", (
        "product_category_name", "product_category_name_english",
    ), 1),
}
EXPORTS = {
    "order_fact": "order_id",
    "category_fact": "order_id, category",
    "regional_summary": "late_orders DESC, customer_state",
    "category_summary": "late_orders DESC, category",
    "data_quality": "metric",
}


def load_tables(db, archive):
    members = {}
    for member in archive.infolist():
        if not member.is_dir():
            members.setdefault(PurePosixPath(member.filename).name, []).append(member)
    for table, (filename, columns, key_size) in TABLES.items():
        matches = members.get(filename, [])
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one {filename} in the ZIP.")
        definitions = []
        for index, column in enumerate(columns):
            definition = f"{column} TEXT"
            if index < key_size:
                definition += f" NOT NULL CHECK (trim({column}) <> '')"
            definitions.append(definition)
        schema = ", ".join(definitions)
        key = ", ".join(columns[:key_size])
        db.execute(f"CREATE TABLE {table} ({schema}, PRIMARY KEY ({key}))")
        with archive.open(matches[0]) as stream, io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            rows = csv.DictReader(text)
            missing = set(columns) - set(rows.fieldnames or [])
            if missing:
                raise ValueError(f"{filename} is missing columns: {', '.join(sorted(missing))}")
            placeholders = ", ".join("?" for _ in columns)
            db.executemany(
                f"INSERT INTO {table} VALUES ({placeholders})",
                (tuple(row[column] for column in columns) for row in rows),
            )


def export(db, output):
    counts = dict(db.execute("SELECT metric, value FROM data_quality"))
    accounted_for = sum(counts[key] for key in (
        "non_delivered_orders", "delivered_without_usable_dates", "eligible_delivered_orders",
    ))
    if counts["source_orders"] != accounted_for or not counts["eligible_delivered_orders"]:
        raise ValueError("Order counts do not reconcile or no eligible orders were found.")
    if db.execute("SELECT COUNT(DISTINCT order_id) FROM category_fact").fetchone()[0] != counts["eligible_delivered_orders"]:
        raise ValueError("Category order coverage does not reconcile with the order fact.")
    output.mkdir(parents=True, exist_ok=True)
    for view, order in EXPORTS.items():
        rows = db.execute(f"SELECT * FROM {view} ORDER BY {order}")
        destination = output / f"{view}.csv"
        temporary = destination.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([column[0] for column in rows.description])
            writer.writerows(rows)
        temporary.replace(destination)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        with sqlite3.connect(":memory:") as db, ZipFile(args.archive) as archive:
            load_tables(db, archive)
            db.executescript(Path(__file__).with_name("analysis.sql").read_text(encoding="utf-8"))
            counts = export(db, args.output)
    except (BadZipFile, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Build failed: {error}\n")
    total, late = counts["eligible_delivered_orders"], counts["late_orders"]
    print(f"Exported {len(EXPORTS)} CSVs to {args.output}")
    print(f"{late:,} late orders among {total:,} eligible deliveries ({late / total:.2%})")


if __name__ == "__main__":
    main()
