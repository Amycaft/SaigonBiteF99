-- Author: 524H0002 (AI-assisted)
INSERT INTO hub (id, name, capacity, max_km) VALUES (1, 'District 1 Hub', 2, 10);
INSERT INTO brand (id, name) VALUES (1, 'Pho Brand'), (2, 'Banh Mi Brand');
INSERT INTO menu_item (id, brand_id, name, price) VALUES (1, 1, 'Beef Pho', 60000), (2, 2, 'Pork Banh Mi', 30000);
INSERT INTO hub_menu_item (hub_id, item_id, available) VALUES (1, 1, 1), (1, 2, 1);
INSERT INTO voucher (code, percent, min_subtotal, expires) VALUES ('SAVE10', 10, 50000, '2027-12-31');
