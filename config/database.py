import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
import os

# Load .env from the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3307,
    "user": "root",
    "password": os.getenv("DB_PASSWORD", ""),
    "database": "agrimart_demo_db",
    "autocommit": False
}


def get_db_connection():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        return connection

    except Error as error:
        print(f"Database connection error: {error}")
        return None