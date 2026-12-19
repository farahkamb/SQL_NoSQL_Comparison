"""Configuration MongoDB centralisee pour les scripts du projet.

Variables attendues dans .env :
- MONGO_URI (ou MONGODB_URI en compatibilite transitoire)
- MONGO_DB_REFERENCES
- MONGO_DB_EMBEDDED

Aucune valeur par defaut silencieuse n'est utilisee afin d'eviter
toute connexion accidentelle a une mauvaise base de donnees.
Aucun identifiant ou mot de passe n'est jamais affiche dans les erreurs.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent

VALID_MONGO_SCHEMES = {"mongodb", "mongodb+srv"}
INVALID_DB_CHARS_RE = re.compile(r'[/\\. "$*<>:|?\x00]')
MAX_DB_NAME_LENGTH = 63


@dataclass(frozen=True)
class MongoConfig:
    uri: str
    db_references: str
    db_embedded: str


def load_project_env() -> None:
    """Charge le fichier .env situe a la racine du projet."""
    load_dotenv(ROOT_DIR / ".env")


def _clean_env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _validate_mongo_uri(uri: str) -> str:
    """Valide la structure generale de l'URI sans jamais l'afficher."""
    if any(ch.isspace() for ch in uri):
        raise RuntimeError(
            "URI MongoDB invalide : espaces interdits dans MONGO_URI/MONGODB_URI."
        )

    parts = urlsplit(uri)
    if parts.scheme not in VALID_MONGO_SCHEMES:
        raise RuntimeError(
            "URI MongoDB invalide : le schema doit etre 'mongodb://' ou 'mongodb+srv://'."
        )

    if not parts.netloc:
        raise RuntimeError(
            "URI MongoDB invalide : hote manquant dans MONGO_URI/MONGODB_URI."
        )

    return uri


def _validate_db_name(value: str, env_var: str) -> str:
    """Valide un nom de base MongoDB."""
    if len(value) > MAX_DB_NAME_LENGTH:
        raise RuntimeError(
            f"Nom de base MongoDB invalide pour {env_var} : "
            f"longueur maximale {MAX_DB_NAME_LENGTH} caracteres."
        )

    if INVALID_DB_CHARS_RE.search(value):
        raise RuntimeError(
            f"Nom de base MongoDB invalide pour {env_var} : "
            "caracteres interdits detectes."
        )

    return value


def get_mongo_uri() -> str:
    """Retourne l'URI MongoDB sans valeur par defaut silencieuse.

    Accepte MONGO_URI (prioritaire) ou MONGODB_URI (compatibilite Phase 1).
    Leve une erreur explicite si aucune variable n'est definie ou si les
    deux variables sont definies avec des valeurs differentes.
    """
    load_project_env()

    mongo_uri = _clean_env("MONGO_URI")
    mongodb_uri = _clean_env("MONGODB_URI")

    if mongo_uri and mongodb_uri and mongo_uri != mongodb_uri:
        raise RuntimeError(
            "Configuration MongoDB incoherente : MONGO_URI et MONGODB_URI "
            "sont toutes deux definies avec des valeurs differentes. "
            "Aligner ces deux variables dans .env (voir .env.example)."
        )

    uri = mongo_uri or mongodb_uri

    if not uri:
        raise RuntimeError(
            "Variable d'environnement manquante : MONGO_URI "
            "(ou MONGODB_URI). Renseigner .env a partir de .env.example."
        )

    return _validate_mongo_uri(uri)


def get_db_name(env_var: str) -> str:
    """Retourne le nom d'une base MongoDB obligatoire depuis .env."""
    load_project_env()

    value = _clean_env(env_var)

    if not value:
        raise RuntimeError(
            f"Variable d'environnement manquante : {env_var}. "
            "Renseigner .env a partir de .env.example."
        )

    return _validate_db_name(value, env_var)


def get_db_references() -> str:
    """Retourne le nom de la base MongoDB du modele references."""
    return get_db_name("MONGO_DB_REFERENCES")


def get_db_embedded() -> str:
    """Retourne le nom de la base MongoDB du modele imbrique."""
    return get_db_name("MONGO_DB_EMBEDDED")


def get_mongo_config() -> MongoConfig:
    """Charge et valide la configuration MongoDB complete."""
    load_project_env()

    uri = get_mongo_uri()
    missing = []

    db_references = _clean_env("MONGO_DB_REFERENCES")
    if not db_references:
        missing.append("MONGO_DB_REFERENCES")

    db_embedded = _clean_env("MONGO_DB_EMBEDDED")
    if not db_embedded:
        missing.append("MONGO_DB_EMBEDDED")

    if missing:
        raise RuntimeError(
            "Variables d'environnement MongoDB manquantes : "
            + ", ".join(missing)
            + ". Renseigner .env a partir de .env.example."
        )

    if db_references == db_embedded:
        raise RuntimeError(
            "Configuration MongoDB invalide : MONGO_DB_REFERENCES et "
            "MONGO_DB_EMBEDDED doivent designer deux bases distinctes."
        )

    _validate_db_name(db_references, "MONGO_DB_REFERENCES")
    _validate_db_name(db_embedded, "MONGO_DB_EMBEDDED")

    return MongoConfig(
        uri=uri,
        db_references=db_references,
        db_embedded=db_embedded,
    )
