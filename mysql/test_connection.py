
import mysql.connector
from dotenv import load_dotenv
from pathlib import Path
import os

# Load environment variables from .env at project root
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def get_mysql_port():
    """Retourne le port MySQL depuis MYSQL_PORT (3306 par defaut)."""
    raw_port = os.getenv("MYSQL_PORT")

    if raw_port is None or not raw_port.strip():
        return 3306

    try:
        return int(raw_port.strip())
    except ValueError as error:
        raise ValueError(
            "La variable d'environnement MYSQL_PORT doit etre un entier valide."
        ) from error


# Read MySQL configuration
config = {
    "host": os.getenv("MYSQL_HOST"),
    "port": get_mysql_port(),
    "user": os.getenv("MYSQL_USER"),
    "password": os.getenv("MYSQL_PASSWORD"),
    "database": os.getenv("MYSQL_DATABASE"),
}

if __name__ == "__main__":
    try:
        # Connect to MySQL
        connection = mysql.connector.connect(**config)

        if connection.is_connected():
            print("Successfully connected to MySQL!")

            cursor = connection.cursor()
            cursor.execute("SELECT DATABASE(), VERSION()")

            result = cursor.fetchone()

            print(f"Database: {result[0]}")
            print(f"MySQL version: {result[1]}")

            cursor.close()
            connection.close()
            print("Connection closed successfully.")

    except mysql.connector.Error as error:
        print(f"MySQL connection error: {error}")
