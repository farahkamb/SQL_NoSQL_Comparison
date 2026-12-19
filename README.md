# SQL vs NoSQL – E-commerce Migration

Projet universitaire : comparaison de MySQL (SQL) et MongoDB (NoSQL document).

## Binôme
- Kamboua Farah
- Ibtissam Lakouairi

## Objectifs
1. Étendre une base e-commerce MySQL à plusieurs volumes de commandes.
2. Concevoir deux modèles MongoDB : références et documents imbriqués.
3. Migrer les données et vérifier leur intégrité.
4. Comparer 10 opérations représentatives.
5. Mesurer les temps de réponse, le stockage, l'effet des index et la montée en charge.
6. Formuler des recommandations basées sur les mesures.

## Structure
- `common/` : configuration MySQL centralisée (`mysql_config.py`), évitant toute collision avec le package `mysql-connector-python`.
- `mysql/` : schéma, génération des données (`--database` optionnel), requêtes Q1–Q10 et index SQL (`indexes.sql`).
- `mongodb/` : configuration centralisée (`config.py`), deux modèles MongoDB (`references` et `embedded`), requêtes Q1–Q10 et index.
- `migration/` : extraction, transformation, chargement (`mysql_to_mongodb.py`) et validation (`validate_data.py`).
- `benchmark/` :
  - `PROTOCOL.md` : spécification complète du protocole harmonisé v2.0 et dictionnaire des colonnes CSV.
  - `protocol.py`, `run_protocol.py`, `benchmark_ingestion.py`, `benchmark_storage_v2.py`, `benchmark_explain.py`, `analyze_results.py` : suite harmonisée v2.0.
  - `benchmark_mysql.py`, `benchmark_load.py`, `benchmark_mongodb.py`, `benchmark_storage.py`, `test_equivalence.py`, `test_updates.py` : scripts historiques conservés et maintenus.
  - `results/10000_orders/`, `results/100000_orders/`, `results/1000000_orders/` : résultats strictement séparés par volume (`v2_harmonized/` pour les nouvelles mesures, racine de volume intacte pour l'historique v1).
- `tests/` : tests unitaires de validation technique (`test_phase2_validation.py`, `test_phase3_protocol.py`, `test_mongodb_v2.py`).
- `web/` : plateforme interactive FastAPI + React/Vite (voir [web/README.md](web/README.md)).
- `reports/` : tableaux (`tables/`) et figures (`figures/`) générés à partir des mesures réelles.

## Prérequis
- Python 3.10+
- MySQL 8+
- MongoDB 7+ (local ou Atlas ; **Replica Set requis** pour les transactions Q10)
- Git

## Installation Python
```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# Git Bash
source .venv/Scripts/activate
pip install -r requirements.txt
```

Copier `.env.example` vers `.env` et renseigner les paramètres de connexion. Ne jamais pousser `.env` sur Git.

Variables attendues dans `.env` :
- MySQL : `MYSQL_HOST`, `MYSQL_PORT` (3306 par défaut si absent/vide), `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` (lus via `common/mysql_config.py`).
- MongoDB : `MONGO_URI` (prioritaire ; `MONGODB_URI` accepté pour compatibilité, doivent être identiques si les deux sont définies), `MONGO_DB_REFERENCES`, `MONGO_DB_EMBEDDED` (distinctes, validées via `mongodb/config.py`).

## Lancer les tests et benchmarks harmonisés (v2.0)
```powershell
# Validation technique (compilation + tests unitaires sans modification des bases)
python -m compileall -q common mysql mongodb migration benchmark tests
python -m unittest discover -s tests -v

# Campagne v2.0 (voir benchmark/PROTOCOL.md pour tous les détails)
python benchmark/benchmark_ingestion.py --orders 10000 --mysql-database ecommerce_10k --seed 42
python benchmark/run_protocol.py --models mysql,references,embedded --database ecommerce_10k --warmups 3 --repetitions 20 --cache-state warm
python benchmark/benchmark_storage_v2.py --models mysql,references,embedded --database ecommerce_10k
python benchmark/benchmark_explain.py --database ecommerce_10k
python benchmark/analyze_results.py
```

> **Statut expérimental v2.0 (complet sur les 3 modèles et les 3 volumes) :** les campagnes harmonisées **MySQL (`26.10.0`) + MongoDB `references` (`7.0.14`, Replica Set `rs0`) + MongoDB `embedded` (`7.0.14`, Replica Set `rs0`)** ont toutes été exécutées réellement à **10 000**, **100 000** et **1 000 000 commandes** (`1 500` exécutions, `0` erreur, équivalence Q1–Q8 `8/8` sur chaque volume). Voir [reports/BILAN_EXPERIMENTAL_V2.md](reports/BILAN_EXPERIMENTAL_V2.md) pour la synthèse académique complète et [benchmark/PROTOCOL.md](benchmark/PROTOCOL.md) pour le détail du protocole et de la reproductibilité.

## Mise en place MongoDB locale (Replica Set `rs0`, requis pour Q10)
```powershell
# Démarrer mongod avec replicaSet rs0 (exemple configuration locale Windows hors dépôt Git)
mongod --config C:\Users\utilisateur\mongodb-local\mongod.conf

# Initialiser rs0 (une seule fois)
mongosh --host 127.0.0.1 --port 27017 --eval "rs.initiate({_id:'rs0', members:[{_id:0, host:'127.0.0.1:27017'}]})"
```
Renseigner dans `.env` : `MONGO_URI=mongodb://127.0.0.1:27017/?replicaSet=rs0`, `MONGODB_URI` (identique), `MONGO_DB_REFERENCES` et `MONGO_DB_EMBEDDED` (deux bases distinctes). Ne jamais commiter `.env`.

## Ordre de travail recommandé
1. Importer et valider le schéma SQL fourni dans `mysql/schema.sql`.
2. Générer un petit jeu de données de test avant les millions de commandes.
3. Implémenter les deux modèles MongoDB.
4. Migrer puis valider les données.
5. Implémenter les requêtes équivalentes.
6. Lancer les benchmarks dans des conditions documentées.
7. Rédiger le rapport à partir des résultats réellement obtenus.

## Règles expérimentales
- Utiliser les mêmes données et conditions comparables pour les trois modèles.
- Documenter machine, versions, volume, index, nombre d'exécutions et cache.
- Ne jamais inventer ou extrapoler des résultats dans le rapport.
- Conserver les résultats bruts CSV dans `benchmark/results/`.
