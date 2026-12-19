# Résultats des benchmarks — SQL vs NoSQL Comparison

## 1. Organisation des dossiers (séparation stricte des volumes)

Les résultats expérimentaux sont désormais strictement séparés par volume de commandes afin d’éviter tout mélange entre **10 000** et **1 000 000** commandes :

| Dossier | Volume | Contenu réel | Origine Git |
|---|---:|---|---|
| `1000000_orders/` | **1 000 000 commandes** | 6 CSV MySQL (requêtes avant/après index + charge 1/5/10 utilisateurs) | Commit `0d92d12` (restaurés à l’octet près) |
| `10000_orders/` | **10 000 commandes** | 6 CSV (MySQL après index, MongoDB `references` & `embedded`, comparaison d’index MongoDB, comparaison de stockage) | Commit `e53d6c3` |

> **Avertissement sur les fichiers à la racine de `benchmark/results/` :** les CSV présents directement à la racine (`benchmark/results/*.csv`) constituent un mélange hérité des deux campagnes (`benchmark_mysql.csv`, `benchmark_mysql_summary.csv`, `mongodb_*.csv` et `storage_comparison.csv` à **10 000 commandes** ; `benchmark_mysql_before_indexes*.csv` et `benchmark_load*.csv` à **1 000 000 commandes**). Ils sont conservés temporairement sans modification tant que les scripts de benchmark ne sont pas refactorés pour écrire directement dans `<volume>_orders/`. **Ne pas utiliser la racine pour une analyse comparative : toujours lire depuis `10000_orders/` ou `1000000_orders/`.**

---

## 2. Campagne à 1 000 000 commandes (`1000000_orders/`) — MySQL uniquement

Volume source : 1 000 000 commandes, 3 002 125 lignes de commande, 1 000 000 paiements, 1 000 clients, 500 produits, 20 catégories.

Les fichiers restaurés depuis `0d92d12` sont :
- `benchmark_mysql_before_indexes.csv` / `benchmark_mysql_summary_before_indexes.csv` (10 répétitions, Q1 = 1 144 lignes, Q3 = 4 796 lignes)
- `benchmark_mysql.csv` / `benchmark_mysql_summary.csv` (10 répétitions, après ajout des index retenus)
- `benchmark_load.csv` / `benchmark_load_summary.csv` (test de charge lecture Q1–Q8 à 1, 5 et 10 utilisateurs simultanés)

### Temps moyens MySQL (en secondes)

| Requête | Avant index (s) | Après index (s) | Répétitions |
|---|---:|---:|---:|
| Q1 | 0.017297 | 0.020164 | 10 |
| Q2 | 0.001545 | 0.001652 | 10 |
| Q3 | 0.746115 | 0.053288 | 10 |
| Q4 | 1.709602 | 1.462511 | 10 |
| Q5 | 12.687481 | 5.712519 | 10 |
| Q6 | 2.164670 | 2.320277 | 10 |
| Q7 | 0.068728 | 0.061540 | 10 |
| Q8 | 0.001534 | 0.002001 | 10 |
| Q9 | 0.001377 | 0.001463 | 10 |
| Q10 | 0.003219 | 0.002392 | 10 |

### Index MySQL étudiés (voir `mysql/indexes.sql`)

- **Conservés :**
  - `idx_commandes_date` sur `commandes(date_commande)` (améliore Q3).
  - `idx_lignes_produit_quantite_prix` sur `lignes_commande(id_produit, quantite, prix_unitaire)` (index couvrant pour Q5).
- **Testés puis abandonnés (commentés dans `mysql/indexes.sql`) :**
  - `idx_paiements_statut_date` sur `paiements(statut, date_paiement)` (faible sélectivité : ~85 % de paiements `'ACCEPTE'`).
  - `idx_commandes_ville` sur `commandes(ville_livraison)` (Q6 agrège l’ensemble des commandes sur 10 villes).

> **Remarque méthodologique :** les paramètres et nombres de lignes retournées n’étaient pas strictement contrôlés entre toutes les exécutions avant et après optimisation. Ces temps doivent donc être interprétés avec prudence.

### Stockage MySQL rapporté initialement à 1M commandes

