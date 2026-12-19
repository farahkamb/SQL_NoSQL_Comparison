
import mysql.connector
from dotenv import load_dotenv
import os

# Load environment variables from .env
load_dotenv()

# Read MySQL configuration
config = {
    "host": os.getenv("MYSQL_HOST"),
    "port": int(os.getenv("MYSQL_PORT")),
    "user": os.getenv("MYSQL_USER"),
    "password": os.getenv("MYSQL_PASSWORD"),
    "database": os.getenv("MYSQL_DATABASE"),
}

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
