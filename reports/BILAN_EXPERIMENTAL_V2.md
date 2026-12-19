# Bilan expérimental complet — Protocole harmonisé v2.0 (SQL vs NoSQL)

Comparaison expérimentale reproductible entre **MySQL (InnoDB)**, **MongoDB `references` (WiredTiger)** et **MongoDB `embedded` (WiredTiger)** aux volumes **10 000**, **100 000** et **1 000 000 commandes**.

Toutes les mesures présentées ici proviennent exclusivement des campagnes réelles v2.0 (`benchmark/results/<volume>_orders/v2_harmonized/three_models/`) : **1 500 exécutions mesurées, 0 erreur**, équivalence fonctionnelle **Q1–Q8 validée à 8/8 sur les trois volumes**.

---

## 1. Environnement matériel, logiciel et protocole

| Paramètre | Valeur réelle mesurée |
|---|---|
| Système d'exploitation | `Windows-10-10.0.19045-SP0` |
| Processeur | Intel 2 cœurs physiques / 4 threads logiques (`Intel64 Family 6 Model 78 Stepping 3`) |
| Mémoire vive (RAM) | `7.88 GiB` au total (disponible pendant les runs : ~`0.5–1.3 GiB`) |
| Python | `3.11.9` (`.venv`), `pymongo 4.20.3`, `mysql-connector-python 26.10.0`, `pandas 3.1.2`, `matplotlib 3.11.2` |
| MySQL | `26.10.0` (`InnoDB`, `innodb_buffer_pool_size = 128 MiB`) |
| MongoDB | `7.0.14` (`wiredTiger`, `cacheSizeGB = 0.25` / `256 MiB`, compression snappy par défaut, **Replica Set `rs0`** primaire sur `127.0.0.1:27017`) |
| MongoDB Shell | `mongosh 2.3.3` |
| Commit Git de référence | `37efcca` (campagnes `three_models` exécutées sur ce commit) |

### Différences de protocole entre volumes (à signaler dans le rapport)

| Volume | Bases utilisées | Warm-ups / Rép. | Validation d'intégrité | `run_id` |
|---:|---|---:|---|---|
| **10 000** | `ecommerce_10k` / `ecommerce_ref_10k` / `ecommerce_emb_10k` (`seed=42`) | 3 / 20 (`600` exécutions) | Complète document par document (`validate_data.py`) | `d036f1e9eb35` |
| **100 000** | `ecommerce_100k` / `ecommerce_ref_100k` / `ecommerce_emb_100k` (`seed=42`) | 3 / 20 (`600` exécutions) | Complète document par document (`validate_data.py`) | `46402660aa4d` |
| **1 000 000** | `ecommerce` (existante) / `ecommerce_ref_1m` / `ecommerce_emb_1m` | 2 / 10 (`300` exécutions) | Comptages complets + 7 relations + 3 sommes financières exactes + échantillon stratifié de 1 000 commandes | `49e03cd3f081` |

> **Note statistique :** à 1M commandes (`n = 10` répétitions), le calcul *nearest-rank* fait coïncider `P95` et `P99` avec la valeur maximale observée.

---

## 2. Intégrité et validation des données

