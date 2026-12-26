from flask import Flask
from datetime import timedelta
from dotenv import load_dotenv
import os

# Load environment variables from the project .env file
load_dotenv()


def create_app():
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static"
    )

    app.config["SECRET_KEY"] = os.getenv(
        "SECRET_KEY",
        "agrimart-secure-session-key-2026-NEW"
    )

    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = False
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)

    app.config["UPLOAD_FOLDER"] = os.path.join(
        app.root_path,
        "..",
        "static",
        "uploads",
        "products"
    )

    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    from app.routes import main
    app.register_blueprint(main)

    return app