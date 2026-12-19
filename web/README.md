# SQL vs NoSQL — Plateforme Web Interactive

Application Web full-stack comparant **MySQL (InnoDB)**, **MongoDB Références** et **MongoDB Imbriqué** sur les jeux de données e-commerce `10k`, `100k` et `1M` commandes.

- **Auteurs** : Kamboua Farah & Ibtissam Lakouairi
- **Backend** : FastAPI + Python + Pydantic v2 + `mysql-connector-python` + PyMongo + `psutil`
- **Frontend** : React 18 + Vite + TypeScript strict + Tailwind CSS v4 + Recharts + Lucide Icons
- **Design** : Thème sombre futuriste (fond `#080B12`, cartes `#111C2A`, bordures `#263849`, accents `#00D9FF` / `#FF9D42`, couleurs modèles fixes : MySQL `#3B82F6`, Références `#22C55E`, Imbriqué `#A78BFA`).

## Architecture (3 pages principales)

1. **`/` — Tableau de bord & Migration**
   - État de connexion en direct des 3 modèles (versions, tables/collections, cache/buffer)
   - Volumétrie temps réel par jauges circulaires (clients, produits, commandes, lignes, paiements)
   - Espace disque live (InnoDB non compressé vs WiredTiger Snappy + taille logique BSON)
   - Onglet **Migration & Validation** : migration MySQL → MongoDB en tâche de fond avec progression réelle, journaux en direct, protection de la source MySQL (lecture seule stricte) et contrôle d'intégrité réel (comptages, sommes financières, doublons, échantillon doc/doc)
   - Onglet **Gestion E-commerce (CRUD)** : gestion réelle clients, produits, stocks et création de commandes transactionnelles sur le modèle choisi
   - Onglet **Schémas de données** : inspection des 3 modèles

2. **`/comparison` — Benchmark des 10 requêtes**
   - Grand graphique comparatif lumineux (courbes/barres, échelle LOG/LIN, filtres par type/modèle/métrique)
   - Catalogue complet Q1–Q10 avec objectif métier et code source des 3 implémentations
   - Exécution réelle côte à côte (avec rollback automatique optionnel pour Q9/Q10 et contrôle d'équivalence Q1–Q8)
   - Onglet **Index & plans EXPLAIN** : liste des index (protection des clés/uniques/FK), création/suppression d'index non essentiels, mesure avant/après, `EXPLAIN FORMAT=JSON` (MySQL) et `explain('executionStats')` (MongoDB)

3. **`/scaling` — Montée en charge & Recommandations**
   - Lancement contrôlé de tests de charge (`10k`, `100k`, `1M` avec confirmation obligatoire ; `5M` signalé comme expérimental non acquis)
   - Monitoring temps réel (progression, erreurs, durée, RAM hôte via `psutil`)
   - Courbes d'évolution `10k → 100k → 1M` (v2.0 réel) et stockage physique à 1M
   - Recommandations argumentées (MySQL, Références, Imbriqué, Hybride) strictement calculées depuis les mesures v2.0

## Démarrage local

### 1. Backend FastAPI

Depuis la racine du dépôt :

```powershell
& "web/backend/.venv/Scripts/uvicorn.exe" app.main:app --app-dir web/backend --host 127.0.0.1 --port 8000 --reload
```

- API : `http://127.0.0.1:8000`
- Documentation interactive : `http://127.0.0.1:8000/docs`

### 2. Frontend React

```powershell
cd web/frontend
npm install
npm run dev
```

- Interface : `http://localhost:5173`
- Variable d'environnement optionnelle : `VITE_API_BASE_URL=http://localhost:8000` (voir `web/frontend/.env.example`)

## Vérifications

```powershell
# Backend
& "web/backend/.venv/Scripts/python.exe" -m compileall -q web/backend/app
& "web/backend/.venv/Scripts/pytest.exe" web/backend/tests/test_api.py -v

# Frontend
cd web/frontend
npm run typecheck
npm run build
```

## Notes de sécurité & intégrité

- Les fichiers CSV/JSON historiques (`benchmark/results/`, `reports/`) ne sont jamais modifiés par l'application.
- La base MySQL source n'est jamais modifiée ni supprimée lors d'une migration.
- Aucun mot de passe ni URI MongoDB n'est exposé dans les réponses API.
- Une migration et un test de charge ne peuvent pas s'exécuter simultanément (`409 Conflict`).

## Limites connues

- **Volume 5M commandes** : non implémenté / bloqué (`400 Bad Request`). Les ressources locales mesurées (`7.88 GiB` RAM, `~1.06 GiB` libre, `~6.35 GiB` disque libre) sont inférieures au minimum requis (~`7.2 GiB` disque minimum pour les 3 modèles + surcharge InnoDB/WiredTiger et `~4 GiB` BSON logique `embedded`).
- **Tests de concurrence multi-utilisateurs (Web)** : non implémentés dans l'interface Web (qui exécute des benchmarks séquentiels contrôlés avec warm-ups et répétitions). Le script autonome historique `benchmark/benchmark_load.py` conserve les mesures de concurrence MySQL v1 (`1`, `5`, `10` utilisateurs).
