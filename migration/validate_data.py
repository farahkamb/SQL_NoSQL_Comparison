
import json
import sys
import time
import argparse
from decimal import Decimal
from pathlib import Path

import mysql.connector
from pymongo import MongoClient
from bson.decimal128 import Decimal128

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common.mysql_config import get_mysql_config
from mongodb.config import get_mongo_config
from migration.mysql_to_mongodb import (
    MYSQL_CONFIG,
    TABLES,
    convert_row,
    read_batches,
    fetch_rows,
    fetch_related,
    source_counts,
    verify_counts
)


# Conversion des montants BSON vers Decimal
def normalize(value):
    if isinstance(value, Decimal128):
        return value.to_decimal()

    if isinstance(value, dict):
        return {
            key: normalize(val)
            for key, val in value.items()
        }

    if isinstance(value, list):
        return [normalize(val) for val in value]

    return value


# Comparaison de deux documents
def compare(expected, actual):
    return normalize(expected) == normalize(actual)


# Validation complete du modele reference
def validate_references(connection, database, batch_size):
    print("\n=== VALIDATION MODELE REFERENCE ===")

    errors = 0

    for table, primary_key in TABLES.items():
        checked = 0
        table_errors = 0

        for rows in read_batches(
            connection, table, primary_key, batch_size
        ):
            ids = [row[primary_key] for row in rows]

            documents = {
                doc["_id"]: doc
                for doc in database[table].find(
                    {"_id": {"$in": ids}}
                )
            }

            for row in rows:
                expected = convert_row(row, primary_key)
                actual = documents.get(expected["_id"])

                if not compare(expected, actual):
                    table_errors += 1

                    if table_errors <= 5:
                        print(
                            f"Erreur {table}, "
                            f"ID={expected['_id']}"
                        )

                checked += 1

        errors += table_errors

        print(
            f"{table:20} : {checked:>8,} verifies | "
            f"{table_errors} erreurs | "
            f"{'OK' if table_errors == 0 else 'ECHEC'}"
        )

    return errors


# Validation des collections simples
def validate_simple(
    connection, database, table, batch_size
):
    errors = 0
    checked = 0
    primary_key = TABLES[table]

    for rows in read_batches(
        connection, table, primary_key, batch_size
    ):
        ids = [row[primary_key] for row in rows]

        documents = {
            doc["_id"]: doc
            for doc in database[table].find(
                {"_id": {"$in": ids}}
            )
        }

        for row in rows:
            expected = convert_row(row, primary_key)
            actual = documents.get(expected["_id"])

            if not compare(expected, actual):
                errors += 1

                if errors <= 5:
                    print(
                        f"Erreur {table}, "
                        f"ID={expected['_id']}"
                    )

            checked += 1

    print(
        f"{table:20} : {checked:>8,} verifies | "
        f"{errors} erreurs | "
        f"{'OK' if errors == 0 else 'ECHEC'}"
    )

    return errors


# Validation des produits et stocks imbriques
def validate_products(connection, database, batch_size):
    errors = 0
    checked = 0

    for rows in read_batches(
        connection, "produits", "id_produit", batch_size
    ):
        ids = [row["id_produit"] for row in rows]

        stocks = fetch_related(
            connection, "stocks", "id_produit", ids
        )

        stock_map = {
            row["id_produit"]: {
                "quantite": row["quantite"],
                "seuil_alerte": row["seuil_alerte"]
            }
            for row in stocks
        }

        documents = {
            doc["_id"]: doc
            for doc in database.produits.find(
                {"_id": {"$in": ids}}
            )
        }

        for row in rows:
            expected = convert_row(row, "id_produit")

            expected["stock"] = stock_map.get(
                row["id_produit"]
            )

            actual = documents.get(row["id_produit"])

            if not compare(expected, actual):
                errors += 1

                if errors <= 5:
                    print(
                        f"Erreur produit/stock, "
                        f"ID={row['id_produit']}"
                    )

            checked += 1

    print(
        f"{'produits + stocks':20} : "
        f"{checked:>8,} verifies | "
        f"{errors} erreurs | "
        f"{'OK' if errors == 0 else 'ECHEC'}"
    )

    return errors


