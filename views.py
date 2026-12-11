# Author: 524H0002 (AI-assisted)
"""View layer: forms and pages only. No SQL and no business rules here."""
import secrets
import sqlite3

from flask import (current_app, flash, g, redirect, render_template, request,
                   session, url_for)

import data
from controllers import CatalogController, KitchenController, PlaceOrderController

CUSTOMER_ID = 1


def get_db():
    if "db" not in g:
        g.db = data.connect(current_app.config["DB_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _int(value, label):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number")


def _attempt(action, ok_message):
    """Run an action; show the result as a flash message, never a 500 page."""
    try:
        action()
        flash(ok_message, "ok")
    except ValueError as exc:
        flash(str(exc), "error")
    except sqlite3.IntegrityError:
        flash("That change conflicts with existing data.", "error")


class OrderView:
    def __init__(self, controller):
        self.c = controller

    def _read_form(self):
        qty = {}
        for key, value in request.form.items():
            if key.startswith("qty_"):
                qty[key[4:]] = value
        return {
            "hub_id": request.form.get("hub_id", ""),
            "address": request.form.get("address", ""),
            "km": request.form.get("km", ""),
            "payment": request.form.get("payment", "Cash"),
            "code": request.form.get("code", ""),
            "qty": qty,
        }

    def _quote(self, form):
        hub_id = _int(form["hub_id"], "Hub")
        items = {}
        for key, value in form["qty"].items():
            item_id = _int(key, "Item id")
            items[item_id] = 0 if str(value).strip() == "" else _int(value, "Quantity")
        return self.c.quote(CUSTOMER_ID, hub_id, items, form["address"], form["km"],
                            form["payment"], form["code"])

    def show(self, form=None, quote=None, token=None):
        hubs = self.c.hubs()
        form = form or {"hub_id": request.args.get("hub_id", ""), "address": "", "km": "",
                        "payment": "Cash", "code": "", "qty": {}}
        try:
            hub_id = _int(form["hub_id"], "Hub") if str(form["hub_id"]).strip() else None
        except ValueError as exc:
            flash(str(exc), "error")
            hub_id = None
        if hub_id is None and hubs:
            hub_id = hubs[0]["id"]
        menu = self.c.menu(hub_id) if hub_id is not None else []
        form["hub_id"] = hub_id
        return render_template("order.html", hubs=hubs, hub_id=hub_id, menu=menu,
                               form=form, quote=quote, token=token)

    def calculate(self):
        form = self._read_form()
        quote = token = None
        try:
            quote = self._quote(form)
            token = secrets.token_hex(8)
            session["order_token"] = token
        except ValueError as exc:
            flash(str(exc), "error")
        return self.show(form, quote, token)

    def confirm(self):
        form = self._read_form()
        sent = request.form.get("token", "")
        expected = session.pop("order_token", None)  # one-time token
        if not sent or sent != expected:
            flash("This confirmation is no longer valid. Please calculate the price again.", "error")
            return self.show(form)
        try:
            order = self._quote(form)  # price is recalculated on the server
            order_id = self.c.confirm(order)
        except ValueError as exc:
            flash(str(exc), "error")
            return self.show(form)
        flash(f"Order #{order_id} placed. Total: {order.total:,} VND", "ok")
        return redirect(url_for("order_page", hub_id=order.hub_id))


class KitchenView:
    def __init__(self, controller):
        self.c = controller

    def show(self):
        hubs = self.c.hubs()
        try:
            raw = request.args.get("hub_id", "")
            hub_id = _int(raw, "Hub") if raw.strip() else (hubs[0]["id"] if hubs else None)
        except ValueError as exc:
            flash(str(exc), "error")
            hub_id = hubs[0]["id"] if hubs else None
        orders = self.c.incoming(hub_id) if hub_id is not None else []
        return render_template("kitchen.html", hubs=hubs, hub_id=hub_id, orders=orders)

    def _back(self):
        return redirect(url_for("kitchen_page", hub_id=request.form.get("hub_id", "")))

    def confirm(self, order_id):
        _attempt(lambda: self.c.confirm(order_id), f"Order #{order_id} confirmed")
        return self._back()

    def reject(self, order_id):
        reason = request.form.get("reason", "")
        _attempt(lambda: self.c.reject(order_id, reason), f"Order #{order_id} rejected")
        return self._back()


class CatalogView:
    def __init__(self, controller):
        self.c = controller

    def show(self):
        return render_template("catalog.html", brands=self.c.list_all("brand"),
                               items=self.c.list_all("menu_item"))

    def _back(self):
        return redirect(url_for("catalog_page"))

    def add_brand(self):
        _attempt(lambda: self.c.add_brand(request.form.get("name")), "Brand added")
        return self._back()

    def rename_brand(self, brand_id):
        _attempt(lambda: self.c.rename_brand(brand_id, request.form.get("name")), "Brand renamed")
        return self._back()

    def archive_brand(self, brand_id):
        _attempt(lambda: self.c.archive("brand", brand_id), "Brand archived")
        return self._back()

    def add_item(self):
        def run():
            brand_id = _int(request.form.get("brand_id"), "Brand")
            self.c.add_item(brand_id, request.form.get("name"), request.form.get("price"))
        _attempt(run, "Menu item added")
        return self._back()

    def update_item(self, item_id):
        _attempt(lambda: self.c.update_item(item_id, request.form.get("name"),
                                            request.form.get("price")), "Menu item updated")
        return self._back()

    def archive_item(self, item_id):
        _attempt(lambda: self.c.archive("menu_item", item_id), "Menu item archived")
        return self._back()


def register(app):
    app.teardown_appcontext(close_db)
    app.jinja_env.filters["vnd"] = lambda n: f"{int(n):,} VND"

    def order_view():
        return OrderView(PlaceOrderController(get_db()))

    def kitchen_view():
        return KitchenView(KitchenController(get_db()))

    def catalog_view():
        return CatalogView(CatalogController(get_db()))

    @app.get("/")
    def home():
        return redirect(url_for("order_page"))

    @app.get("/order")
    def order_page():
        return order_view().show()

    @app.post("/order/calculate")
    def order_calculate():
        return order_view().calculate()

    @app.post("/order/confirm")
    def order_confirm():
        return order_view().confirm()

    @app.get("/kitchen")
    def kitchen_page():
        return kitchen_view().show()

    @app.post("/kitchen/<int:order_id>/confirm")
    def kitchen_confirm(order_id):
        return kitchen_view().confirm(order_id)

    @app.post("/kitchen/<int:order_id>/reject")
    def kitchen_reject(order_id):
        return kitchen_view().reject(order_id)

    @app.get("/admin")
    def catalog_page():
        return catalog_view().show()

    @app.post("/admin/brand/add")
    def brand_add():
        return catalog_view().add_brand()

    @app.post("/admin/brand/<int:brand_id>/rename")
    def brand_rename(brand_id):
        return catalog_view().rename_brand(brand_id)

    @app.post("/admin/brand/<int:brand_id>/archive")
    def brand_archive(brand_id):
        return catalog_view().archive_brand(brand_id)

    @app.post("/admin/item/add")
    def item_add():
        return catalog_view().add_item()

    @app.post("/admin/item/<int:item_id>/update")
    def item_update(item_id):
        return catalog_view().update_item(item_id)

    @app.post("/admin/item/<int:item_id>/archive")
    def item_archive(item_id):
        return catalog_view().archive_item(item_id)
