<!-- Author: 524H0002 (AI-assisted) -->
# SaigonBite demo (UC1, UC2, UC3)

Flask + SQLite demo of three use cases:
- UC1 Place an order (Customer, always customer_id=1)
- UC2 Confirm or reject an incoming order (Kitchen staff)
- UC3 Manage brands and menu items (Administrator)

## Run on Windows (PowerShell, Python 3.10+)
```
cd saigonbite
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m unittest -v
python main.py
```
Open http://127.0.0.1:5000. The file `saigonbite.db` is created (schema + seed) on first start.
To reset the data, stop the server and delete `saigonbite.db`.

## Layers
views.py (View) -> controllers.py (Controller) -> domain.py (Domain) and data.py (Data access) -> SQLite.
