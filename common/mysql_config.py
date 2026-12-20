"""Configuration MySQL centralisee (evite toute collision avec mysql-connector-python).

Variables lues dans .env (a la racine du projet) :
- MYSQL_HOST
- MYSQL_PORT (optionnel, 3306 par defaut si absent ou vide)
- MYSQL_USER
- MYSQL_PASSWORD
- MYSQL_DATABASE
- MYSQL_SSL_CA (optionnel, chemin vers le certificat CA pour TLS, ex. TiDB Cloud)
- MYSQL_SSL_VERIFY (optionnel, true/false ; true par defaut si MYSQL_SSL_CA est defini)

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


def _parse_optional_bool(raw: str | None, default: bool, env_var: str) -> bool:
    if raw is None or not raw.strip():
        return default
    norm = raw.strip().lower()
    if norm in {"1", "true", "yes", "on"}:
        return True
    if norm in {"0", "false", "no", "off"}:
        return False
    raise ValueError(
        f"La variable d'environnement {env_var} doit etre un booleen valide (true/false)."
    )


def get_mysql_ssl_config() -> dict:
    """Retourne les options TLS/SSL optionnelles pour mysql-connector-python.

    Si MYSQL_SSL_CA est absent ou vide, aucune option SSL n'est ajoutee afin de
    conserver une retrocompatibilite totale avec MySQL local.
    """
    load_project_env()
    raw_ca = os.getenv("MYSQL_SSL_CA")
    if raw_ca is None or not raw_ca.strip():
        return {}

    ca_path = Path(raw_ca.strip())
    if not ca_path.is_file():
        raise ValueError(
            f"Certificat TLS MySQL introuvable pour MYSQL_SSL_CA : {ca_path}"
        )

    verify_cert = _parse_optional_bool(
        os.getenv("MYSQL_SSL_VERIFY"),
        default=True,
        env_var="MYSQL_SSL_VERIFY",
    )
    return {
        "ssl_ca": str(ca_path),
        "ssl_verify_cert": verify_cert,
        "ssl_verify_identity": verify_cert,
    }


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

    ssl_config = get_mysql_ssl_config()
    if ssl_config:
        config.update(ssl_config)

    if autocommit is not None:
        config["autocommit"] = autocommit

    return config