Sur les trois volumes, les **8 entités logiques** sont strictement alignées entre MySQL, MongoDB `references` et MongoDB `embedded` :
- **10k :** `1 000` clients, `20` catégories, `500` produits, `500` stocks, `10 000` commandes, `30 015` lignes, `10 000` paiements, `0` audit (`all_passed=True`, `0` erreur).
- **100k :** `1 000` clients, `20` catégories, `500` produits, `500` stocks, `100 000` commandes, `300 532` lignes, `100 000` paiements, `0` audit (`all_passed=True`, `0` erreur).
- **1M :** `1 000` clients, `20` catégories, `500` produits, `500` stocks, `1 000 000` commandes, `3 002 125` lignes, `1 000 000` paiements, `0` audit (`all_passed=True`, `0` référence orpheline, somme exacte sur les 3 modèles et les 3 agrégats = **`22 704 056 302,31`**, `0` erreur sur l'échantillon stratifié de 1 000 commandes).
- **Équivalence fonctionnelle Q1–Q8 (`--verify-equivalence`) :** **8/8 OK** à 10k, 100k et 1M.

---

## 3. Performances Q1–Q10 (temps moyens en millisecondes)

### 3.1. 10 000 commandes (`warm`, 3 warm-ups, 20 répétitions)

| Requête | MySQL (mean / med / P95) | MongoDB `references` (mean / med / P95) | MongoDB `embedded` (mean / med / P95) | Lignes |
|---|---:|---:|---:|---:|
| Q1 | **1.064** / 1.013 / 1.722 | 1.819 / 1.442 / 3.790 | 1.835 / 1.453 / 3.290 | 23 |
| Q2 | **1.090** / 0.987 / 1.400 | 3.496 / 2.685 / 6.217 | 1.906 / 1.375 / 3.815 | 3 |
| Q3 | **1.901** / 1.712 / 2.851 | 2.730 / 2.406 / 4.668 | 2.586 / 2.018 / 5.092 | 62 |
| Q4 | **15.122** / 14.029 / 22.418 | 60.198 / 57.161 / 84.094 | 80.128 / 78.206 / 97.948 | 49 |
| Q5 | **65.318** / 61.938 / 82.905 | 151.544 / 150.487 / 167.821 | 118.559 / 116.473 / 122.973 | 10 |
| Q6 | **22.414** / 21.280 / 25.615 | 38.637 / 37.717 / 44.430 | 42.346 / 41.837 / 46.652 | 10 |
| Q7 | **1.274** / 1.058 / 1.865 | 6.195 / 5.548 / 8.233 | 2.473 / 1.990 / 4.181 | 23 |
| Q8 | **1.556** / 0.910 / 3.420 | 10.565 / 11.384 / 12.496 | 7.703 / 7.367 / 10.174 | 22 |
| Q9 | **2.493** / 2.073 / 4.547 | 4.095 / 3.346 / 6.860 | 3.744 / 3.259 / 5.320 | 1 |
| Q10 | **7.719** / 7.351 / 12.074 | 10.519 / 10.075 / 16.263 | 7.992 / 7.612 / 11.054 | 1 |

### 3.2. 100 000 commandes (`warm`, 3 warm-ups, 20 répétitions)

| Requête | MySQL (mean / med / P95) | MongoDB `references` (mean / med / P95) | MongoDB `embedded` (mean / med / P95) | Lignes |
|---|---:|---:|---:|---:|
| Q1 | **2.949** / 2.307 / 5.877 | 4.997 / 5.103 / 7.299 | 4.116 / 3.240 / 6.855 | 135 |
| Q2 | **0.881** / 0.719 / 1.572 | 3.428 / 2.595 / 5.823 | 2.040 / 1.402 / 3.793 | 3 |
| Q3 | **6.291** / 5.035 / 9.993 | 9.802 / 10.183 / 12.004 | 9.889 / 10.631 / 11.820 | 502 |
| Q4 | **136.011** / 134.746 / 155.587 | 715.755 / 622.920 / 1 021.750 | 739.610 / 731.633 / 815.352 | 49 |
| Q5 | **692.018** / 626.899 / 897.470 | 828.532 / 768.343 / 1 031.421 | 1 132.505 / 1 118.377 / 1 274.068 | 10 |
| Q6 | **282.230** / 271.464 / 399.375 | 373.363 / 363.892 / 422.390 | 382.812 / 368.727 / 466.526 | 10 |
| Q7 | 6.211 / 6.315 / 7.436 | 28.152 / 27.720 / 31.880 | **6.085** / 6.415 / 9.496 | 135 |
| Q8 | **1.446** / 1.224 / 3.468 | 10.340 / 10.464 / 12.664 | 7.951 / 7.564 / 11.049 | 22 |
| Q9 | **1.776** / 1.529 / 2.970 | 4.775 / 4.359 / 6.797 | 4.867 / 4.810 / 6.550 | 1 |
| Q10 | **5.415** / 4.881 / 7.575 | 9.515 / 7.989 / 12.338 | 9.776 / 9.091 / 12.766 | 1 |

### 3.3. 1 000 000 commandes (`warm`, 2 warm-ups, 10 répétitions)

| Requête | MySQL (mean / med / P95) | MongoDB `references` (mean / med / P95) | MongoDB `embedded` (mean / med / P95) | Lignes |
|---|---:|---:|---:|---:|
| Q1 | 21.198 / 17.621 / 37.846 | **18.530** / 18.203 / 25.048 | 22.334 / 22.102 / 26.305 | 1 144 |
| Q2 | **1.219** / 0.965 / 2.919 | 3.325 / 2.638 / 5.238 | 1.845 / 1.458 / 4.230 | 2 |
| Q3 | **78.798** / 68.074 / 121.388 | 86.266 / 73.499 / 159.351 | 679.477 / 682.100 / 857.808 | 4 796 |
| Q4 | **2 383.825** / 2 386.971 / 2 674.867 | 6 457.354 / 6 288.214 / 7 937.605 | **207 985.949** / 139 323.938 / 476 706.021 | 49 |
| Q5 | **11 162.186** / 11 123.776 / 11 947.112 | 12 211.917 / 12 498.867 / 17 500.774 | 16 269.308 / 13 600.577 / 27 573.275 | 10 |
| Q6 | 4 607.802 / 4 301.168 / 6 753.184 | **3 809.133** / 3 751.945 / 4 169.460 | 6 360.304 / 5 832.629 / 8 462.311 | 10 |
| Q7 | **33.963** / 31.265 / 58.573 | 298.037 / 259.876 / 520.960 | 39.393 / 33.786 / 67.563 | 1 144 |
| Q8 | **1.012** / 0.868 / 2.342 | 11.303 / 12.112 / 13.816 | 10.241 / 10.861 / 14.912 | 22 |
| Q9 | **1.626** / 1.323 / 3.140 | 5.760 / 5.676 / 9.083 | 4.482 / 4.127 / 6.729 | 1 |
| Q10 | **8.867** / 6.848 / 21.161 | 14.238 / 12.798 / 34.019 | 10.885 / 10.981 / 13.713 | 1 |

---

## 4. Analyse scientifique des résultats et cas atypiques

1. **Pourquoi Q4 explose sur `embedded` à 1M (`208 s`, ×87 vs MySQL, ×32 vs `references`) :**
   - `explain("executionStats")` confirme que l'index non couvrant `idx_emb_paiement_statut_date` retourne **`849 426` clés (~85 % des commandes)** et déclenche `849 426` lectures aléatoires `FETCH`.
   - Or la taille logique BSON de `ecommerce_emb_1m.commandes` (`793.7 MiB`) dépasse **×3.1** la taille du cache WiredTiger configuré (`256 MiB`). Chaque `FETCH` provoque donc des évictions de pages et lectures disque massives (*cache thrashing*, écart-type `117.7 s`, P95 `476.7 s`).
   - À l'inverse, MySQL effectue un scan séquentiel de `paiements` (`2.38 s`) sans index secondaire peu sélectif, et MongoDB `references` lit une collection `paiements` beaucoup plus compacte (`6.46 s`).
2. **Pourquoi Q3 ralentit fortement sur `embedded` à 1M (`679.5 ms`, ratio `1M/100k = ×68.7`) :**
   - L'index `idx_emb_date` cible exactement `4 796` commandes, mais chaque `FETCH` charge le document complet (client + lignes + paiement), saturant plus vite le cache `256 MiB` que les documents normalisés de `references` (`86.3 ms`) ou les lignes InnoDB (`78.8 ms`).
3. **Où le modèle `embedded` excelle (Q2, Q7, Q10) :**
   - **Q7 (historique des paiements d'un client) :** `embedded` supprime totalement le `$lookup` sur `paiements`, ce qui le rend **×7.6 plus rapide** que `references` à 1M (`39.4 ms` vs `298.0 ms`) et très proche de MySQL (`34.0 ms`).
   - **Q2 (détails d'une commande) :** `IDHACK` + `$unwind` (`1.85 ms` à 1M) est **×1.8 plus rapide** que `references` (`3.33 ms`, 4 `$lookup`).
   - **Q10 (transaction ACID multi-documents) :** `embedded` (`10.89 ms` à 1M) est plus rapide et bien plus stable (`std = 2.04 ms`) que `references` (`14.24 ms`, `std = 7.53 ms`), et proche de MySQL (`8.87 ms`).
4. **Où `references` surpasse MySQL et `embedded` (Q1, Q6 à 1M) :**
   - Sur **Q6** (agrégation des 10 villes), `references` (`3 809 ms`) devance MySQL (`4 608 ms`) et `embedded` (`6 360 ms`).
   - Sur **Q1** (1 144 commandes d'un client), `references` (`18.53 ms`) est légèrement plus rapide que MySQL (`21.20 ms`) et `embedded` (`22.33 ms`) grâce à l'index couvrant partiel de tri `idx_commandes_client_date`.
5. **Q5 (Top 10 produits) :** MySQL reste en tête grâce à l'index couvrant `idx_lignes_produit_quantite_prix` (`11.16 s` à 1M), suivi de `references` (`12.21 s`, `COLLSCAN` de `3 002 125` lignes) et `embedded` (`16.27 s`, `COLLSCAN` de `1 000 000` commandes + `$unwind`).
6. **Requêtes à coût constant (Q2, Q8, Q9, Q10) :** les ratios `1M / 10k` restent proches de `1.0` (`0.65×` à `1.41×`) sur les trois modèles grâce aux accès par clé primaire / `_id`.

---

## 5. Stockage : InnoDB (non compressé) vs WiredTiger (compressé + BSON logique)

| Volume | Modèle | Logique BSON (MiB) | Données disque (MiB) | Index disque (MiB) | Total disque (MiB) | Part index | Octets / cmd |
|---:|---|---:|---:|---:|---:|---:|---:|
| **10k** | MySQL (InnoDB) | *(non exposé)* | 3.80 | 5.34 | **9.14** | 58.46 % | 958.46 |
| **10k** | MongoDB `references` (WT) | 5.30 | 1.87 | 2.47 | **4.34** | 56.89 % | 455.07 |
| **10k** | MongoDB `embedded` (WT) | **8.15** | 2.14 | 2.34 | **4.48** | 52.31 % | 469.81 |
| **100k** | MySQL (InnoDB) | *(non exposé)* | 26.80 | 34.19 | **60.98** | 56.06 % | 639.47 |
| **100k** | MongoDB `references` (WT) | 51.07 | 17.64 | 23.32 | **40.96** | 56.93 % | 429.55 |
| **100k** | MongoDB `embedded` (WT) | **79.60** | 23.57 | 26.08 | **49.66** | 52.53 % | 520.68 |
| **1M** | MySQL (InnoDB) | *(non exposé)* | 247.11 | 292.75 | **539.86** | 54.23 % | 566.08 |
| **1M** | MongoDB `references` (WT) | 508.48 | 177.05 | 248.75 | **425.80** | 58.42 % | 446.49 |
| **1M** | MongoDB `embedded` (WT) | **793.69** | 227.13 | 273.35 | **500.48** | 54.62 % | 524.79 |

> **Avertissement scientifique :** MongoDB WiredTiger applique la compression **Snappy** sur disque, ce qui explique pourquoi `embedded` occupe moins de place disque (`500.48 MiB`) que MySQL InnoDB non compressé (`539.86 MiB`). En **taille logique non compressée**, la dénormalisation de `embedded` (`793.69 MiB` BSON) coûte **+56.1 %** par rapport à `references` (`508.48 MiB` BSON). La part des index dépasse **52–58 %** du stockage total sur les trois modèles.

---

## 6. Ingestion et migration (étapes distinctes)

Ne jamais confondre `data_generation_and_load` MySQL (génération Python + `INSERT`) avec `migration_from_mysql` MongoDB (extraction MySQL + transformation BSON + `insert_many`).

| Volume | Étape | MySQL (s) | MongoDB `references` (s) | MongoDB `embedded` (s) |
|---:|---|---:|---:|---:|
| **10k** | Préparation schéma | 0.51 | 1.54 | 1.69 |
| **10k** | Génération+INSERT / Migration | 4.41 | 4.29 | 4.80 |
| **10k** | Indexation | 0.40 | 0.83 | 0.59 |
| **10k** | Validation intégrité | 0.13 | 10.89 (combinée) | 10.89 (combinée) |
| **100k** | Préparation schéma | 0.38 | 1.63 | 1.61 |
| **100k** | Génération+INSERT / Migration | 31.08 | 35.11 | 29.43 |
| **100k** | Indexation (+ `ANALYZE TABLE` MySQL) | 2.39 (+0.14) | 4.41 | 2.05 |
| **100k** | Validation intégrité | 1.31 | 86.28 (combinée) | 86.28 (combinée) |
| **1M** | Préparation schéma | *(base existante)* | 1.43 | 1.45 |
| **1M** | Migration depuis MySQL | *(base existante)* | 373.98 | 429.27 |
| **1M** | Indexation | *(base existante)* | 39.53 | 22.55 |
| **1M** | Validation (comptages+relations+montants+1000 éch.) | — | 66.64 (combinée) | 66.64 (combinée) |

*(La validation `embedded` est plus rapide à indexer à 1M — `22.55 s` vs `39.53 s` — car elle ne comporte pas d'index sur `lignes_commande` ni de collection `paiements` séparée.)*

---

## 7. Limites expérimentales restantes

1. **Mémoire contrainte :** la machine disposait de `7.88 GiB` de RAM totale (`~0.5–1.3 GiB` libres), imposant des caches réduits (`128 MiB` InnoDB, `256 MiB` WiredTiger). À 1M commandes, `embedded` dépasse largement ce cache, accentuant les pénalités disque sur Q3 et Q4.
2. **Index Q4 non couvrant MongoDB :** l'index `(statut, date_paiement)` / `(paiement.statut, paiement.date_paiement)` n'est pas sélectif (~85 % de paiements `ACCEPTE`) ; un benchmark « sans cet index » ou avec index couvrant (`montant`) permettrait d'isoler son impact exact à 1M.
3. **Validation 1M :** réalisée sur tous les comptages, toutes les relations, toutes les sommes financières et un échantillon stratifié de `1 000` commandes (et non sur les `5 004 145` documents individuellement, afin de préserver les délais d'exécution).
4. **Tests de charge concurrente MongoDB :** seul MySQL dispose à ce jour d'un test de charge multi-utilisateurs (historique v1 à 1M : 1, 5, 10 utilisateurs).
5. **Comparabilité `EXPLAIN` Q9/Q10 MySQL 26.x :** le parseur JSON extrait correctement Q1–Q8 (schéma JSON 2.1), mais les plans `UPDATE` de Q9/Q10 n'affichent pas le nom d'index dans les colonnes résumées (les plans JSON bruts sont toutefois archivés dans `explain_plans.json`).
6. **Génération vs insertion MySQL :** `mysql/generate_data.py` combine la génération aléatoire Python et les `INSERT` ; ces deux temps ne sont pas dissociés dans `ingestion_mysql.csv`.
