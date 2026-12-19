"""Configuration centralisee du backend FastAPI (lecture v2.0 + services live MySQL/MongoDB)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def resolve_repo_root() -> Path:
    """Detecte la racine du depot quel que soit le repertoire de travail."""
    env_root = os.getenv("REPO_ROOT")
    if env_root:
        candidate = Path(env_root).resolve()
        if (candidate / "benchmark" / "results").is_dir():
            return candidate
        raise RuntimeError(f"REPO_ROOT invalide : {candidate}")

    # web/backend/app/config.py -> remonte de 3 niveaux vers la racine du depot
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / "benchmark" / "results").is_dir():
        return candidate

    raise RuntimeError(
        "Impossible de localiser la racine du depot (benchmark/results introuvable)."
    )


def ensure_repo_on_sys_path(repo_root: Path | None = None) -> Path:
    """Ajoute la racine du depot a sys.path pour importer common.*, mongodb.*, migration.*."""
    root = repo_root or resolve_repo_root()
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    return root


def parse_cors_origins() -> list[str]:
    """Lit CORS_ORIGINS (separe par des virgules). Defaut local Vite."""
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5173"]


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    results_dir: Path
    reports_dir: Path
    protocol_doc_path: Path
    cors_origins: list[str]
    api_title: str = "SQL vs NoSQL Comparison API"
    api_version: str = "3.0.0"
    protocol_version: str = "2.0"


def get_settings() -> Settings:
    repo_root = ensure_repo_on_sys_path()
    return Settings(
        repo_root=repo_root,
        results_dir=repo_root / "benchmark" / "results",
        reports_dir=repo_root / "reports",
        protocol_doc_path=repo_root / "benchmark" / "PROTOCOL.md",
        cors_origins=parse_cors_origins(),
    )


# Whitelist stricte des rapports exposables via GET /api/reports
ALLOWED_REPORTS: dict[str, dict[str, str]] = {
    "bilan_v2": {
        "title": "Bilan expérimental complet v2.0",
        "relative_path": "reports/BILAN_EXPERIMENTAL_V2.md",
        "category": "experimental_report",
    },
    "protocol_v2": {
        "title": "Protocole expérimental harmonisé v2.0",
        "relative_path": "benchmark/PROTOCOL.md",
        "category": "methodology",
    },
    "results_readme": {
        "title": "Documentation des résultats (v1 & v2.0)",
        "relative_path": "benchmark/results/README.md",
        "category": "results_index",
    },
    "reports_readme": {
        "title": "Index des tableaux et figures",
        "relative_path": "reports/README.md",
        "category": "reports_index",
    },
}

SUPPORTED_VOLUMES: tuple[int, ...] = (10000, 100000, 1000000)
SUPPORTED_MODELS: tuple[str, ...] = ("mysql", "references", "embedded")
SUPPORTED_QUERIES: tuple[str, ...] = tuple(f"Q{i}" for i in range(1, 11))
SUPPORTED_METRICS: tuple[str, ...] = (
    "mean_ms",
    "median_ms",
    "std_dev_ms",
    "min_ms",
    "max_ms",
    "p95_ms",
    "p99_ms",
)

# Correspondance explicite des jeux de donnees reels disponibles localement
DATASET_MAP: dict[str, dict[str, object]] = {
    "10k": {
        "key": "10k",
        "label": "10 000 commandes",
        "volume_orders": 10000,
        "mysql_db": "ecommerce_10k",
        "references_db": "ecommerce_ref_10k",
        "embedded_db": "ecommerce_emb_10k",
    },
    "100k": {
        "key": "100k",
        "label": "100 000 commandes",
        "volume_orders": 100000,
        "mysql_db": "ecommerce_100k",
        "references_db": "ecommerce_ref_100k",
        "embedded_db": "ecommerce_emb_100k",
    },
    "1m": {
        "key": "1m",
        "label": "1 000 000 commandes",
        "volume_orders": 1000000,
        "mysql_db": "ecommerce",
        "references_db": "ecommerce_ref_1m",
        "embedded_db": "ecommerce_emb_1m",
    },
}

# Bases source MySQL autorisees pour la migration / validation (lecture seule sur la source)
PROTECTED_SOURCE_DBS: frozenset[str] = frozenset({
    "ecommerce",
    "ecommerce_10k",
    "ecommerce_100k",
    "ecommerce_ref_10k",
    "ecommerce_emb_10k",
    "ecommerce_ref_100k",
    "ecommerce_emb_100k",
    "ecommerce_ref_1m",
    "ecommerce_emb_1m",
    "ecommerce_references",
    "ecommerce_embedded",
})

QUERY_CATEGORIES: dict[str, str] = {
    "Q1": "read",
    "Q2": "read",
    "Q3": "read",
    "Q4": "aggregation",
    "Q5": "aggregation",
    "Q6": "aggregation",
    "Q7": "read",
    "Q8": "read",
    "Q9": "write",
    "Q10": "write_transaction",
}

QUERY_LABELS: dict[str, str] = {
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