Mesure initiale issue de `information_schema` (aucun CSV brut associé dans le dépôt) :
- Données : **247.11 MB**
- Index : **292.75 MB** (54.23 %)
- Total : **539.86 MB** (dont `lignes_commande` : ~344.59 MB)

### Test de charge MySQL à 1M commandes (`benchmark_load_summary.csv`)

128 requêtes de lecture (Q1–Q8) exécutées sans aucun échec (Q9 et Q10 exclues) :

| Utilisateurs simultanés | Requêtes réussies | Échecs | Temps total (s) | Débit (req/s) | Q5 moyen (s) |
|---:|---:|---:|---:|---:|---:|
| 1 | 8 | 0 | 11.789 | 0.679 | 6.633 |
| 5 | 40 | 0 | 34.425 | 1.162 | 22.212 |
| 10 | 80 | 0 | 77.973 | 1.026 | 55.020 |

Aucun test de charge équivalent n’a encore été réalisé pour MongoDB.

---

## 3. Campagne à 10 000 commandes (`10000_orders/`) — MySQL et MongoDB

Fichiers présents dans `10000_orders/` (tous confirmés à 10 000 commandes) :
- `benchmark_mysql.csv` / `benchmark_mysql_summary.csv` (20 répétitions, Q1/Q7 = 23 lignes, Q3 = 62 lignes, unité : **secondes**)
- `mongodb_raw_results.csv` / `mongodb_summary.csv` (3 warmups, 20 répétitions, Q1/Q7 = 15 lignes, Q3 = 197 lignes, unité : **millisecondes**)
- `mongodb_index_comparison.csv` (comparatif `sans_index` vs `avec_index` pour `references` et `embedded`)
- `storage_comparison.csv` (mesure du `2026-12-19T17:22:50Z` sur les 3 modèles)

### Temps moyens mesurés à 10 000 commandes (ramenés en millisecondes pour lecture)

| Requête | MySQL (ms, `avec index`*) | MongoDB `references` sans index (ms) | MongoDB `references` avec index (ms) | MongoDB `embedded` sans index (ms) | MongoDB `embedded` avec index (ms) |
|---|---:|---:|---:|---:|---:|
| Q1 | 1.645 | 6.237 | 1.945 | 11.322 | 2.270 |
| Q2 | 1.314 | 12.642 | 2.403 | 1.572 | 2.107 |
| Q3 | 6.045 | 12.191 | 4.948 | 10.835 | 5.657 |
| Q4 | 7.637 | 11.528 | **20.343** | 14.434 | **21.207** |
| Q5 | 69.118 | 42.595 | 51.442 | 55.241 | 66.017 |
| Q6 | 20.526 | 11.785 | 11.612 | 12.389 | 12.723 |
| Q7 | 1.912 | 6.764 | 3.003 | 7.796 | 2.256 |
| Q8 | 1.729 | 4.526 | 3.917 | 6.524 | 3.675 |
| Q9 | 1.402 | 4.822 | 3.751 | 3.808 | 4.569 |
| Q10 | 2.802 | 10.744 | 11.429 | 10.842 | 12.044 |

*\* Les valeurs MySQL de cette table sont converties depuis `benchmark_mysql_summary.csv` (`mean_seconds * 1000`).*

> **Observation clé sur l’indexation MongoDB :** l’index sur `statut`/`date_paiement` dégrade fortement **Q4** (`-76.47 %` en `references` et `-46.92 %` en `embedded`) car ~85 % des paiements ont le statut `'ACCEPTE'` et l’index ne couvre pas le champ `montant`.

### Comparaison du stockage à 10 000 commandes (`storage_comparison.csv`)

| Modèle | Moteur | Logique BSON (MiB) | Données disque (MiB) | Index disque (MiB) | Total disque (MiB) | Octets/cmd | Écart vs MySQL |
|---|---|---:|---:|---:|---:|---:|---:|
| `mysql` | InnoDB | *(non mesuré)* | 3.7969 | 3.6250 | **7.4219** | 778.24 | 0.00 % |
| `mongodb_references` | wiredTiger | 5.2974 | 1.7422 | 1.5469 | **3.2891** | 344.88 | -55.68 % |
| `mongodb_embedded` | wiredTiger | 8.1477 | 2.4805 | 1.1602 | **3.6406** | 381.75 | -50.95 % |

