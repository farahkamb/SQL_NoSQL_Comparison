-- ============================================================
-- SQL vs NoSQL Comparison — MySQL Indexes
-- Database: ecommerce (MySQL 8+ / InnoDB)
--
-- Ce fichier distingue :
--   1. Les index de reference deja crees par mysql/schema.sql (documentation).
--   2. Les index experimentaux CONSERVES (executes par ce script).
--   3. Les index testes puis ABANDONNES (commentes, NON actives).
--
-- Source documentaire : benchmark/results/README.md
-- Volume d'etude initial : 1 000 000 commandes (3 002 125 lignes_commande).
-- ============================================================

-- ------------------------------------------------------------
-- 1. INDEX DE REFERENCE (deja definis dans mysql/schema.sql)
--    Ne pas les recreer ici afin d'eviter des erreurs de doublon.
-- ------------------------------------------------------------
-- PRIMARY KEY sur toutes les tables (id_client, id_categorie, id_produit,
--   id_commande, id_ligne, id_paiement, id_audit ; et stocks.id_produit)
-- UNIQUE sur clients(email)
-- UNIQUE sur categories(libelle)
-- UNIQUE uq_paiement_commande sur paiements(id_commande)
-- INDEX fk_produit_categorie sur produits(id_categorie) (implicite via FK)
-- INDEX idx_commandes_client sur commandes(id_client)
-- INDEX fk_ligne_commande sur lignes_commande(id_commande) (implicite via FK)
-- INDEX idx_lignes_produit sur lignes_commande(id_produit)

-- ------------------------------------------------------------
-- 2. INDEX EXPERIMENTAUX CONSERVES (actives par ce script)
--    Remarque : sous MySQL 8+, CREATE INDEX echoue si l'index
--    existe deja. Verifier au prealable avec SHOW INDEX.
-- ------------------------------------------------------------

-- Optimise Q3 (commandes sur une plage de dates).
-- Dans benchmark/results/1000000_orders/ (conditions non strictement controlees),
-- Q3 passe de ~0.746 s (avant) a ~0.053 s (apres).
CREATE INDEX idx_commandes_date
    ON commandes(date_commande);

-- Index couvrant pour Q5 (top 10 des produits vendus : quantite et CA).
-- Dans benchmark/results/1000000_orders/ (conditions non strictement controlees),
-- Q5 passe de ~12.687 s (avant) a ~5.713 s (apres).
CREATE INDEX idx_lignes_produit_quantite_prix
    ON lignes_commande(id_produit, quantite, prix_unitaire);

-- ------------------------------------------------------------
-- 3. INDEX TESTES PUIS ABANDONNES (COMMENTES — NE PAS ACTIVER)
--    Decisions basees sur EXPLAIN ANALYZE et mesures observees.
-- ------------------------------------------------------------

-- ABANDONNE : faible selectivite pour Q4.
-- Environ 85 % des paiements ont le statut 'ACCEPTE'
-- (poids generes : PAYEE 20 %, EXPEDIEE 20 %, LIVREE 45 %).
-- L'index non couvrant (montant absent) n'etait pas avantageux.
-- CREATE INDEX idx_paiements_statut_date
--     ON paiements(statut, date_paiement);
-- DROP INDEX idx_paiements_statut_date ON paiements;

-- ABANDONNE : Q6 doit agreger l'ensemble des commandes par ville
-- (10 villes, distribution quasi uniforme : ~10 % par ville).
-- L'index sur ville_livraison n'ameliorait pas le plan d'execution.
-- CREATE INDEX idx_commandes_ville
--     ON commandes(ville_livraison);
-- DROP INDEX idx_commandes_ville ON commandes;

-- ------------------------------------------------------------
-- 4. NOTE POUR AUDIT / AMELIORATIONS FUTURES (NON TESTES)
-- ------------------------------------------------------------
-- audit_prix(id_produit) ne possede actuellement ni cle etrangere
-- ni index secondaire dans mysql/schema.sql. A evaluer lors de
-- la phase suivante si des requetes d'historique par produit sont ajoutees.

-- ------------------------------------------------------------
-- 5. VERIFICATION DES INDEX PRESENTS (lecture seule)
-- ------------------------------------------------------------
-- SHOW INDEX FROM commandes;
-- SHOW INDEX FROM lignes_commande;
-- SHOW INDEX FROM paiements;