# Validation des commandes imbriquees
def validate_orders(connection, database, batch_size):
    errors = 0
    checked = 0

    for orders in read_batches(
        connection, "commandes", "id_commande", batch_size
    ):
        order_ids = [
            row["id_commande"] for row in orders
        ]

        client_ids = [
            row["id_client"] for row in orders
        ]

        clients = fetch_related(
            connection, "clients", "id_client", client_ids
        )

        lines = fetch_related(
            connection, "lignes_commande",
            "id_commande", order_ids
        )

        payments = fetch_related(
            connection, "paiements",
            "id_commande", order_ids
        )

        products = fetch_related(
            connection,
            "produits",
            "id_produit",
            [row["id_produit"] for row in lines]
        )

        client_map = {
            row["id_client"]: convert_row(row)
            for row in clients
        }

        product_map = {
            row["id_produit"]: row
            for row in products
        }

        line_map = {}

        for line in lines:
            product = product_map[line["id_produit"]]

            expected_line = {
                "id_ligne": line["id_ligne"],
                "id_produit": line["id_produit"],
                "id_categorie": product["id_categorie"],
                "nom_produit": product["nom"],
                "quantite": line["quantite"],
                "prix_unitaire": line["prix_unitaire"]
            }

            line_map.setdefault(
                line["id_commande"], []
            ).append(expected_line)

        payment_map = {}

        for payment in payments:
            document = convert_row(payment)
            order_id = document.pop("id_commande")
            payment_map[order_id] = document

        documents = {
            doc["_id"]: doc
            for doc in database.commandes.find(
                {"_id": {"$in": order_ids}}
            )
        }

        for order in orders:
            order_id = order["id_commande"]

            expected = convert_row(
                order, "id_commande"
            )

            expected.pop("id_client")

            expected["client"] = client_map[
                order["id_client"]
            ]

            expected["lignes_commande"] = sorted(
                line_map.get(order_id, []),
                key=lambda line: line["id_ligne"]
            )

            expected["paiement"] = payment_map.get(
                order_id
            )

            actual = documents.get(order_id)

            if actual is not None:
                actual["lignes_commande"] = sorted(
                    actual.get("lignes_commande", []),
                    key=lambda line: line["id_ligne"]
                )

            if not compare(expected, actual):
                errors += 1

                if errors <= 5:
                    print(
                        f"Erreur commande imbriquee, "
                        f"ID={order_id}"
                    )

            checked += 1

        print(
            f"Commandes verifiees : {checked:,}"
        )

    print(
        f"{'commandes':20} : {checked:>8,} verifies | "
        f"{errors} erreurs | "
        f"{'OK' if errors == 0 else 'ECHEC'}"
    )

    return errors


# Validation du modele imbrique
def validate_embedded(connection, database, batch_size):
    print("\n=== VALIDATION MODELE IMBRIQUE ===")

    errors = 0

    for table in ["clients", "categories", "audit_prix"]:
        errors += validate_simple(
            connection, database, table, batch_size
        )

    errors += validate_products(
        connection, database, batch_size
    )

    errors += validate_orders(
        connection, database, batch_size
    )

    return errors


# Verification des relations dans MySQL
def validate_relations(connection):
    print("\n=== VALIDATION DES RELATIONS ===")

    relations = [
        ("produits", "id_categorie",
         "categories", "id_categorie"),

        ("stocks", "id_produit",
         "produits", "id_produit"),

        ("commandes", "id_client",
         "clients", "id_client"),

        ("lignes_commande", "id_commande",
         "commandes", "id_commande"),

        ("lignes_commande", "id_produit",
         "produits", "id_produit"),

        ("paiements", "id_commande",
         "commandes", "id_commande"),

        ("audit_prix", "id_produit",
         "produits", "id_produit")
    ]

    errors = 0

    for child, foreign_key, parent, primary_key in relations:
        query = f"""
            SELECT COUNT(*) AS total
            FROM {child} AS c
            LEFT JOIN {parent} AS p
                ON c.{foreign_key} = p.{primary_key}
            WHERE p.{primary_key} IS NULL
        """

        count = fetch_rows(
            connection, query
        )[0]["total"]

        errors += count

        print(
            f"{child} -> {parent} : "
            f"{count} references orphelines | "
            f"{'OK' if count == 0 else 'ECHEC'}"
        )

    return errors


# Calcul d'une somme MongoDB
def mongo_sum(collection, field):
    result = list(collection.aggregate([
        {
            "$group": {
                "_id": None,
                "total": {"$sum": field}
            }
        }
    ]))

    if not result:
        return Decimal("0")

    return Decimal(str(normalize(result[0]["total"])))


# Verification des montants financiers
def validate_amounts(connection, references, embedded):
    print("\n=== VALIDATION DES MONTANTS ===")

    sql_orders = fetch_rows(
        connection,
        """
        SELECT COALESCE(SUM(montant_total), 0) AS total
        FROM commandes
        """
    )[0]["total"]

    sql_payments = fetch_rows(
        connection,
        """
        SELECT COALESCE(SUM(montant), 0) AS total
        FROM paiements
        """
    )[0]["total"]

    sql_lines = fetch_rows(
        connection,
        """
        SELECT COALESCE(
            SUM(quantite * prix_unitaire), 0
        ) AS total
        FROM lignes_commande
        """
    )[0]["total"]

    ref_orders = mongo_sum(
        references.commandes, "$montant_total"
    )

    emb_orders = mongo_sum(
        embedded.commandes, "$montant_total"
    )

    ref_payments = mongo_sum(
        references.paiements, "$montant"
    )

    emb_payments = mongo_sum(
        embedded.commandes, "$paiement.montant"
    )

    ref_lines = mongo_sum(
        references.lignes_commande,
        {
            "$multiply": [
                "$quantite", "$prix_unitaire"
            ]
        }
    )

    result = list(embedded.commandes.aggregate([
        {"$unwind": "$lignes_commande"},
        {
            "$group": {
                "_id": None,
                "total": {
                    "$sum": {
                        "$multiply": [
                            "$lignes_commande.quantite",
                            "$lignes_commande.prix_unitaire"
                        ]
                    }
                }
            }
        }
    ]))

    emb_lines = (
        normalize(result[0]["total"])
        if result else Decimal("0")
    )

    checks = [
        ("Total commandes",
         sql_orders, ref_orders, emb_orders),

        ("Total paiements",
         sql_payments, ref_payments, emb_payments),

        ("Total lignes",
         sql_lines, ref_lines, emb_lines)
    ]

    errors = 0

    for label, sql, ref, emb in checks:
        ok = sql == ref == emb

        if not ok:
            errors += 1

        print(f"\n{label}")
        print(f"  MySQL      : {sql:,.2f}")
        print(f"  References : {ref:,.2f}")
        print(f"  Imbrique   : {emb:,.2f}")
        print(f"  Etat       : {'OK' if ok else 'ECHEC'}")

    return errors


