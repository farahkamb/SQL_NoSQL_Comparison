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
- `mysql/` : schéma, génération des données, requêtes et index SQL.
- `mongodb/` : deux modèles MongoDB, requêtes et index.
- `migration/` : extraction, transformation, chargement et validation.
- `benchmark/` : mesures reproductibles et résultats CSV.
- `reports/` : figures, tableaux et éléments du rapport.

## Prérequis
- Python 3.10+
- MySQL 8+
- MongoDB 7+ (local ou Atlas)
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
