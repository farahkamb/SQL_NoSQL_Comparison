
-- ============================================================
-- SQL vs NoSQL Comparison
-- 10 representative e-commerce queries
-- Database: ecommerce
-- SQL: MySQL
-- ============================================================


-- ============================================================
-- Q1. Orders of a specific customer
-- Parameter: id_client
-- ============================================================

SELECT
    c.id_commande,
    c.date_commande,
    c.statut,
    c.montant_total,
    c.ville_livraison
FROM commandes c
WHERE c.id_client = %s
ORDER BY c.date_commande DESC;


-- ============================================================
-- Q2. Complete details of an order
-- Parameter: id_commande
-- ============================================================

SELECT
    c.id_commande,
    c.date_commande,
    c.statut,
    cl.nom AS nom_client,
    cl.email,
    c.ville_livraison,
    p.nom AS nom_produit,
    l.quantite,
    l.prix_unitaire,
    (l.quantite * l.prix_unitaire) AS sous_total,
    pa.mode_paiement,
    pa.montant AS montant_paiement,
    pa.statut AS statut_paiement
FROM commandes c
JOIN clients cl
    ON c.id_client = cl.id_client
JOIN lignes_commande l
    ON c.id_commande = l.id_commande
JOIN produits p
    ON l.id_produit = p.id_produit
LEFT JOIN paiements pa
    ON c.id_commande = pa.id_commande
WHERE c.id_commande = %s;


-- ============================================================
-- Q3. Orders within a date range
-- Parameters: date_debut, date_fin
-- ============================================================

SELECT
    id_commande,
    id_client,
    date_commande,
    statut,
    montant_total,
    ville_livraison
FROM commandes
WHERE date_commande >= %s
  AND date_commande < %s
ORDER BY date_commande;


-- ============================================================
-- Q4. Monthly revenue
-- Revenue is calculated from accepted payments.
-- ============================================================

SELECT
    YEAR(date_paiement) AS annee,
    MONTH(date_paiement) AS mois,
    COUNT(*) AS nombre_paiements,
    SUM(montant) AS chiffre_affaires
FROM paiements
WHERE statut = 'ACCEPTE'
GROUP BY
    YEAR(date_paiement),
    MONTH(date_paiement)
ORDER BY annee, mois;


-- ============================================================
-- Q5. Top 10 best-selling products
-- ============================================================

SELECT
    p.id_produit,
    p.nom AS nom_produit,
    SUM(l.quantite) AS quantite_vendue,
    SUM(l.quantite * l.prix_unitaire) AS chiffre_affaires
FROM lignes_commande l
JOIN produits p
    ON l.id_produit = p.id_produit
GROUP BY
    p.id_produit,
    p.nom
ORDER BY quantite_vendue DESC, p.id_produit ASC
LIMIT 10;


-- ============================================================
-- Q6. Orders and revenue by delivery city
-- Excludes cancelled, pending and unpaid orders
-- from the revenue calculation.
-- ============================================================

SELECT
    ville_livraison,
    COUNT(*) AS nombre_commandes,
    SUM(
        CASE
            WHEN statut IN ('PAYEE', 'EXPEDIEE', 'LIVREE')
            THEN montant_total
            ELSE 0
        END
    ) AS chiffre_affaires,
    AVG(
        CASE
            WHEN statut IN ('PAYEE', 'EXPEDIEE', 'LIVREE')
            THEN montant_total
        END
    ) AS panier_moyen
FROM commandes
GROUP BY ville_livraison
ORDER BY nombre_commandes DESC;


-- ============================================================
-- Q7. Payment history of a customer
-- Parameter: id_client
-- ============================================================

SELECT
    pa.id_paiement,
    pa.id_commande,
    c.date_commande,
    pa.date_paiement,
    pa.mode_paiement,
    pa.montant,
    pa.statut
FROM paiements pa
JOIN commandes c
    ON pa.id_commande = c.id_commande
WHERE c.id_client = %s
ORDER BY pa.date_paiement DESC;


-- ============================================================
-- Q8. Products with low stock
-- ============================================================

SELECT
    p.id_produit,
    p.nom AS nom_produit,
    cat.libelle AS categorie,
    s.quantite,
    s.seuil_alerte
FROM stocks s
JOIN produits p
    ON s.id_produit = p.id_produit
JOIN categories cat
    ON p.id_categorie = cat.id_categorie
WHERE s.quantite <= s.seuil_alerte
ORDER BY s.quantite ASC;


-- ============================================================
-- Q9. Update an order status
-- Parameters: new_status, id_commande
-- ============================================================

UPDATE commandes
SET statut = %s
WHERE id_commande = %s;


-- ============================================================
-- Q10. Update a product price and record price history
-- Parameters: id_produit, nouveau_prix, utilisateur
--
-- IMPORTANT:
-- Execute this operation using Python transaction handling.
-- Do not execute this block as one parameterized SQL statement.
-- ============================================================

START TRANSACTION;

SELECT prix
FROM produits
WHERE id_produit = %s
FOR UPDATE;

-- The Python script must:
-- 1. Check that the product exists.
-- 2. Check that the new price differs from the old price.
-- 3. Update the product price.
-- 4. Insert the price history.
-- 5. Commit if everything succeeds, otherwise rollback.

UPDATE produits
SET prix = %s
WHERE id_produit = %s;

INSERT INTO audit_prix (
    id_produit,
    ancien_prix,
    nouveau_prix,
    date_modification,
    utilisateur
)
VALUES (
    %s,
    %s,
    %s,
    CURRENT_TIMESTAMP,
    %s
);

COMMIT;


-- ============================================================
-- END OF SQL QUERIES
-- ============================================================