# Programme principal
def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--batch-size", type=int, default=1000
    )

    parser.add_argument(
        "--mysql-database",
        default=None,
        help="Base MySQL source (defaut : MYSQL_DATABASE dans .env)."
    )

    parser.add_argument(
        "--db-references",
        default=None,
        help="Base MongoDB references (defaut : MONGO_DB_REFERENCES dans .env)."
    )

    parser.add_argument(
        "--db-embedded",
        default=None,
        help="Base MongoDB imbriquee (defaut : MONGO_DB_EMBEDDED dans .env)."
    )

    parser.add_argument(
        "--output-json",
        default=None,
        help="Chemin JSON optionnel pour sauvegarder le rapport de validation."
    )

    args = parser.parse_args()

    if args.batch_size <= 0:
        parser.error("La taille du lot doit etre positive.")

    mongo_config = get_mongo_config()
    mysql_cfg = get_mysql_config(database=args.mysql_database)
    ref_db_name = args.db_references or mongo_config.db_references
    emb_db_name = args.db_embedded or mongo_config.db_embedded
    if ref_db_name == emb_db_name:
        parser.error("--db-references et --db-embedded doivent designer deux bases distinctes.")

    connection = None
    mongo = None
    started_at = time.perf_counter_ns()

    try:
        connection = mysql.connector.connect(
            **mysql_cfg
        )

        print(f"Connexion MySQL reussie ({mysql_cfg['database']}).")

        mongo = MongoClient(
            mongo_config.uri,
            serverSelectionTimeoutMS=5000
        )

        mongo.admin.command("ping")

        print("Connexion MongoDB reussie.")

        references = mongo[ref_db_name]
        embedded = mongo[emb_db_name]

        connection.start_transaction(
            consistent_snapshot=True,
            isolation_level="REPEATABLE READ",
            readonly=True
        )

        expected = source_counts(connection)

        if expected["commandes"] == 0:
            raise RuntimeError(
                "La base source ne contient aucune commande."
            )

        counts_ok = verify_counts(
            expected, references, embedded
        )

        reference_errors = validate_references(
            connection, references, args.batch_size
        )

        embedded_errors = validate_embedded(
            connection, embedded, args.batch_size
        )

        relation_errors = validate_relations(
            connection
        )

        amount_errors = validate_amounts(
            connection, references, embedded
        )

        print("\n" + "=" * 60)
        print("RAPPORT FINAL DE VALIDATION")
        print("=" * 60)

        results = [
            ("Comptages", counts_ok),
            ("Modele reference", reference_errors == 0),
            ("Modele imbrique", embedded_errors == 0),
            ("Integrite relationnelle", relation_errors == 0),
            ("Montants financiers", amount_errors == 0)
        ]

        for label, ok in results:
            print(
                f"{label:30} : "
                f"{'OK' if ok else 'ECHEC'}"
            )

        if args.output_json:
            duration_s = (time.perf_counter_ns() - started_at) / 1e9
            report_path = Path(args.output_json)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(
                    {
                        "mysql_database": mysql_cfg["database"],
                        "db_references": ref_db_name,
                        "db_embedded": emb_db_name,
                        "batch_size": args.batch_size,
                        "source_counts": expected,
                        "checks": {label: ok for label, ok in results},
                        "error_counts": {
                            "reference_errors": reference_errors,
                            "embedded_errors": embedded_errors,
                            "relation_errors": relation_errors,
                            "amount_errors": amount_errors,
                        },
                        "duration_seconds": round(duration_s, 6),
                        "all_passed": all(ok for _, ok in results),
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            print(f"Rapport de validation enregistre : {report_path}")

        if all(ok for _, ok in results):
            print("\nVALIDATION TERMINEE AVEC SUCCES")
            print("Aucune perte de donnees detectee.")
            print("Les trois modeles sont coherents.")
        else:
            raise RuntimeError(
                "Des differences ont ete detectees."
            )

        connection.commit()

    finally:
        if connection is not None:
            if connection.in_transaction:
                connection.rollback()

            connection.close()

        if mongo is not None:
            mongo.close()

        print("Connexions fermees.")


if __name__ == "__main__":
    main()



