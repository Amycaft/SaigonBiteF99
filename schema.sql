-- Author: 524H0002 (AI-assisted)
PRAGMA foreign_keys=ON;

CREATE TABLE hub (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  capacity INTEGER NOT NULL,
  max_km REAL NOT NULL
);

CREATE TABLE brand (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE menu_item (
  id INTEGER PRIMARY KEY,
  brand_id INTEGER NOT NULL REFERENCES brand(id),
  name TEXT NOT NULL,
  price INTEGER NOT NULL CHECK(price > 0),
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE hub_menu_item (
  hub_id INTEGER NOT NULL REFERENCES hub(id),
  item_id INTEGER NOT NULL REFERENCES menu_item(id),
  available INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (hub_id, item_id)
);

CREATE TABLE voucher (
  code TEXT PRIMARY KEY,
  percent INTEGER,
  min_subtotal INTEGER,
  expires TEXT
);

CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  customer_id INTEGER,
  hub_id INTEGER NOT NULL REFERENCES hub(id),
  address TEXT,
  payment_method TEXT,
  voucher_code TEXT REFERENCES voucher(code),
  subtotal INTEGER,
  delivery_fee INTEGER,
  discount INTEGER,
  total INTEGER,
  status TEXT NOT NULL,
  reject_reason TEXT
);

CREATE TABLE order_line (
  order_id INTEGER NOT NULL REFERENCES orders(id),
  item_id INTEGER NOT NULL REFERENCES menu_item(id),
  quantity INTEGER CHECK(quantity > 0),
  unit_price INTEGER,
  PRIMARY KEY (order_id, item_id)
);
