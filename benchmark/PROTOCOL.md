# Protocole expérimental harmonisé (v2.0) — SQL vs NoSQL

Ce document définit le protocole expérimental commun utilisé pour comparer **MySQL (InnoDB)**, **MongoDB `references` (WiredTiger)** et **MongoDB `embedded` (WiredTiger)** sans biais de paramétrage ni mélange avec les mesures historiques v1.

---

## 1. Préservation des résultats historiques

Les CSV historiques produits avant la Phase 3 sont conservés **intacts** et ne sont jamais écrasés par les nouveaux scripts (`ensure_safe_output_dir()` bloque explicitement toute écriture directe dans `benchmark/results/`, `10000_orders/` ou `1000000_orders/`).

| Emplacement | Protocole | Contenu |
|---|---|---|
| `benchmark/results/10000_orders/*.csv` | v1 (historique) | Mesures antérieures non harmonisées à 10 000 cmd (MySQL + MongoDB `references` & `embedded` + stockage) |
| `benchmark/results/1000000_orders/*.csv` | v1 (historique) | Mesures MySQL antérieures à 1 000 000 cmd (avant/après index + charge 1/5/10 utilisateurs) |
| `benchmark/results/<volume>_orders/v2_harmonized/` | **v2.0 (MySQL seul)** | Premières campagnes harmonisées MySQL (10k, 100k, 1M) |
| `benchmark/results/<volume>_orders/v2_harmonized/three_models/` | **v2.0 (3 modèles)** | Campagnes harmonisées simultanées MySQL + MongoDB `references` + MongoDB `embedded` (10k, 100k, 1M) |

---

## 2. Stratégie de paramètres communs (`deterministic_v2`)

Tous les modèles reçoivent exactement les mêmes paramètres, sélectionnés de manière déterministe :

| Paramètre | Règle de sélection | Requêtes concernées |
|---|---|---|
| `id_client` | Client ayant le plus grand nombre de commandes (tie-break : `id_client ASC`) | Q1, Q7 |
| `id_commande` | Plus petit `id_commande` ayant au moins une ligne de commande | Q2, Q9 |
| `id_produit` | Plus petit `id_produit` | Q10 |
| `date_debut` / `date_fin` | Fenêtre semi-ouverte `[max_date - 7 jours, max_date + 1 jour)` | Q3 |

Les paramètres exacts utilisés lors de chaque campagne sont enregistrés dans `params_json` (CSV) et dans `run_metadata.json`.

---

## 3. Méthode de chronométrage et périmètre des requêtes