> **Biais méthodologique à prendre en compte :** MySQL InnoDB rapporte l’espace alloué **non compressé** (pages 16 KiB), alors que MongoDB WiredTiger rapporte un stockage disque **compressé**. La taille logique BSON non compressée du modèle `embedded` (8.15 MiB) est en réalité **supérieure** à celle du modèle `references` (5.30 MiB) et aux données InnoDB brutes (3.80 MiB).

---

## 4. Limites méthodologiques connues (à corriger avant comparaison finale)

1. **Paramètres de requête divergents même à 10k commandes :**
   - `benchmark_mysql.py` sélectionne le client le plus actif (Q1/Q7 = 23 lignes) et une fenêtre de 8 jours (Q3 = 62 lignes).
   - `benchmark_mongodb.py` sélectionne le client de la commande `#1` (Q1/Q7 = 15 lignes) et une fenêtre de 30 jours (Q3 = 197 lignes).
2. **Périmètre de chronométrage différent sur Q9/Q10 :**
   - `benchmark_mysql.py` mesure uniquement `UPDATE` (Q9) ou `UPDATE + INSERT` (Q10), sans `SELECT FOR UPDATE` ni `COMMIT/ROLLBACK`.
   - `benchmark_mongodb.py` mesure l’intégralité de `session.with_transaction(...)` sur Q10.
3. **Unités et répétitions hétérogènes :** secondes / 1 warmup / 10 rép. par défaut côté MySQL vs millisecondes / 3 warmups / 20 rép. côté MongoDB.
4. **Absence de résultats MongoDB à 1M commandes** et de test de charge concurrente MongoDB.
5. **Métadonnées matérielles et plans `EXPLAIN` non archivés** dans les CSV.

## 5. Campagne harmonisée v2.0 (Phase 4 — `<volume>_orders/v2_harmonized/`)

Exécutée le `2026-12-19` sous **Windows 10 (2 cœurs physiques / 4 logiques, 7.88 GiB RAM, `innodb_buffer_pool_size = 128 MiB`)**, **MySQL 26.10.0 (InnoDB)**, protocole `2.0` (`benchmark/PROTOCOL.md`).

> **Statut MongoDB :** aucun serveur MongoDB local n’était actif dans cet environnement et les variables `MONGO_DB_REFERENCES` / `MONGO_DB_EMBEDDED` n’étaient pas définies dans `.env`. Aucun résultat MongoDB v2.0 n’a donc été généré ni estimé.

### Volumes réellement mesurés (MySQL v2.0)

| Dossier | Base MySQL | Commandes | Lignes cmd | Paiements | Clients | Produits | Warm-ups / Rép. |
|---|---|---:|---:|---:|---:|---:|---:|
| `10000_orders/v2_harmonized/` | `ecommerce_10k` (isolée, `seed=42`) | 10 000 | 30 015 | 10 000 | 1 000 | 500 | 3 / 20 |
| `100000_orders/v2_harmonized/` | `ecommerce_100k` (isolée, `seed=42`) | 100 000 | 300 532 | 100 000 | 1 000 | 500 | 3 / 20 |
| `1000000_orders/v2_harmonized/` | `ecommerce` (existante, lecture + rollback) | 1 000 000 | 3 002 125 | 1 000 000 | 1 000 | 500 | 2 / 10 |

### Temps moyens MySQL harmonisés v2.0 (millisecondes)

