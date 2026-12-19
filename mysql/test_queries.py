
import os
import time
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta

import mysql.connector
from dotenv import load_dotenv

# ============================================================
# 1. CONFIGURATION
# ============================================================

load_dotenv()

def get_connection():
    """Connect to the ecommerce MySQL database."""
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST"),
        port=int(os.getenv("MYSQL_PORT", 3306)),
        database=os.getenv("MYSQL_DATABASE"),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD")
    )

# ============================================================
# 2. EXECUTE AND MEASURE A READ QUERY
# ============================================================

def execute_read_query(cursor, name, query, params=None):
    """Execute a SELECT query and measure its execution time."""

    start_time = time.perf_counter()

    cursor.execute(query, params or ())
    results = cursor.fetchall()

    elapsed = time.perf_counter() - start_time

    print(f"{name:<5} | {len(results):>10} rows | {elapsed:.6f} seconds")

    return results

# ============================================================
# 3. SELECT TEST PARAMETERS FROM EXISTING DATA
# ============================================================

def get_test_parameters(cursor):

    # Customer with the highest number of orders
    cursor.execute("""
        SELECT id_client
        FROM commandes
        GROUP BY id_client
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """)
    id_client = cursor.fetchone()[0]

    # An existing order containing at least one line
    cursor.execute("""
        SELECT c.id_commande
        FROM commandes c
        JOIN lignes_commande l
            ON c.id_commande = l.id_commande
        LIMIT 1
    """)
    id_commande = cursor.fetchone()[0]

    # A product with an existing price
    cursor.execute("""
        SELECT id_produit
        FROM produits
        ORDER BY id_produit
        LIMIT 1
    """)
    id_produit = cursor.fetchone()[0]

    # A date range covering the last seven days of available data
    cursor.execute("""
        SELECT MAX(date_commande)
        FROM commandes
    """)
    max_date = cursor.fetchone()[0]

    date_fin = max_date + timedelta(days=1)
    date_debut = max_date - timedelta(days=6)

    return {
        "id_client": id_client,
        "id_commande": id_commande,
        "id_produit": id_produit,
        "date_debut": date_debut,
        "date_fin": date_fin
    }

# ============================================================
# 4. Q1 TO Q8: READ QUERIES
# ============================================================

def test_read_queries(cursor, params):

    print("\n" + "=" * 65)
    print("TESTING READ QUERIES (Q1 - Q8)")
    print("=" * 65)

    # Q1. Orders of a specific customer
    q1 = """
        SELECT
            c.id_commande,
            c.date_commande,
            c.statut,
            c.montant_total,
            c.ville_livraison
        FROM commandes c
        WHERE c.id_client = %s
        ORDER BY c.date_commande DESC
    """

    execute_read_query(
        cursor, "Q1", q1, (params["id_client"],)
    )

    # Q2. Complete details of an order
    q2 = """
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
        WHERE c.id_commande = %s
    """

    execute_read_query(
        cursor, "Q2", q2, (params["id_commande"],)
    )

    # Q3. Orders within a date range
    q3 = """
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
        ORDER BY date_commande
    """

    execute_read_query(
        cursor,
        "Q3",
        q3,
        (params["date_debut"], params["date_fin"])
    )

    # Q4. Monthly revenue from accepted payments
    q4 = """
        SELECT
            YEAR(date_paiement) AS annee,
            MONTH(date_paiement) AS mois,
            COUNT(*) AS nombre_paiements,
            SUM(montant) AS chiffre_affaires
        FROM paiements
        WHERE statut = 'ACCEPTE'
        GROUP BY YEAR(date_paiement), MONTH(date_paiement)
        ORDER BY annee, mois
    """

    execute_read_query(cursor, "Q4", q4)

    # Q5. Top 10 best-selling products
    q5 = """
        SELECT
            p.id_produit,
            p.nom AS nom_produit,
            SUM(l.quantite) AS quantite_vendue,
            SUM(l.quantite * l.prix_unitaire) AS chiffre_affaires
        FROM lignes_commande l
        JOIN produits p
            ON l.id_produit = p.id_produit
        GROUP BY p.id_produit, p.nom
        ORDER BY quantite_vendue DESC, p.id_produit ASC
        LIMIT 10
    """

    execute_read_query(cursor, "Q5", q5)

    # Q6. Orders and revenue by delivery city
    q6 = """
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
        ORDER BY nombre_commandes DESC
    """

    execute_read_query(cursor, "Q6", q6)

    # Q7. Payment history of a customer
    q7 = """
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
        ORDER BY pa.date_paiement DESC
    """

    execute_read_query(
        cursor, "Q7", q7, (params["id_client"],)
    )

    # Q8. Products with low stock
    q8 = """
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
        ORDER BY s.quantite ASC
    """

    execute_read_query(cursor, "Q8", q8)

