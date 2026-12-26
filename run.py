from app import create_app
from app.routes import initialize_demo_data

app = create_app()

# Prepare sample products and branch inventory
with app.app_context():
    initialize_demo_data()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)