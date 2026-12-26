from flask import Flask
import os


def create_app():
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static"
    )

    app.config["SECRET_KEY"] = os.getenv(
        "SECRET_KEY",
        "agrimart-demo-secret-key-change-later"
    )

    app.config["UPLOAD_FOLDER"] = os.path.join(
        app.root_path, "..", "static", "uploads", "products"
    )

    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    from app.routes import main
    app.register_blueprint(main)

    return app