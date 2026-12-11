# Author: 524H0002 (AI-assisted)
"""Controller layer: coordinates domain objects and data access."""
import sqlite3

from data import CatalogDAO, MenuDAO, OrderDAO
from domain import Order, OrderLine


def _name(value, label="Name"):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{label} is required")
    return value


def _price(value):
    try:
        price = int(value)
    except (TypeError, ValueError):
        raise ValueError("Price must be a whole number")
    if price <= 0:
        raise ValueError("Price must be greater than 0")
    return price


class PlaceOrderController:
    def __init__(self, db):
        self.menu_dao = MenuDAO(db)
        self.order_dao = OrderDAO(db)

    def hubs(self):
        return self.menu_dao.hubs()

    def menu(self, hub_id):
        return self.menu_dao.menu(hub_id)

    def quote(self, customer_id, hub_id, items, address, km, payment, code=None):
        max_km = self.menu_dao.max_km(hub_id)  # also checks the hub exists
        address = (address or "").strip()
        if not address:
            raise ValueError("Address is required")
        try:
            km = float(km)
        except (TypeError, ValueError):
            raise ValueError("Distance must be a number")
        if km != km or km < 0 or km > max_km:  # km != km catches NaN
            raise ValueError(f"Distance must be between 0 and {max_km:g} km")
        if payment not in ("Cash", "Online"):
            raise ValueError("Payment must be Cash or Online")
        lines = []
        for item_id, qty in (items or {}).items():
            try:
                qty = int(qty)
            except (TypeError, ValueError):
                raise ValueError("Quantity must be a whole number")
            if qty < 0:
                raise ValueError("Quantity cannot be negative")
            if qty == 0:
                continue
            price = self.menu_dao.price_if_available(hub_id, item_id)
            if price is None:
                raise ValueError(f"Item {item_id} is not available at this hub")
            lines.append(OrderLine(item_id, qty, price))
        if not lines:
            raise ValueError("Select at least one item")
        if self.menu_dao.hub_is_full(hub_id):
            raise ValueError("This hub is full and cannot take new orders")
        voucher = None
        code = (code or "").strip().upper()
        if code:
            voucher = self.menu_dao.voucher(code)
            if voucher is None:
                raise ValueError("Voucher does not exist")
        order = Order(customer_id, hub_id, address, payment, lines)
        order.price(km, voucher)
        return order

    def confirm(self, order):
        if self.menu_dao.hub_is_full(order.hub_id):
            raise ValueError("This hub is full and cannot take new orders")
        return self.order_dao.insert(order)


class KitchenController:
    def __init__(self, db):
        self.menu_dao = MenuDAO(db)
        self.order_dao = OrderDAO(db)

    def hubs(self):
        return self.menu_dao.hubs()

    def incoming(self, hub_id):
        return self.order_dao.incoming(hub_id)

    def _find(self, order_id):
        order = self.order_dao.find(order_id)
        if order is None:
            raise ValueError("Order not found")
        return order

    def confirm(self, order_id):
        order = self._find(order_id)
        order.confirm()
        self.order_dao.update_status(order)

    def reject(self, order_id, reason):
        order = self._find(order_id)
        order.reject(reason)
        self.order_dao.update_status(order)


class CatalogController:
    def __init__(self, db):
        self.dao = CatalogDAO(db)

    def add_brand(self, name):
        name = _name(name)
        try:
            return self.dao.add_brand(name)
        except sqlite3.IntegrityError:
            raise ValueError("Brand name already exists")

    def add_item(self, brand_id, name, price):
        name = _name(name)
        price = _price(price)
        return self.dao.add_item(brand_id, name, price)

    def list_all(self, table):
        return self.dao.list_all(table)

    def rename_brand(self, brand_id, name):
        name = _name(name)
        try:
            self.dao.rename_brand(brand_id, name)
        except sqlite3.IntegrityError:
            raise ValueError("Brand name already exists")

    def update_item(self, item_id, name, price):
        name = _name(name)
        price = _price(price)
        self.dao.update_item(item_id, name, price)

    def archive(self, table, row_id):
        self.dao.archive(table, row_id)
