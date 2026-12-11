# Author: 524H0002 (AI-assisted)
import os
import re
import tempfile
import unittest

import data
from controllers import CatalogController, KitchenController, PlaceOrderController
from main import create_app


def standard(c, code=None, qty=2, km=5, hub_id=1):
    return c.quote(1, hub_id, {1: qty}, "12 Le Loi", km, "Cash", code)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.db = data.connect(":memory:")
        self.place = PlaceOrderController(self.db)
        self.kitchen = KitchenController(self.db)
        self.catalog = CatalogController(self.db)

    def count_orders(self):
        return self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]

    def test_T01_place_order_with_voucher(self):
        order = standard(self.place, "SAVE10")
        order_id = self.place.confirm(order)
        row = self.db.execute("SELECT subtotal, delivery_fee, discount, total, status FROM orders WHERE id=?",
                              (order_id,)).fetchone()
        self.assertEqual(tuple(row), (120000, 25000, 12000, 133000, "Placed"))
        line = self.db.execute("SELECT quantity, unit_price FROM order_line WHERE order_id=?",
                               (order_id,)).fetchone()
        self.assertEqual(tuple(line), (2, 60000))

    def test_T02_wrong_voucher(self):
        with self.assertRaises(ValueError):
            self.place.confirm(standard(self.place, "WRONG"))
        self.assertEqual(self.count_orders(), 0)

    def test_T03_hub_full(self):
        self.place.confirm(standard(self.place))
        self.place.confirm(standard(self.place))
        with self.assertRaises(ValueError):
            self.place.confirm(standard(self.place))
        self.assertEqual(self.count_orders(), 2)

    def test_T04_confirm(self):
        order_id = self.place.confirm(standard(self.place))
        self.kitchen.confirm(order_id)
        status = self.db.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()[0]
        self.assertEqual(status, "Confirmed")

    def test_T05_reject(self):
        order_id = self.place.confirm(standard(self.place))
        self.kitchen.reject(order_id, "Out of beef")
        row = self.db.execute("SELECT status, reject_reason FROM orders WHERE id=?", (order_id,)).fetchone()
        self.assertEqual(tuple(row), ("Rejected", "Out of beef"))

    def test_T06_reject_confirmed_order(self):
        order_id = self.place.confirm(standard(self.place))
        self.kitchen.confirm(order_id)
        with self.assertRaises(ValueError):
            self.kitchen.reject(order_id, "Too late")
        status = self.db.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()[0]
        self.assertEqual(status, "Confirmed")

    def test_T07_add_brand_and_item(self):
        brand_id = self.catalog.add_brand("Salad Brand")
        item_id = self.catalog.add_item(brand_id, "Green Salad", 45000)
        row = self.db.execute("SELECT name, price, active FROM menu_item WHERE id=?", (item_id,)).fetchone()
        self.assertEqual(tuple(row), ("Green Salad", 45000, 1))
        # the new item is orderable at every hub
        self.assertEqual(self.place.menu_dao.price_if_available(1, item_id), 45000)

    def test_T08_update_item(self):
        self.catalog.update_item(1, "Beef Pho L", 70000)
        row = self.db.execute("SELECT name, price FROM menu_item WHERE id=1").fetchone()
        self.assertEqual(tuple(row), ("Beef Pho L", 70000))

    def test_T09_archive_item(self):
        self.catalog.archive("menu_item", 1)
        self.assertEqual(self.db.execute("SELECT active FROM menu_item WHERE id=1").fetchone()[0], 0)
        with self.assertRaises(ValueError):
            standard(self.place)

    def test_extra_rules(self):
        self.assertEqual(data.MenuDAO(self.db).price_if_available(1, 1), 60000)
        with self.assertRaises(ValueError):
            self.place.quote(1, 1, {1: 1}, "", 2, "Cash")            # empty address
        with self.assertRaises(ValueError):
            standard(self.place, km=-1)                               # negative km
        with self.assertRaises(ValueError):
            standard(self.place, km=11)                               # beyond max_km
        with self.assertRaises(ValueError):
            self.place.quote(1, 1, {1: 1}, "x", 2, "Card")           # bad payment
        with self.assertRaises(ValueError):
            self.place.quote(1, 1, {1: 0}, "x", 2, "Cash")           # no items
        with self.assertRaises(ValueError):
            standard(self.place, qty=-1)                              # negative quantity
        self.assertEqual(standard(self.place, km=3.2).delivery_fee, 20000)
        self.catalog.archive("brand", 1)                              # brand archived
        with self.assertRaises(ValueError):
            standard(self.place)
        with self.assertRaises(ValueError):
            self.kitchen.reject(1, "")                                # unknown order