# ============================================================
# 5. Q9: UPDATE ORDER STATUS (ROLLBACK TEST)
# ============================================================

def test_q9(connection, params):

    print("\n" + "=" * 65)
    print("TESTING Q9: UPDATE ORDER STATUS")
    print("=" * 65)

    cursor = connection.cursor()

    try:
        connection.start_transaction()

        cursor.execute("""
            SELECT statut
            FROM commandes
            WHERE id_commande = %s
            FOR UPDATE
        """, (params["id_commande"],))

        row = cursor.fetchone()

        if row is None:
            raise ValueError("Order not found.")

        old_status = row[0]
        new_status = "ANNULEE" if old_status != "ANNULEE" else "PAYEE"

        start_time = time.perf_counter()

        cursor.execute("""
            UPDATE commandes
            SET statut = %s
            WHERE id_commande = %s
        """, (new_status, params["id_commande"]))

        elapsed = time.perf_counter() - start_time

        print(f"Order ID       : {params['id_commande']}")
        print(f"Old status     : {old_status}")
        print(f"Test status    : {new_status}")
        print(f"Rows affected  : {cursor.rowcount}")
        print(f"Execution time : {elapsed:.6f} seconds")

        connection.rollback()
        print("ROLLBACK successful: original status preserved.")

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()

# ============================================================
# 6. Q10: UPDATE PRODUCT PRICE + AUDIT (ROLLBACK TEST)
# ============================================================

def test_q10(connection, params):

    print("\n" + "=" * 65)
    print("TESTING Q10: UPDATE PRODUCT PRICE AND AUDIT")
    print("=" * 65)

    cursor = connection.cursor()

    try:
        connection.start_transaction()

        cursor.execute("""
            SELECT prix
            FROM produits
            WHERE id_produit = %s
            FOR UPDATE
        """, (params["id_produit"],))

        row = cursor.fetchone()

        if row is None:
            raise ValueError("Product not found.")

        old_price = Decimal(str(row[0]))

        if old_price < Decimal("99999999.99"):
            new_price = old_price + Decimal("0.01")
        else:
            new_price = old_price - Decimal("0.01")

        new_price = new_price.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        utilisateur = "test_queries.py"

        start_time = time.perf_counter()

        cursor.execute("""
            UPDATE produits
            SET prix = %s
            WHERE id_produit = %s
        """, (new_price, params["id_produit"]))

        cursor.execute("""
            INSERT INTO audit_prix (
                id_produit,
                ancien_prix,
                nouveau_prix,
                date_modification,
                utilisateur
            )
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP, %s)
        """, (
            params["id_produit"],
            old_price,
            new_price,
            utilisateur
        ))

        elapsed = time.perf_counter() - start_time

        print(f"Product ID     : {params['id_produit']}")
        print(f"Old price      : {old_price}")
        print(f"Test price     : {new_price}")
        print(f"Execution time : {elapsed:.6f} seconds")

        connection.rollback()
        print("ROLLBACK successful: original price preserved.")
        print("Audit insertion also cancelled.")

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()

# ============================================================
# 7. MAIN
# ============================================================

def main():

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor()

        print("=" * 65)
        print("SQL VS NoSQL - MYSQL QUERY TESTS")
        print("=" * 65)

        print("\nDatabase connection successful.")

        params = get_test_parameters(cursor)

        print("\nSelected test parameters:")
        for key, value in params.items():
            print(f"{key}: {value}")

        test_read_queries(cursor, params)

        # End the read transaction before starting update tests
        connection.rollback()

        cursor.close()
        cursor = None

        test_q9(connection, params)
        test_q10(connection, params)

        print("\n" + "=" * 65)
        print("ALL 10 QUERY TESTS COMPLETED SUCCESSFULLY")
        print("=" * 65)

    except Exception as error:
        if connection is not None:
            connection.rollback()

        print("\nTEST FAILED!")
        print(f"Error: {error}")

        raise

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()
            print("\nMySQL connection closed.")

if __name__ == "__main__":
    main()