- **Horloge :** `time.perf_counter_ns()` converti en **millisecondes** (`duration_ms`).
- **Warm-ups :** `3` par défaut (exécutés mais exclus des statistiques).
- **Répétitions :** `20` par défaut.
- **Cache :** déclaré explicitement dans `cache_state` (`warm`, `cold`, `unspecified`). Une mesure à froid n'est jamais mélangée avec une mesure à chaud.
- **Q1 à Q8 (lecture) :** le chronomètre inclut l'exécution serveur **et** la matérialisation complète du jeu de résultats (`fetchall()` / `list()`).
- **Q9 (mise à jour simple) :** mesure l'opération `UPDATE` atomique ; restauration de l'état initial hors chronomètre (MySQL `ROLLBACK` / MongoDB `update_one`).
- **Q10 (transaction + audit) :**
  - MySQL : transaction complète (`BEGIN` + `SELECT ... FOR UPDATE` + `UPDATE produits` + `INSERT INTO audit_prix` + `ROLLBACK`).
  - MongoDB : transaction complète (`session.with_transaction(...)` : lecture produit + mise à jour prix + recherche dernier `id_audit` + insertion `audit_prix`) ; restauration transactionnelle hors chronomètre.
  - **Prérequis MongoDB Q10 :** Replica Set actif (une instance standalone échoue explicitement et l'erreur est enregistrée sans valeur artificielle).
- **Gestion des échecs :** aucune erreur n'est masquée ni remplacée par `0`. Une ligne en échec porte `status="ERROR"`, `duration_ms=""` et le message d'erreur assaini (toute URI MongoDB est masquée).

---

## 4. Statistiques calculées

Pour chaque couple `(modèle, requête)`, `queries_summary.csv` calcule uniquement sur les exécutions `SUCCESS` :
- `mean_ms`, `median_ms`, `std_dev_ms`, `min_ms`, `max_ms`
- `p95_ms`, `p99_ms` (méthode *nearest-rank*)
- `success_count`, `error_count`

---

## 5. Ingestion et séparation des étapes

### MySQL (`benchmark_ingestion.py`)

Les phases suivantes sont chronométrées séparément dans `ingestion_mysql.csv` :
1. `schema_preparation` : exécution de `mysql/schema.sql`.
2. `data_generation_and_load` : génération Python (`seed=42`) et insertion par lots dans MySQL (note explicite : combinées dans `mysql/generate_data.py`).
3. `index_creation` : création des index retenus via `mysql/indexes.sql`.
4. `analyze_tables` : actualisation des statistiques optimiseur (`ANALYZE TABLE`).
5. `validation_integrity` : vérification des comptages, clés étrangères orphelines et égalité des sommes financières (`commandes.montant_total`, `paiements.montant`, `lignes_commande.quantite * prix_unitaire`).

Par sécurité, `benchmark_ingestion.py` refuse de cibler `ecommerce`, `ecommerce_lab`, les bases système ou toute base non vide.

### MongoDB (`benchmark_mongo_ingestion.py`)

Les phases suivantes sont chronométrées séparément dans `ingestion_mongodb.csv` (ne jamais mélanger le temps de migration Python avec le temps d'insertion brute MySQL) :
1. `schema_preparation` : `mongodb/schema_references.py` et `mongodb/schema_embedded.py` (collections + validateurs `$jsonSchema` + contraintes d'unicité).
2. `migration_from_mysql` : `migration/mysql_to_mongodb.py` (extraction MySQL + transformation/jointures Python pour `embedded` + `insert_many` par lots).
3. `preliminary_count_verification` : vérification des comptages après migration.
4. `index_creation` : création séparée des index de performance (`INDEXES_REFERENCES` et `INDEXES_EMBEDDED`).
5. `validation_integrity` : `migration/validate_data.py` (validation complète document par document à 10k et 100k ; comptages complets + relations + sommes financières + échantillon stratifié de 1 000 commandes à 1M).

Par sécurité, `benchmark_mongo_ingestion.py` refuse de cibler une base MongoDB contenant déjà des documents.

---

## 6. Stockage (`benchmark_storage_v2.py`) et limites de comparaison

- **MySQL / InnoDB :** `information_schema.TABLES` (`DATA_LENGTH`, `INDEX_LENGTH`) avec `information_schema_stats_expiry = 0`. Rapporte l'espace **alloué non compressé** (pages 16 KiB).
- **MongoDB / WiredTiger :** `collStats` (`size`, `storageSize`, `totalIndexSize`). `storageSize` est **compressé** sur disque (Snappy par défaut), tandis que `size` correspond à la taille **logique BSON non compressée**.

> **Avertissement scientifique :** ne jamais présenter `total_bytes` InnoDB et `total_bytes` WiredTiger comme directement équivalents sans mentionner explicitement la compression WiredTiger, la taille logique BSON et la granularité d'allocation InnoDB.

---

## 7. Plans d'exécution (`benchmark_explain.py`)

- MySQL : `EXPLAIN FORMAT=JSON` (Q1–Q10, compatible MySQL 8.0 et schéma JSON `2.1` de MySQL 26.x) et `EXPLAIN ANALYZE` (Q1–Q8, lecture seule).
- MongoDB : `explain("executionStats")` (Q1–Q8, modèles `references` et `embedded`), incluant `stages`, `indexName`, `totalKeysExamined`, `totalDocsExamined`, `nReturned` et `executionTimeMillis`.

---

## 8. Dictionnaire des fichiers produits (`v2_harmonized/` et `three_models/`)

| Fichier | Colonnes principales |
|---|---|
| `queries_raw.csv` | `run_id, protocol_version, sgbd, model, volume_orders, cache_state, index_scenario, query_id, query_description, repetition, duration_ms, status, row_count, error, params_json` |
| `queries_summary.csv` | `run_id, protocol_version, sgbd, model, volume_orders, cache_state, index_scenario, query_id, query_description, warmups, repetitions_requested, success_count, error_count, mean_ms, median_ms, std_dev_ms, min_ms, max_ms, p95_ms, p99_ms, row_count, params_json` |
| `run_metadata.json` | Environnement matériel/logiciel, commit Git, versions SGBD, `innodb_buffer_pool_size`, état Replica Set MongoDB, comptages réels par table/collection, index présents, vérifications d'équivalence Q1–Q8 |
| `storage_details.csv` | `protocol_version, sgbd, model, database, object_name, engine, row_count, logical_bytes, data_bytes, index_bytes, total_bytes, total_mib, compression_note` |
| `storage_summary.csv` | `protocol_version, sgbd, model, database, engine, volume_orders, object_count, total_records, logical_bytes, data_bytes, index_bytes, total_bytes, logical_mib, data_mib, index_mib, total_mib, index_share_percent, bytes_per_order, compression_note` |
| `ingestion_mysql.csv` | `protocol_version, volume_orders, seed, batch_size, sgbd, model, database, stage, duration_seconds, duration_ms, status, rows_processed, notes` |
| `ingestion_mongodb.csv` | `protocol_version, volume_orders, mysql_database, sgbd, model, database, stage, duration_seconds, duration_ms, status, rows_processed, notes` |
| `mongodb_migration_metrics.json` | Durées détaillées `references_migration`, `embedded_migration`, `preliminary_count_verification` et comptages source |
| `mongodb_validation_report.json` | Résultats des contrôles d'intégrité (comptages, contenu, relations orphelines, sommes financières) et durées |
| `explain_summary.csv` | `protocol_version, sgbd, model, database, volume_orders, query_id, access_types, indexes_used, has_full_scan, estimated_rows_product, keys_examined, docs_or_rows_examined, actual_exec_time_ms, actual_rows_returned, notes` |
| `explain_plans.json` | Plans bruts complets MySQL (`explain_json`, `explain_analyze`) et MongoDB (`executionStats`) |

---

## 9. Commandes reproductibles

```powershell
# 1. Ingestion MySQL isolee (10 000 puis 100 000 commandes)
.\.venv\Scripts\python.exe benchmark/benchmark_ingestion.py --orders 10000 --mysql-database ecommerce_10k --seed 42
.\.venv\Scripts\python.exe benchmark/benchmark_ingestion.py --orders 100000 --mysql-database ecommerce_100k --seed 42

# 2. Migration + validation + indexation MongoDB (Replica Set rs0 actif)
.\.venv\Scripts\python.exe benchmark/benchmark_mongo_ingestion.py --orders 10000 --mysql-database ecommerce_10k --db-references ecommerce_ref_10k --db-embedded ecommerce_emb_10k --batch-size 1000 --output-dir benchmark/results/10000_orders/v2_harmonized/three_models
.\.venv\Scripts\python.exe benchmark/benchmark_mongo_ingestion.py --orders 100000 --mysql-database ecommerce_100k --db-references ecommerce_ref_100k --db-embedded ecommerce_emb_100k --batch-size 2000 --output-dir benchmark/results/100000_orders/v2_harmonized/three_models

# 3. Benchmark harmonise Q1-Q10 sur les 3 modeles + equivalence Q1-Q8
.\.venv\Scripts\python.exe benchmark/run_protocol.py --models mysql,references,embedded --database ecommerce_10k --db-references ecommerce_ref_10k --db-embedded ecommerce_emb_10k --warmups 3 --repetitions 20 --cache-state warm --index-scenario with_indexes --verify-equivalence --output-dir benchmark/results/10000_orders/v2_harmonized/three_models

# 4. Stockage et plans d'execution
.\.venv\Scripts\python.exe benchmark/benchmark_storage_v2.py --models mysql,references,embedded --database ecommerce_10k --db-references ecommerce_ref_10k --db-embedded ecommerce_emb_10k --output-dir benchmark/results/10000_orders/v2_harmonized/three_models
.\.venv\Scripts\python.exe benchmark/benchmark_explain.py --models mysql,references,embedded --database ecommerce_10k --db-references ecommerce_ref_10k --db-embedded ecommerce_emb_10k --output-dir benchmark/results/10000_orders/v2_harmonized/three_models

# 5. Tableaux et graphiques comparatifs
.\.venv\Scripts\python.exe benchmark/analyze_results.py
```
