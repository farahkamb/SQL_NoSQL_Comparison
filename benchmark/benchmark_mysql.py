
import os
import csv
import time
import statistics
from pathlib import Path
from datetime import timedelta
from decimal import Decimal
from datetime import datetime

import mysql.connector
from dotenv import load_dotenv


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = Path(__file__).resolve().parent / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

RAW_CSV = RESULTS_DIR / "benchmark_mysql.csv"
SUMMARY_CSV = RESULTS_DIR / "benchmark_mysql_summary.csv"

DEFAULT_REPETITIONS = 10
DEFAULT_WARMUPS = 1


# ============================================================
# MYSQL CONNECTION
# ============================================================

def get_connection():
    connection = mysql.connector.connect(
        host=os.getenv("MYSQL_HOST"),
        port=int(os.getenv("MYSQL_PORT", 3306)),
        database=os.getenv("MYSQL_DATABASE"),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        autocommit=True
    )

    return connection


# ============================================================
# SQL QUERIES Q1 - Q8
# ============================================================

QUERIES = {
    "Q1": """
        SELECT
            c.id_commande,
            c.date_commande,
            c.statut,
            c.montant_total,
            c.ville_livraison
        FROM commandes c
        WHERE c.id_client = %s
        ORDER BY c.date_commande DESC
    """,

    "Q2": """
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
    """,

    "Q3": """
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
    """,

    "Q4": """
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
        ORDER BY annee, mois
    """,

    "Q5": """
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
        LIMIT 10
    """,

    "Q6": """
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
    """,

    "Q7": """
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
    """,

    "Q8": """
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
}


# ============================================================
# SELECT TEST PARAMETERS
# ============================================================

def get_test_parameters(cursor):

    cursor.execute("""
        SELECT id_client
        FROM commandes
        GROUP BY id_client
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """)

    result = cursor.fetchone()

    if result is None:
        raise RuntimeError("No customer with orders was found.")

    id_client = result[0]

    cursor.execute("""
        SELECT c.id_commande
        FROM commandes c
        JOIN lignes_commande l
            ON c.id_commande = l.id_commande
        LIMIT 1
    """)

    result = cursor.fetchone()

    if result is None:
        raise RuntimeError("No order with order lines was found.")

    id_commande = result[0]

    cursor.execute("""
        SELECT id_produit
        FROM produits
        LIMIT 1
    """)

    result = cursor.fetchone()

    if result is None:
        raise RuntimeError("No product was found.")

    id_produit = result[0]

    cursor.execute("""
        SELECT MAX(date_commande)
        FROM commandes
    """)

    max_date = cursor.fetchone()[0]

    if max_date is None:
        raise RuntimeError("No order date was found.")

    date_debut = max_date - timedelta(days=7)
    date_fin = max_date + timedelta(days=1)

    return {
        "id_client": id_client,
        "id_commande": id_commande,
        "id_produit": id_produit,
        "date_debut": date_debut,
        "date_fin": date_fin
    }


# ============================================================
# EXECUTE READ QUERY
# ============================================================

def execute_read_query(cursor, query_name, query, params=None):

    start = time.perf_counter()

    cursor.execute(query, params)
    results = cursor.fetchall()

    elapsed = time.perf_counter() - start

    return elapsed, len(results)


# ============================================================
# EXECUTE Q9: UPDATE ORDER STATUS
# ROLLBACK TO PRESERVE DATA
# ============================================================

def execute_q9(connection, cursor, params):

    connection.start_transaction()

    try:
        cursor.execute("""
            SELECT statut
            FROM commandes
            WHERE id_commande = %s
            FOR UPDATE
        """, (params["id_commande"],))

        result = cursor.fetchone()

        if result is None:
            raise RuntimeError("Test order not found.")

        old_status = result[0]

        new_status = (
            "ANNULEE"
            if old_status != "ANNULEE"
            else "PAYEE"
        )

        start = time.perf_counter()

        cursor.execute("""
            UPDATE commandes
            SET statut = %s
            WHERE id_commande = %s
        """, (new_status, params["id_commande"]))

        elapsed = time.perf_counter() - start

        affected_rows = cursor.rowcount

        connection.rollback()

        return elapsed, affected_rows

    except Exception:
        connection.rollback()
        raise


# ============================================================
# EXECUTE Q10: UPDATE PRODUCT PRICE + AUDIT
# ROLLBACK TO PRESERVE DATA
# ============================================================

def execute_q10(connection, cursor, params):

    connection.start_transaction()

    try:
        cursor.execute("""
            SELECT prix
            FROM produits
            WHERE id_produit = %s
            FOR UPDATE
        """, (params["id_produit"],))

        result = cursor.fetchone()

        if result is None:
            raise RuntimeError("Test product not found.")

        old_price = Decimal(str(result[0]))

        max_price = Decimal("99999999.99")

        if old_price < max_price:
            new_price = old_price + Decimal("0.01")
        else:
            new_price = old_price - Decimal("0.01")

        start = time.perf_counter()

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
            "benchmark_test"
        ))

        elapsed = time.perf_counter() - start

        affected_rows = cursor.rowcount

        connection.rollback()

        return elapsed, affected_rows

    except Exception:
        connection.rollback()
        raise


# ============================================================
# RUN ONE QUERY
# ============================================================

def run_query(connection, cursor, query_name, params):

    if query_name in QUERIES:

        query_params = None

        if query_name == "Q1":
            query_params = (params["id_client"],)

        elif query_name == "Q2":
            query_params = (params["id_commande"],)

        elif query_name == "Q3":
            query_params = (
                params["date_debut"],
                params["date_fin"]
            )

        elif query_name == "Q7":
            query_params = (params["id_client"],)

        return execute_read_query(
            cursor,
            query_name,
            QUERIES[query_name],
            query_params
        )

    if query_name == "Q9":
        return execute_q9(connection, cursor, params)

    if query_name == "Q10":
        return execute_q10(connection, cursor, params)

    raise ValueError(f"Unknown query: {query_name}")


# ============================================================
# SAVE CSV RESULTS
# ============================================================

def save_results(raw_results, repetitions):

    # Raw results: one row per execution
    with open(RAW_CSV, "w", newline="", encoding="utf-8-sig") as file:

        fieldnames = [
            "query",
            "run",
            "execution_time_seconds",
            "rows_affected_or_returned"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_results)

    # Summary: statistical measures per query
    with open(SUMMARY_CSV, "w", newline="", encoding="utf-8-sig") as file:

        fieldnames = [
            "query",
            "repetitions",
            "mean_seconds",
            "median_seconds",
            "std_dev_seconds",
            "min_seconds",
            "max_seconds"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for query_name, times in query_times.items():

            writer.writerow({
                "query": query_name,
                "repetitions": repetitions,
                "mean_seconds": round(statistics.mean(times), 6),
                "median_seconds": round(statistics.median(times), 6),
                "std_dev_seconds": round(
                    statistics.stdev(times) if len(times) > 1 else 0,
                    6
                ),
                "min_seconds": round(min(times), 6),
                "max_seconds": round(max(times), 6)
            })


# ============================================================
# GLOBAL QUERY TIMES
# ============================================================

query_times = {}


# ============================================================
# MAIN BENCHMARK
# ============================================================

def main():

    import argparse

    parser = argparse.ArgumentParser(
        description="MySQL benchmark for SQL vs NoSQL comparison."
    )

    parser.add_argument(
        "--repetitions",
        type=int,
        default=DEFAULT_REPETITIONS
    )

    parser.add_argument(
        "--warmups",
        type=int,
        default=DEFAULT_WARMUPS
    )

    args = parser.parse_args()

    if args.repetitions < 2:
        parser.error("--repetitions must be at least 2.")

    if args.warmups < 0:
        parser.error("--warmups cannot be negative.")

    connection = None
    cursor = None

    raw_results = []

    query_names = [
        "Q1", "Q2", "Q3", "Q4", "Q5",
        "Q6", "Q7", "Q8", "Q9", "Q10"
    ]

    try:

        print("=" * 65)
        print("MYSQL PERFORMANCE BENCHMARK")
        print("=" * 65)

        connection = get_connection()
        cursor = connection.cursor()

        print("\nDatabase connection successful.")

        cursor.execute("SELECT DATABASE(), VERSION()")
        database, version = cursor.fetchone()

        print(f"Database : {database}")
        print(f"MySQL version : {version}")

        params = get_test_parameters(cursor)

        print("\nSelected test parameters:")

        for key, value in params.items():
            print(f"{key}: {value}")

        # Verify that the selected order and product exist.
        print("\nWarm-up executions:")
        print(f"Warm-ups per query: {args.warmups}")

        for query_name in query_names:

            for _ in range(args.warmups):
                run_query(connection, cursor, query_name, params)

            print(f"{query_name}: warm-up completed")

        # Actual measurements
        print("\nStarting benchmark measurements...")
        print(f"Repetitions per query: {args.repetitions}")
        print("-" * 65)

        for query_name in query_names:

            query_times[query_name] = []

            for run_number in range(1, args.repetitions + 1):

                elapsed, row_count = run_query(
                    connection,
                    cursor,
                    query_name,
                    params
                )

                query_times[query_name].append(elapsed)

                raw_results.append({
                    "query": query_name,
                    "run": run_number,
                    "execution_time_seconds": round(elapsed, 6),
                    "rows_affected_or_returned": row_count
                })

                print(
                    f"{query_name} | "
                    f"Run {run_number:02d}/{args.repetitions} | "
                    f"{elapsed:.6f} seconds | "
                    f"{row_count} rows"
                )

        # Export results
        save_results(raw_results, args.repetitions)

        print("\n" + "=" * 65)
        print("BENCHMARK SUMMARY")
        print("=" * 65)

        for query_name, times in query_times.items():

            print(
                f"{query_name} | "
                f"Mean: {statistics.mean(times):.6f}s | "
                f"Median: {statistics.median(times):.6f}s | "
                f"Min: {min(times):.6f}s | "
                f"Max: {max(times):.6f}s"
            )

        print("\nCSV files successfully generated:")
        print(f"Raw results: {RAW_CSV}")
        print(f"Statistical summary: {SUMMARY_CSV}")

        print("\nMYSQL BENCHMARK COMPLETED SUCCESSFULLY")

    except Exception as error:

        print("\nBENCHMARK FAILED!")
        print(f"Error: {error}")

        if connection is not None and connection.in_transaction:
            connection.rollback()

        raise

    finally:

        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()
            print("\nMySQL connection closed.")


if __name__ == "__main__":
    main()
