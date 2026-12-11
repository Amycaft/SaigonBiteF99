# Author: 524H0002 (AI-assisted)
"""Data access layer: all SQL lives here."""
import os
import sqlite3

from domain import Order, OrderLine, Voucher

HERE = os.path.dirname(os.path.abspath(__file__))
TABLES = ("brand", "menu_item")


def connect(path=":memory:"):
    """Open a connection. Schema and seed run only for a new database."""
    is_new = path == ":memory:" or not os.path.exists(path)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if is_new:
        for name in ("schema.sql", "seed.sql"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                db.executescript(f.read())
        db.execute("PRAGMA foreign_keys=ON")
    return db


class MenuDAO:
    def __init__(self, db):
        self.db = db

    def hubs(self):
        rows = self.db.execute("SELECT id, name FROM hub ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def menu(self, hub_id):
        rows = self.db.execute(
            """SELECT m.id, m.name, m.price, b.name AS brand_name
               FROM menu_item m
               JOIN brand b ON b.id = m.brand_id
               JOIN hub_menu_item h ON h.item_id = m.id
               WHERE h.hub_id = ? AND h.available = 1 AND m.active = 1 AND b.active = 1
               ORDER BY m.id""", (hub_id,)).fetchall()
        return [dict(r) for r in rows]

    def price_if_available(self, hub_id, item_id):
        row = self.db.execute(
            """SELECT m.price FROM menu_item m
               JOIN brand b ON b.id = m.brand_id
               JOIN hub_menu_item h ON h.item_id = m.id
               WHERE h.hub_id = ? AND m.id = ? AND h.available = 1
                 AND m.active = 1 AND b.active = 1""", (hub_id, item_id)).fetchone()
        return row["price"] if row else None

    def hub_is_full(self, hub_id):
        hub = self.db.execute("SELECT capacity FROM hub WHERE id = ?", (hub_id,)).fetchone()
        if hub is None:
            raise ValueError("Hub not found")
        count = self.db.execute(
            "SELECT COUNT(*) AS n FROM orders WHERE hub_id = ? AND status IN ('Placed','Confirmed')",
            (hub_id,)).fetchone()["n"]
        return count >= hub["capacity"]

    def max_km(self, hub_id):
        hub = self.db.execute("SELECT max_km FROM hub WHERE id = ?", (hub_id,)).fetchone()
        if hub is None:
            raise ValueError("Hub not found")
        return hub["max_km"]

    def voucher(self, code):
        row = self.db.execute(
            "SELECT code, percent, min_subtotal, expires FROM voucher WHERE code = ?", (code,)).fetchone()
        if row is None:
            return None
        return Voucher(row["code"], row["percent"], row["min_subtotal"], row["expires"])


class OrderDAO:
    def __init__(self, db):
        self.db = db

    def insert(self, order):
        with self.db:  # one transaction for orders + order_line
            cur = self.db.execute(
                """INSERT INTO orders (customer_id, hub_id, address, payment_method, voucher_code,
                       subtotal, delivery_fee, discount, total, status, reject_reason)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (order.customer_id, order.hub_id, order.address, order.payment_method,
                 order.voucher_code, order.subtotal, order.delivery_fee, order.discount,
                 order.total, order.status, order.reject_reason))
            order_id = cur.lastrowid
            for line in order.lines:
                self.db.execute(
                    "INSERT INTO order_line (order_id, item_id, quantity, unit_price) VALUES (?,?,?,?)",
                    (order_id, line.item_id, line.quantity, line.unit_price))
        order.id = order_id
        return order_id

    def _build(self, row):
        lines = [OrderLine(r["item_id"], r["quantity"], r["unit_price"]) for r in self.db.execute(
            "SELECT item_id, quantity, unit_price FROM order_line WHERE order_id = ? ORDER BY item_id",
            (row["id"],))]
        return Order(row["customer_id"], row["hub_id"], row["address"], row["payment_method"],
                     lines, row["voucher_code"], row["subtotal"], row["delivery_fee"],
                     row["discount"], row["total"], row["status"], row["reject_reason"], row["id"])

    def incoming(self, hub_id):
        rows = self.db.execute(
            "SELECT * FROM orders WHERE hub_id = ? AND status = 'Placed' ORDER BY id", (hub_id,)).fetchall()
        return [self._build(r) for r in rows]

    def find(self, order_id):
        row = self.db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return self._build(row) if row else None

    def update_status(self, order):
        with self.db:
            self.db.execute("UPDATE orders SET status = ?, reject_reason = ? WHERE id = ?",
                            (order.status, order.reject_reason, order.id))


class CatalogDAO:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _table(table):
        if table not in TABLES:
            raise ValueError("Unknown table")
        return table

    def add_brand(self, name):
        with self.db:
            cur = self.db.execute("INSERT INTO brand (name) VALUES (?)", (name,))
        return cur.lastrowid

    def add_item(self, brand_id, name, price):
        brand = self.db.execute("SELECT id FROM brand WHERE id = ? AND active = 1", (brand_id,)).fetchone()
        if brand is None:
            raise ValueError("Brand not found")
        with self.db:
            cur = self.db.execute(
                "INSERT INTO menu_item (brand_id, name, price) VALUES (?,?,?)", (brand_id, name, price))
            item_id = cur.lastrowid
            self.db.execute(
                "INSERT INTO hub_menu_item (hub_id, item_id, available) SELECT id, ?, 1 FROM hub", (item_id,))
        return item_id

    def list_all(self, table):
        table = self._table(table)
        if table == "brand":
            rows = self.db.execute("SELECT * FROM brand WHERE active = 1 ORDER BY id").fetchall()
        else:
            rows = self.db.execute(
                """SELECT m.*, b.name AS brand_name FROM menu_item m
                   JOIN brand b ON b.id = m.brand_id WHERE m.active = 1 ORDER BY m.id""").fetchall()
        return [dict(r) for r in rows]

    def rename_brand(self, brand_id, name):
        with self.db:
            cur = self.db.execute("UPDATE brand SET name = ? WHERE id = ? AND active = 1", (name, brand_id))
        if cur.rowcount == 0:
            raise ValueError("Brand not found")

    def update_item(self, item_id, name, price):
        with self.db:
            cur = self.db.execute(
                "UPDATE menu_item SET name = ?, price = ? WHERE id = ? AND active = 1", (name, price, item_id))
        if cur.rowcount == 0:
            raise ValueError("Menu item not found")

    def archive(self, table, row_id):
        table = self._table(table)
        with self.db:
            cur = self.db.execute(f"UPDATE {table} SET active = 0 WHERE id = ? AND active = 1", (row_id,))
        if cur.rowcount == 0:
            raise ValueError("Record not found")
