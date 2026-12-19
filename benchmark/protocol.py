"""Protocole experimental commun (v2.0) pour les benchmarks SQL vs NoSQL.

Ce module centralise :
- La collecte des metadonnees materielles et logicielles (sans secrets).
- Le calcul statistique harmonise (moyenne, mediane, ecart-type, min, max, P95, P99).
- La selection deterministe des parametres Q1-Q10 identique entre les trois modeles.
- Le formatage CSV/JSON et l'organisation des dossiers de resultats.
"""

from __future__ import annotations

import csv
import json
import math
import platform
import re
import statistics
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import psutil


ROOT_DIR = Path(__file__).resolve().parent.parent
RESULTS_ROOT = ROOT_DIR / "benchmark" / "results"

PROTOCOL_VERSION = "2.0"
DEFAULT_WARMUPS = 3
DEFAULT_REPETITIONS = 20

ALL_TABLES = [
    "clients",
    "categories",
    "produits",
    "stocks",
    "commandes",
    "lignes_commande",
    "paiements",
    "audit_prix",
]

EMBEDDED_COLLECTIONS = [
    "clients",
    "categories",
    "produits",
    "commandes",
    "audit_prix",
]

QUERY_DESCRIPTIONS = {
    "Q1": "Commandes d'un client",
    "Q2": "Details complets d'une commande",
    "Q3": "Commandes entre deux dates",
    "Q4": "Chiffre d'affaires mensuel (paiements acceptes)",
    "Q5": "Top 10 des produits les plus vendus",
    "Q6": "Commandes et CA par ville",
    "Q7": "Historique des paiements d'un client",
    "Q8": "Produits en stock faible",
    "Q9": "Modification du statut d'une commande",
    "Q10": "Modification transactionnelle du prix et audit",
}

_SECRET_URI_RE = re.compile(r"mongodb(\+srv)?://[^\s'\"<>]+", re.IGNORECASE)


def sanitize_error(error: Any) -> str:
    """Masque toute URI MongoDB potentielle dans un message d'erreur."""
    text = str(error)
    return _SECRET_URI_RE.sub("mongodb://[REDACTED]", text)


def get_git_commit() -> str:
    """Retourne le hash court du commit Git courant, ou 'unknown'."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
            timeout=5,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        pass
    return "unknown"


def get_driver_versions() -> dict[str, str]:
    """Retourne les versions des principaux pilotes Python installes."""
    versions: dict[str, str] = {}
    for module_name in ["mysql.connector", "pymongo", "pandas", "matplotlib", "psutil"]:
        try:
            top = module_name.split(".")[0]
            mod = __import__(module_name, fromlist=["__version__"])
            versions[module_name] = str(
                getattr(mod, "__version__", getattr(__import__(top), "__version__", "installed"))
            )
        except Exception:
            versions[module_name] = "unavailable"
    return versions


def get_environment_metadata() -> dict[str, Any]:
    """Collecte l'environnement materiel et logiciel sans aucune information sensible."""
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(ROOT_DIR))
    return {
        "protocol_version": PROTOCOL_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": get_git_commit(),
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_processor": platform.processor(),
        "cpu_physical_cores": psutil.cpu_count(logical=False),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "ram_total_gib": round(vm.total / (1024 ** 3), 2),
        "ram_available_gib": round(vm.available / (1024 ** 3), 2),
        "disk_total_gib": round(disk.total / (1024 ** 3), 2),
        "disk_free_gib": round(disk.free / (1024 ** 3), 2),
        "drivers": get_driver_versions(),
    }


def percentile(values: list[float], percent: float) -> float:
    """Calcule le percentile par rang le plus proche (nearest-rank)."""
    if not values:
        raise ValueError("Impossible de calculer un percentile sur une liste vide.")
    if not (0 < percent <= 100):
        raise ValueError("percent doit etre dans ]0, 100].")
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(percent / 100.0 * len(ordered)) - 1))
    return ordered[index]


def summarize_durations(durations_ms: list[float]) -> dict[str, float | int]:
    """Calcule les statistiques descriptives d'une serie de durees en ms."""
    if not durations_ms:
        return {
            "mean_ms": 0.0,
            "median_ms": 0.0,
            "std_dev_ms": 0.0,
            "min_ms": 0.0,
            "max_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
        }
    return {
        "mean_ms": round(statistics.mean(durations_ms), 6),
        "median_ms": round(statistics.median(durations_ms), 6),
        "std_dev_ms": round(
            statistics.stdev(durations_ms) if len(durations_ms) > 1 else 0.0,
            6,
        ),
        "min_ms": round(min(durations_ms), 6),
        "max_ms": round(max(durations_ms), 6),
        "p95_ms": round(percentile(durations_ms, 95), 6),
        "p99_ms": round(percentile(durations_ms, 99), 6),
    }