class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = os.path.join(self.tmp.name, "test.db")
        self.app = create_app(self.path)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def query(self, sql, args=()):
        db = data.connect(self.path)
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def form(self, **extra):
        values = {"hub_id": "1", "qty_1": "2", "qty_2": "0", "address": "12 Le Loi",
                  "km": "5", "payment": "Cash", "code": "SAVE10"}
        values.update(extra)
        return values

    def place_order_via_web(self):
        page = self.client.post("/order/calculate", data=self.form()).get_data(as_text=True)
        token = re.search(r'name="token" value="([0-9a-f]+)"', page).group(1)
        return self.client.post("/order/confirm", data=self.form(token=token))

    # UC1
    def test_uc1_success(self):
        page = self.client.post("/order/calculate", data=self.form()).get_data(as_text=True)
        self.assertIn("133,000 VND", page)
        token = re.search(r'name="token" value="([0-9a-f]+)"', page).group(1)
        resp = self.client.post("/order/confirm", data=self.form(token=token))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("Order #1 placed", self.client.get(resp.headers["Location"]).get_data(as_text=True))
        # same token again (browser back button) must not create a second order
        again = self.client.post("/order/confirm", data=self.form(token=token))
        self.assertEqual(again.status_code, 200)
        self.assertEqual(len(self.query("SELECT id FROM orders")), 1)

    def test_uc1_error(self):
        page = self.client.post("/order/calculate", data=self.form(address="")).get_data(as_text=True)
        self.assertIn("Address is required", page)
        page = self.client.post("/order/calculate", data=self.form(qty_1="abc")).get_data(as_text=True)
        self.assertIn("Quantity must be a whole number", page)
        self.assertEqual(len(self.query("SELECT id FROM orders")), 0)

    # UC2
    def test_uc2_success(self):
        self.place_order_via_web()
        page = self.client.get("/kitchen?hub_id=1").get_data(as_text=True)
        self.assertIn("#1", page)
        resp = self.client.post("/kitchen/1/confirm", data={"hub_id": "1"}, follow_redirects=True)
        self.assertIn("Order #1 confirmed", resp.get_data(as_text=True))
        self.assertEqual(self.query("SELECT status FROM orders WHERE id=1")[0][0], "Confirmed")

    def test_uc2_error(self):
        self.place_order_via_web()
        resp = self.client.post("/kitchen/1/reject", data={"hub_id": "1", "reason": ""}, follow_redirects=True)
        self.assertIn("A reject reason is required", resp.get_data(as_text=True))
        self.assertEqual(self.query("SELECT status FROM orders WHERE id=1")[0][0], "Placed")
        resp = self.client.post("/kitchen/99/confirm", data={"hub_id": "1"}, follow_redirects=True)
        self.assertIn("Order not found", resp.get_data(as_text=True))

    # UC3
    def test_uc3_success(self):
        resp = self.client.post("/admin/brand/add", data={"name": "Salad Brand"}, follow_redirects=True)
        self.assertIn("Salad Brand", resp.get_data(as_text=True))
        resp = self.client.post("/admin/item/add", data={"brand_id": "3", "name": "Green Salad", "price": "45000"},
                                follow_redirects=True)
        self.assertIn("Green Salad", resp.get_data(as_text=True))

    def test_uc3_error(self):
        resp = self.client.post("/admin/brand/add", data={"name": "Pho Brand"}, follow_redirects=True)
        self.assertIn("Brand name already exists", resp.get_data(as_text=True))
        resp = self.client.post("/admin/item/add", data={"brand_id": "1", "name": "X", "price": "abc"},
                                follow_redirects=True)
        self.assertIn("Price must be a whole number", resp.get_data(as_text=True))
        resp = self.client.post("/admin/item/1/update", data={"name": "", "price": "5"}, follow_redirects=True)
        self.assertIn("Name is required", resp.get_data(as_text=True))
        resp = self.client.post("/admin/brand/99/archive", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
