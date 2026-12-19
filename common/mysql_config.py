"""Configuration MySQL centralisee (evite toute collision avec mysql-connector-python).

Variables lues dans .env (a la racine du projet) :
- MYSQL_HOST
- MYSQL_PORT (optionnel, 3306 par defaut si absent ou vide)
- MYSQL_USER
- MYSQL_PASSWORD
- MYSQL_DATABASE

Aucun mot de passe n'est jamais affiche dans les messages d'erreur.
"""

import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent


def load_project_env() -> None:
    """Charge le fichier .env situe a la racine du projet."""
    load_dotenv(ROOT_DIR / ".env")


def get_mysql_port() -> int:
    """Retourne le port MySQL depuis MYSQL_PORT (3306 par defaut)."""
    load_project_env()
    raw_port = os.getenv("MYSQL_PORT")

    if raw_port is None or not raw_port.strip():
        return 3306

    try:
        port = int(raw_port.strip())
    except ValueError as error:
        raise ValueError(
            "La variable d'environnement MYSQL_PORT doit etre un entier valide."
        ) from error

    if not (1 <= port <= 65535):
        raise ValueError(
            "La variable d'environnement MYSQL_PORT doit etre comprise entre 1 et 65535."
        )

    return port


def get_mysql_config(database: str | None = None, autocommit: bool | None = None) -> dict:
    """Retourne la configuration de connexion MySQL."""
    load_project_env()

    config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": get_mysql_port(),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": database if database is not None else os.getenv("MYSQL_DATABASE", "ecommerce"),
    }

    if autocommit is not None:
        config["autocommit"] = autocommit

    return config