def select_common_parameters_mysql(cursor) -> dict[str, Any]:
    """Selectionne les parametres deterministes communs Q1-Q10 depuis MySQL.

    Strategie 'deterministic_v2' :
    - id_client : client ayant le plus grand nombre de commandes (tie-break id_client ASC)
    - id_commande : plus petit id_commande ayant au moins une ligne de commande
    - id_produit : plus petit id_produit
    - date_debut / date_fin : fenetre de 8 jours [max_date - 7j, max_date + 1j)
    """
    cursor.execute("""
        SELECT id_client
        FROM commandes
        GROUP BY id_client
        ORDER BY COUNT(*) DESC, id_client ASC
        LIMIT 1
    """)
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Aucun client avec commandes trouve dans MySQL.")
    id_client = int(row[0] if not isinstance(row, dict) else row["id_client"])

    cursor.execute("""
        SELECT c.id_commande, c.statut
        FROM commandes c
        JOIN lignes_commande l ON c.id_commande = l.id_commande
        ORDER BY c.id_commande ASC
        LIMIT 1
    """)
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Aucune commande avec lignes trouvee dans MySQL.")
    id_commande = int(row[0] if not isinstance(row, dict) else row["id_commande"])
    ancien_statut = str(row[1] if not isinstance(row, dict) else row["statut"])

    cursor.execute("""
        SELECT id_produit, prix
        FROM produits
        ORDER BY id_produit ASC
        LIMIT 1
    """)
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Aucun produit trouve dans MySQL.")
    id_produit = int(row[0] if not isinstance(row, dict) else row["id_produit"])
    ancien_prix = Decimal(str(row[1] if not isinstance(row, dict) else row["prix"])).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    cursor.execute("SELECT MAX(date_commande) FROM commandes")
    row = cursor.fetchone()
    max_date = row[0] if not isinstance(row, dict) else list(row.values())[0]
    if max_date is None:
        raise RuntimeError("Aucune date de commande trouvee dans MySQL.")

    date_debut = max_date - timedelta(days=7)
    date_fin = max_date + timedelta(days=1)

    nouveau_statut = "ANNULEE" if ancien_statut != "ANNULEE" else "PAYEE"
    nouveau_prix = (
        ancien_prix + Decimal("0.01")
        if ancien_prix < Decimal("99999999.99")
        else ancien_prix - Decimal("0.01")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "strategy": "deterministic_v2",
        "id_client": id_client,
        "id_commande": id_commande,
        "id_produit": id_produit,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "ancien_statut": ancien_statut,
        "nouveau_statut": nouveau_statut,
        "ancien_prix": ancien_prix,
        "nouveau_prix": nouveau_prix,
    }


def select_common_parameters_mongo(db_ref) -> dict[str, Any]:
    """Meme strategie deterministe que select_common_parameters_mysql depuis MongoDB."""
    top_client = list(db_ref.commandes.aggregate([
        {"$group": {"_id": "$id_client", "n": {"$sum": 1}}},
        {"$sort": {"n": -1, "_id": 1}},
        {"$limit": 1},
    ]))
    if not top_client:
        raise RuntimeError("Aucun client avec commandes trouve dans MongoDB.")
    id_client = int(top_client[0]["_id"])

    first_line = db_ref.lignes_commande.find_one(sort=[("id_commande", 1)])
    if first_line is None:
        raise RuntimeError("Aucune ligne de commande trouvee dans MongoDB.")
    commande = db_ref.commandes.find_one({"_id": first_line["id_commande"]})
    if commande is None:
        raise RuntimeError("Commande de reference introuvable dans MongoDB.")

    produit = db_ref.produits.find_one(sort=[("_id", 1)])
    if produit is None:
        raise RuntimeError("Aucun produit trouve dans MongoDB.")

    max_order = db_ref.commandes.find_one(sort=[("date_commande", -1)])
    if max_order is None:
        raise RuntimeError("Aucune date de commande trouvee dans MongoDB.")

    max_date = max_order["date_commande"]
    ancien_statut = str(commande["statut"])
    raw_prix = produit["prix"]
    ancien_prix = (
        raw_prix.to_decimal() if hasattr(raw_prix, "to_decimal") else Decimal(str(raw_prix))
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    nouveau_statut = "ANNULEE" if ancien_statut != "ANNULEE" else "PAYEE"
    nouveau_prix = (
        ancien_prix + Decimal("0.01")
        if ancien_prix < Decimal("99999999.99")
        else ancien_prix - Decimal("0.01")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "strategy": "deterministic_v2",
        "id_client": id_client,
        "id_commande": int(commande["_id"]),
        "id_produit": int(produit["_id"]),
        "date_debut": max_date - timedelta(days=7),
        "date_fin": max_date + timedelta(days=1),
        "ancien_statut": ancien_statut,
        "nouveau_statut": nouveau_statut,
        "ancien_prix": ancien_prix,
        "nouveau_prix": nouveau_prix,
    }


def serialize_params(params: dict[str, Any]) -> str:
    """Serialise les parametres de requete en JSON lisible."""
    serializable = {}
    for key, value in params.items():
        if isinstance(value, datetime):
            serializable[key] = value.isoformat(sep=" ")
        elif isinstance(value, Decimal):
            serializable[key] = str(value)
        else:
            serializable[key] = value
    return json.dumps(serializable, ensure_ascii=False, sort_keys=True)


def volume_output_dir(order_count: int, subdir: str = "v2_harmonized") -> Path:
    """Retourne le dossier cible sans jamais ecraser les CSV historiques."""
    return RESULTS_ROOT / f"{order_count}_orders" / subdir


def ensure_safe_output_dir(output_dir: Path) -> Path:
    """Refuse d'ecrire directement a la racine ou dans les dossiers historiques v1."""
    resolved = output_dir.resolve()
    historical_dirs = {
        RESULTS_ROOT.resolve(),
        (RESULTS_ROOT / "10000_orders").resolve(),
        (RESULTS_ROOT / "1000000_orders").resolve(),
    }
    if resolved in historical_dirs:
        raise ValueError(
            f"Refus d'ecrire dans un dossier de resultats historiques : {resolved}. "
            "Utiliser un sous-dossier dedie (ex: v2_harmonized)."
        )
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Ecrit un fichier CSV UTF-8-SIG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Ecrit un fichier JSON UTF-8 indente."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def _default(obj: Any) -> Any:
        if isinstance(obj, (datetime,)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return str(obj)
        return str(obj)

    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=_default)
