# Résultats des benchmarks MySQL

## 1. Présentation

Ce dossier contient les résultats des expérimentations réalisées sur MySQL dans le cadre du projet **SQL vs NoSQL Comparison**.

L'objectif est d'évaluer les performances de MySQL sur une base de données e-commerce contenant :

- 1 000 000 commandes ;
- 3 002 125 lignes de commande ;
- 1 000 000 paiements ;
- 1 000 clients ;
- 500 produits ;
- 20 catégories.

Les expérimentations portent sur le temps d'exécution des requêtes, l'impact des index, l'espace disque utilisé et le comportement sous charge.

## 2. Benchmark des requêtes SQL

Le script `benchmark_mysql.py` mesure les performances des dix requêtes SQL du projet.

Les mesures sont réalisées avec :
- 1 exécution de préchauffage (*warm-up*) ;
- 10 répétitions par requête ;
- calcul du temps moyen et d'autres statistiques descriptives.

Commande utilisée :

```powershell
python .\benchmark\benchmark_mysql.py --repetitions 10 --warmups 1
```

### Résultats finaux après optimisation des index

| Requête | Temps moyen (secondes) |
|---|---:|
| Q1 | 0.020164 |
| Q2 | 0.001652 |
| Q3 | 0.053288 |
| Q4 | 1.462511 |
| Q5 | 5.712519 |
| Q6 | 2.320277 |
| Q7 | 0.061540 |
| Q8 | 0.002001 |
| Q9 | 0.001463 |
| Q10 | 0.002392 |

Les résultats détaillés sont enregistrés dans :

- `benchmark_mysql.csv` : mesures individuelles.
- `benchmark_mysql_summary.csv` : statistiques récapitulatives.

### Analyse

Les résultats montrent des différences importantes selon la complexité des requêtes.

- Q2 et Q8 présentent des temps d'exécution très faibles.
- Q3 bénéficie de l'indexation sur la date des commandes.
- Q5 reste une requête coûteuse en raison des opérations d'agrégation et de classement sur plusieurs millions de lignes.
- Q4 et Q6 nécessitent également des traitements importants sur un grand volume de données.

## 3. Étude de l'impact des index

Plusieurs index ont été étudiés afin d'améliorer les performances.

### Index ajoutés

```sql
CREATE INDEX idx_commandes_date
ON commandes(date_commande);

CREATE INDEX idx_lignes_produit_quantite_prix
ON lignes_commande(id_produit, quantite, prix_unitaire);
```

Deux autres index ont été testés puis supprimés après analyse de leur impact :

```sql
DROP INDEX idx_paiements_statut_date
ON paiements;

DROP INDEX idx_commandes_ville
ON commandes;
```

### Observations

- `idx_commandes_date` améliore l'accès aux commandes sur une période donnée.
- `idx_lignes_produit_quantite_prix` constitue un index couvrant utile pour la requête Q5.
- L'index sur le statut et la date des paiements n'était pas avantageux pour Q4, car une grande proportion des paiements correspondait au statut recherché.
- L'index sur la ville de livraison n'améliorait pas Q6, car la requête devait traiter une grande partie des commandes.

Les décisions ont été prises en examinant les plans d'exécution avec `EXPLAIN ANALYZE` et en comparant les temps observés.

Les mesures avant et après optimisation sont conservées dans :

- `benchmark_mysql_before_indexes.csv`
- `benchmark_mysql_summary_before_indexes.csv`

**Remarque méthodologique :** les paramètres et le nombre de lignes retournées n'étaient pas strictement identiques dans toutes les exécutions avant et après optimisation. Les comparaisons de temps doivent donc être interprétées avec prudence et ne constituent pas une mesure parfaitement contrôlée de l'effet de chaque index.

## 4. Analyse de l'espace disque

L'espace occupé par la base de données a été mesuré à partir des informations de `information_schema`.

### Résultats

| Élément | Taille (MB) |
|---|---:|
| Données | 247.11 |
| Index | 292.75 |
| **Total** | **539.86** |

Les index représentent environ **54,23 %** de l'espace total utilisé.

La table `lignes_commande` est la plus volumineuse, avec environ 344,59 MB, données et index compris.

Cette observation montre que l'indexation peut améliorer les performances de lecture, mais qu'elle entraîne également un coût en espace de stockage.

## 5. Test de charge

Le test de charge est réalisé avec le script `benchmark_load.py`.

Chaque utilisateur simulé exécute les huit requêtes de lecture Q1 à Q8. Les requêtes de modification Q9 et Q10 sont exclues afin de préserver l'état de la base de données.

Trois niveaux de concurrence ont été testés :

- 1 utilisateur simultané ;
- 5 utilisateurs simultanés ;
- 10 utilisateurs simultanés.

Commande utilisée :

```powershell
python .\benchmark\benchmark_load.py
```

### Résultats globaux

| Utilisateurs simultanés | Requêtes réussies | Échecs | Temps total (s) | Débit (requêtes/s) |
|---:|---:|---:|---:|---:|
| 1 | 8 | 0 | 11.789 | 0.679 |
| 5 | 40 | 0 | 34.425 | 1.162 |
| 10 | 80 | 0 | 77.973 | 1.026 |

### Analyse

Les 128 requêtes exécutées pendant les trois scénarios ont réussi, sans aucun échec.

Le débit augmente entre 1 et 5 utilisateurs, puis diminue légèrement à 10 utilisateurs. Cela suggère que l'augmentation de la concurrence ne garantit pas une augmentation proportionnelle du débit.

La requête Q5 est particulièrement sensible à la concurrence : son temps moyen observé passe d'environ 6,63 secondes avec un utilisateur à 55,02 secondes avec dix utilisateurs.

Les requêtes Q2 et Q8 restent, quant à elles, très rapides.

Ces résultats caractérisent uniquement les trois scénarios testés. Ils ne permettent pas de déterminer la capacité maximale de MySQL ni son point de saturation.

Les fichiers de résultats sont :

- `benchmark_load.csv` : mesures détaillées des exécutions.
- `benchmark_load_summary.csv` : statistiques par niveau de concurrence et par requête.

## 6. Conclusion

Les expérimentations montrent que MySQL assure correctement l'exécution des dix requêtes fonctionnelles sur le jeu de données utilisé.

L'optimisation par index améliore certaines opérations, notamment les recherches par date et les agrégations sur les lignes de commande. Cependant, tous les index ne sont pas nécessairement bénéfiques : leur utilité dépend de la sélectivité des colonnes et du plan d'exécution.

Le test de charge confirme que les scénarios étudiés ont été exécutés sans erreur, tout en mettant en évidence une dégradation des performances de certaines requêtes coûteuses lorsque le nombre d'utilisateurs augmente.

Ces résultats constituent la référence SQL pour la comparaison avec les deux architectures MongoDB :

1. MongoDB avec documents référencés.
2. MongoDB avec documents embarqués.

La comparaison finale devra tenir compte des mêmes volumes de données, des mêmes paramètres de requêtes et de conditions expérimentales aussi proches que possible.