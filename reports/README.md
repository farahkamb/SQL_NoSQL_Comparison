# Rapports, tableaux et figures

Éléments générés automatiquement par `benchmark/analyze_results.py` à partir des **mesures réelles uniquement**, en séparant strictement :
- le protocole harmonisé **v2.0 (3 modèles)** (`benchmark/results/<volume>_orders/v2_harmonized/three_models/`),
- le protocole harmonisé **v2.0 (MySQL seul)** (`benchmark/results/<volume>_orders/v2_harmonized/`),
- les données historiques **v1** (`benchmark/results/10000_orders/` et `1000000_orders/`).

## Synthèse académique
- [BILAN_EXPERIMENTAL_V2.md](BILAN_EXPERIMENTAL_V2.md) : compte rendu scientifique complet (environnement, protocole, intégrité, tableaux Q1–Q10, stockage InnoDB/WiredTiger, ingestion vs migration, analyse des cas atypiques et limites).

## Tableaux (`tables/`)
### Campagne v2.0 — 3 modèles (MySQL / MongoDB `references` / MongoDB `embedded`)
- `v2_three_models_queries_all_volumes.csv` : latences Q1–Q10 (moyenne, médiane, écart-type, min, max, P95, P99) aux volumes 10k, 100k et 1M (90 lignes).
- `v2_three_models_scaling_ratios.csv` : ratios d'évolution `100k/10k`, `1M/100k` et `1M/10k` par requête et modèle (30 lignes).
- `v2_three_models_storage_all_volumes.csv` : stockage logique BSON, données disque, index disque, total et octets/commande (9 lignes).
- `v2_three_models_ingestion_all_volumes.csv` : temps séparés schéma, chargement/migration, indexation et validation (32 lignes).
- `v2_three_models_explain_all_volumes.csv` : plans d'exécution MySQL (`EXPLAIN` JSON 2.1 / `EXPLAIN ANALYZE`) et MongoDB (`executionStats`) (78 lignes).

### Campagne v2.0 — MySQL seul & Historique v1
- `v2_queries_summary_all_volumes.csv`, `v2_storage_summary_all_volumes.csv`, `v2_ingestion_summary.csv`, `v2_explain_summary_all_volumes.csv`.
- `historical_v1_10k_three_models.csv` : comparaison historique **v1 (non harmonisée)** à 10 000 commandes.

## Figures (`figures/`)
### Campagne v2.0 — 3 modèles
- `v2_three_models_10k_queries.png` : latences moyennes Q1–Q10 à 10 000 commandes (échelle log).
- `v2_three_models_100k_queries.png` : latences moyennes Q1–Q10 à 100 000 commandes (échelle log).
- `v2_three_models_1M_queries.png` : latences moyennes Q1–Q10 à 1 000 000 commandes (échelle log).
- `v2_three_models_scaling.png` : courbes de montée en charge 10k → 100k → 1M (Q1–Q7, Q10).
- `v2_three_models_storage.png` : stockage disque InnoDB (non compressé) vs WiredTiger (compressé + BSON logique annoté).
- `v2_three_models_ingestion.png` : chargement MySQL (génération + INSERT) vs migration MongoDB (extraction + transformation + insertion).

### Campagne v2.0 — MySQL seul & Historique v1
- `v2_mysql_query_latency_by_volume.png`, `v2_mysql_storage_by_volume.png`, `v2_mysql_ingestion_breakdown.png`.
- `historical_v1_10k_three_models_comparison.png`, `historical_v1_1m_mysql_load_concurrency.png`.
