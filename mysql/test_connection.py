
import sys
from pathlib import Path

import mysql.connector

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common.mysql_config import get_mysql_config, get_mysql_port  # noqa: E402

# Read MySQL configuration
config = get_mysql_config()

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