| Requête | 10 000 cmd (ms) | 100 000 cmd (ms) | 1 000 000 cmd (ms) | Index utilisé (`EXPLAIN` JSON 2.1) |
|---|---:|---:|---:|---|
| Q1 | 1.621 | 2.244 | 14.997 | `commandes.idx_commandes_client` |
| Q2 | 1.409 | 0.740 | 1.096 | `lignes_commande.fk_ligne_commande`, `produits.PRIMARY` |
| Q3 | 1.631 | 7.523 | 44.586 | `commandes.idx_commandes_date` |
| Q4 | 14.611 | 141.879 | 1 830.174 | Full scan (`~85 %` `ACCEPTE`) |
| Q5 | 65.571 | 675.926 | 6 077.192 | Couvrant `idx_lignes_produit_quantite_prix` |
| Q6 | 27.377 | 230.767 | 2 436.533 | Full scan (10 villes) |
| Q7 | 1.810 | 3.680 | 24.352 | `idx_commandes_client` + `uq_paiement_commande` |
| Q8 | 1.305 | 1.007 | 0.865 | Full scan `stocks` (500 lignes) + PK |
| Q9 | 1.326 | 0.664 | 1.093 | PK `commandes` (`UPDATE` + rollback) |
| Q10 | 5.195 | 4.810 | 4.683 | Transaction complète (`SELECT FOR UPDATE` + `UPDATE` + `INSERT` + rollback) |

> **Constat d’optimisation réel (10k) :** avant `ANALYZE TABLE`, MySQL 26.10.0 estimait `paiements` à `1` ligne dans `ecommerce_10k` et exécutait un scan complet sur Q7 (**52.024 ms**). Après `ANALYZE TABLE`, Q7 est passée à **1.810 ms** (×28.7).

### Stockage MySQL InnoDB (non compressé, v2.0)

| Volume | Données (MiB) | Index (MiB) | Total (MiB) | Part index (%) | Octets / cmd |
|---|---:|---:|---:|---:|---:|
| 10 000 | 3.2969 | 5.1250 | 8.4219 | 60.85 % | 883.10 |
| 100 000 | 26.7969 | 34.1875 | 60.9844 | 56.06 % | 639.47 |
| 1 000 000 | 247.1094 | 292.7500 | 539.8594 | 54.23 % | 566.08 |

### Ingestion MySQL mesurée par étape (v2.0, `seed=42`)

| Étape | 10 000 cmd (s) | 100 000 cmd (s) |
|---|---:|---:|
| `schema_preparation` | 0.513 | 0.385 |
| `data_generation_and_load` | 4.412 | 31.075 |
| `index_creation` | 0.402 | 2.389 |
| `analyze_tables` | *(exécuté ensuite)* | 0.144 |
| `validation_integrity` | 0.125 | 1.308 |

## 6. Campagne harmonisée v2.0 complète — 3 modèles (10k, 100k, 1M)

Les résultats complets des trois modèles (**MySQL 26.10.0 InnoDB** + **MongoDB 7.0.14 `references` WiredTiger** + **MongoDB 7.0.14 `embedded` WiredTiger**, Replica Set `rs0`) sont stockés dans des sous-dossiers dédiés sans toucher aux CSV historiques v1 ni aux runs MySQL-only :

| Dossier | Volume | Exécutions (`queries_raw.csv`) | Erreurs | Équivalence Q1–Q8 | Validation |
|---|---:|---:|---:|---|---|
| `10000_orders/v2_harmonized/three_models/` | 10 000 | 600 (3w / 20r) | 0 | 8/8 OK | Intégrale doc-par-doc (`all_passed=True`) |
| `100000_orders/v2_harmonized/three_models/` | 100 000 | 600 (3w / 20r) | 0 | 8/8 OK | Intégrale doc-par-doc (`all_passed=True`) |
| `1000000_orders/v2_harmonized/three_models/` | 1 000 000 | 300 (2w / 10r) | 0 | 8/8 OK | Comptages + relations + montants exacts (`22 704 056 302,31`) + 1 000 échantillons stratifiés (`all_passed=True`) |

Chaque dossier `three_models/` contient : `queries_raw.csv`, `queries_summary.csv`, `run_metadata.json`, `storage_details.csv`, `storage_summary.csv`, `storage_metadata.json`, `explain_summary.csv`, `explain_plans.json`, `ingestion_mongodb.csv`, `ingestion_mongodb_metadata.json`, `mongodb_migration_metrics.json` et `mongodb_validation_report.json`.

Pour l'analyse complète, les tableaux consolidés et les graphiques comparatifs, consulter :
- [reports/BILAN_EXPERIMENTAL_V2.md](../../reports/BILAN_EXPERIMENTAL_V2.md)
- [reports/tables/](../../reports/tables/)
- [reports/figures/](../../reports/figures/)