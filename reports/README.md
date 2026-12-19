# Rapports, tableaux et figures

Éléments générés automatiquement par `benchmark/analyze_results.py` à partir des **mesures réelles uniquement**, en séparant strictement le protocole harmonisé **v2.0** et les données historiques **v1**.

## Tableaux (`tables/`)
- `v2_queries_summary_all_volumes.csv` : latences Q1–Q10 MySQL (protocole v2.0) à 10 000, 100 000 et 1 000 000 commandes.
- `v2_storage_summary_all_volumes.csv` : stockage InnoDB (données, index, total, octets/cmd) à 10k, 100k et 1M.
- `v2_ingestion_summary.csv` : temps séparés d'ingestion, d'indexation, d'`ANALYZE TABLE` et de validation à 10k et 100k.
- `v2_explain_summary_all_volumes.csv` : synthèse des plans `EXPLAIN` / `EXPLAIN ANALYZE` MySQL 26.10.0.
- `historical_v1_10k_three_models.csv` : comparaison historique **v1 (non harmonisée)** des 3 modèles à 10 000 commandes.

## Figures (`figures/`)
- `v2_mysql_query_latency_by_volume.png` : latences moyennes Q1–Q10 MySQL (échelle logarithmique, 10k / 100k / 1M, protocole v2.0).
- `v2_mysql_storage_by_volume.png` : évolution du stockage InnoDB non compressé et du coût par commande.
- `v2_mysql_ingestion_breakdown.png` : répartition des durées d'ingestion MySQL par étape (10k / 100k).
- `historical_v1_10k_three_models_comparison.png` : comparaison historique v1 des 3 modèles à 10 000 commandes (biais méthodologiques rappelés dans le titre).
- `historical_v1_1m_mysql_load_concurrency.png` : test de charge historique v1 MySQL à 1M commandes (1, 5 et 10 utilisateurs).

> **Limites à mentionner dans le rapport final :** MongoDB v2.0 (`references` et `embedded`) n'a pas pu être exécuté dans cet environnement faute de serveur MongoDB actif et de variables `MONGO_DB_REFERENCES`/`MONGO_DB_EMBEDDED` dans `.env`. Les résultats InnoDB (non compressés) et WiredTiger (compressés) ne doivent pas être comparés sans rappeler la différence de compression et la taille logique BSON.
