import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
import os

# Load .env from the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Detect database environment
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3307"))

DB_CONFIG = {
    "host": DB_HOST,
    "port": DB_PORT,
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "agrimart_demo_db"),
    "autocommit": False
}

# Enable TLS certificate verification when connecting to TiDB
if DB_HOST != "127.0.0.1" and DB_HOST != "localhost":
    DB_CONFIG.update({
        "ssl_ca": os.getenv("DB_SSL_CA", "/etc/secrets/tidb-ca.pem"),
        "ssl_verify_cert": True,
        "ssl_verify_identity": True
    })


def get_db_connection():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        return connection

    except Error as error:
        print(f"Database connection error: {error}")
        return None