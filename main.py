# Author: 524H0002 (AI-assisted)
from flask import Flask

import data
import views


def create_app(db_path="saigonbite.db"):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path
    app.secret_key = "saigonbite-demo-secret"
    data.connect(db_path).close()  # create schema and seed once for a new file
    views.register(app)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
