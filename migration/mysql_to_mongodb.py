
import os
import sys
import json
import time
import argparse
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal

import mysql.connector
from pymongo import MongoClient
from bson.decimal128 import Decimal128
from bson import BSON
from dotenv import load_dotenv


# Configuration
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_mongo_config
from common.mysql_config import get_mysql_config

MYSQL_CONFIG = get_mysql_config()


def __getattr__(name):
    """Resolution paresseuse pour compatibilite avec les scripts existants."""
    if name in {"MONGO_URI", "DB_REFERENCES", "DB_EMBEDDED"}:
        config = get_mongo_config()
        mapping = {
            "MONGO_URI": config.uri,
            "DB_REFERENCES": config.db_references,
            "DB_EMBEDDED": config.db_embedded,
        }
        return mapping[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

TABLES = {
    "clients": "id_client",
    "categories": "id_categorie",
    "produits": "id_produit",
    "stocks": "id_produit",
    "commandes": "id_commande",
    "lignes_commande": "id_ligne",
    "paiements": "id_paiement",
    "audit_prix": "id_audit"
}

EMBEDDED_COLLECTIONS = [
    "clients",
    "categories",
    "produits",
    "commandes",
    "audit_prix"
]


# Conversion des types MySQL vers BSON
def convert_value(value):
    if isinstance(value, Decimal):
        return Decimal128(value)

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    return value


def convert_row(row, primary_key=None):
    document = {
        key: convert_value(value)
        for key, value in row.items()
    }

    if primary_key:
        document["_id"] = document.pop(primary_key)

    if "actif" in document:
        document["actif"] = bool(document["actif"])

    return document


# Lecture des donnees MySQL
def fetch_rows(connection, query, params=()):
    cursor = connection.cursor(dictionary=True, buffered=True)

    try:
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()


def read_batches(connection, table, primary_key, batch_size):
    last_id = 0

    while True:
        rows = fetch_rows(
            connection,
            f"""
            SELECT *
            FROM {table}
            WHERE {primary_key} > %s
            ORDER BY {primary_key}
            LIMIT %s
            """,
            (last_id, batch_size)
        )

        if not rows:
            break

        yield rows
        last_id = rows[-1][primary_key]


def fetch_related(connection, table, column, ids):
    ids = list(set(ids))

    if not ids:
        return []

    placeholders = ",".join(["%s"] * len(ids))

    return fetch_rows(
        connection,
        f"SELECT * FROM {table} "
        f"WHERE {column} IN ({placeholders})",
        tuple(ids)
    )


def insert_documents(collection, documents):
    if not documents:
        return

    for document in documents:
        if len(BSON.encode(document)) > 16 * 1024 * 1024:
            raise ValueError("Document BSON trop volumineux")

    collection.insert_many(documents, ordered=True)


# Migration du modele reference
def migrate_references(connection, database, batch_size):
    print("\n=== MIGRATION MODELE REFERENCE ===")

    for table, primary_key in TABLES.items():
        total = 0

        for rows in read_batches(
            connection, table, primary_key, batch_size
        ):
            documents = [
                convert_row(row, primary_key)
                for row in rows
            ]

            insert_documents(database[table], documents)
            total += len(documents)

        print(f"{table:20} : {total:,} documents migres")


# Migration des collections simples
def migrate_simple_collection(
    connection, database, table, batch_size
):
    total = 0

    for rows in read_batches(
        connection, table, TABLES[table], batch_size
    ):
        documents = [
            convert_row(row, TABLES[table])
            for row in rows
        ]

        insert_documents(database[table], documents)
        total += len(documents)

    print(f"{table:20} : {total:,} documents migres")


# Migration des produits avec stocks imbriques
def migrate_embedded_products(connection, database, batch_size):
    total = 0

    for rows in read_batches(
        connection, "produits", "id_produit", batch_size
    ):
        product_ids = [row["id_produit"] for row in rows]

        stocks = fetch_related(
            connection, "stocks", "id_produit", product_ids
        )

        stock_map = {
            row["id_produit"]: {
                "quantite": row["quantite"],
                "seuil_alerte": row["seuil_alerte"]
            }
            for row in stocks
        }

        documents = []

        for row in rows:
            document = convert_row(row, "id_produit")
            document["stock"] = stock_map.get(row["id_produit"])
            documents.append(document)

        insert_documents(database.produits, documents)
        total += len(documents)

    print(f"{'produits':20} : {total:,} documents migres")


# Migration des commandes avec documents imbriques
def migrate_embedded_orders(connection, database, batch_size):
    total = 0

    for orders in read_batches(
        connection, "commandes", "id_commande", batch_size
    ):
        order_ids = [row["id_commande"] for row in orders]
        client_ids = [row["id_client"] for row in orders]

        clients = fetch_related(
            connection, "clients", "id_client", client_ids
        )

        lines = fetch_related(
            connection, "lignes_commande",
            "id_commande", order_ids
        )

        payments = fetch_related(
            connection, "paiements", "id_commande", order_ids
        )

        product_ids = [row["id_produit"] for row in lines]

        products = fetch_related(
            connection, "produits", "id_produit", product_ids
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

            embedded_line = {
                "id_ligne": line["id_ligne"],
                "id_produit": line["id_produit"],
                "id_categorie": product["id_categorie"],
                "nom_produit": product["nom"],
                "quantite": line["quantite"],
                "prix_unitaire": convert_value(
                    line["prix_unitaire"]
                )
            }

            line_map.setdefault(
                line["id_commande"], []
            ).append(embedded_line)

        payment_map = {}

        for payment in payments:
            document = convert_row(payment)
            order_id = document.pop("id_commande")
            payment_map[order_id] = document

        documents = []

        for order in orders:
            order_id = order["id_commande"]
            document = convert_row(order, "id_commande")

            document.pop("id_client")

            document["client"] = client_map[order["id_client"]]

            document["lignes_commande"] = sorted(
                line_map.get(order_id, []),
                key=lambda line: line["id_ligne"]
            )

            document["paiement"] = payment_map.get(order_id)

            documents.append(document)

        insert_documents(database.commandes, documents)

        total += len(documents)
        print(f"Commandes imbriquees migrees : {total:,}")


def migrate_embedded(connection, database, batch_size):
    print("\n=== MIGRATION MODELE IMBRIQUE ===")

    for table in ["clients", "categories", "audit_prix"]:
        migrate_simple_collection(
            connection, database, table, batch_size
        )

    migrate_embedded_products(
        connection, database, batch_size
    )

    migrate_embedded_orders(
        connection, database, batch_size
    )


# Verification des comptages
def source_counts(connection):
    return {
        table: fetch_rows(
            connection,
            f"SELECT COUNT(*) AS total FROM {table}"
        )[0]["total"]
        for table in TABLES
    }


def verify_counts(expected, references, embedded):
    reference_counts = {
        table: references[table].count_documents({})
        for table in TABLES
    }

    embedded_counts = {
        table: embedded[table].count_documents({})
        for table in EMBEDDED_COLLECTIONS
    }

    embedded_counts["stocks"] = embedded.produits.count_documents(
        {"stock": {"$type": "object"}}
    )

    embedded_counts["paiements"] = (
        embedded.commandes.count_documents(
            {"paiement": {"$type": "object"}}
        )
    )

    result = list(embedded.commandes.aggregate([
        {
            "$group": {
                "_id": None,
                "total": {
                    "$sum": {"$size": "$lignes_commande"}
                }
            }
        }
    ]))

    embedded_counts["lignes_commande"] = (
        result[0]["total"] if result else 0
    )

    print("\n=== VERIFICATION DES COMPTAGES ===")

    print(
        f"{'Table':20} {'MySQL':>12} "
        f"{'References':>12} {'Imbrique':>12} {'Etat':>8}"
    )

    print("-" * 70)

    valid = True

    for table in TABLES:
        ok = (
            expected[table]
            == reference_counts[table]
            == embedded_counts[table]
        )

        valid = valid and ok

        print(
            f"{table:20} "
            f"{expected[table]:>12,} "
            f"{reference_counts[table]:>12,} "
            f"{embedded_counts[table]:>12,} "
            f"{'OK' if ok else 'ERREUR':>8}"
        )

    return valid


# Programme principal
def build_parser():
    parser = argparse.ArgumentParser(
        description="Migration des donnees MySQL vers les deux modeles MongoDB."
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Nombre de documents lus et inseres par lot (defaut : 1000)."
    )

    parser.add_argument(
        "--replace",
        action="store_true",
        help=(
            "Autorise la suppression des donnees existantes dans MongoDB "
            "avant migration (demande confirmation interactive sauf avec --yes)."
        )
    )

    parser.add_argument(
        "--yes",
        action="store_true",
        help=(
            "Mode non interactif : confirme automatiquement la suppression "
            "des anciennes donnees. Doit obligatoirement etre combine avec --replace."
        )
    )

    parser.add_argument(
        "--mysql-database",
        default=None,
        help="Base MySQL source (defaut : MYSQL_DATABASE dans .env)."
    )

    parser.add_argument(
        "--db-references",
        default=None,
        help="Base MongoDB references cible (defaut : MONGO_DB_REFERENCES dans .env)."
    )

    parser.add_argument(
        "--db-embedded",
        default=None,
        help="Base MongoDB imbriquee cible (defaut : MONGO_DB_EMBEDDED dans .env)."
    )

    parser.add_argument(
        "--metrics-json",
        default=None,
        help="Chemin JSON optionnel pour enregistrer les durees par etape et comptages."
    )

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.batch_size <= 0:
        parser.error("La taille du lot doit etre positive.")

    if args.yes and not args.replace:
        parser.error("--yes doit etre utilise avec --replace.")

    mongo_config = get_mongo_config()
    mysql_cfg = get_mysql_config(database=args.mysql_database)
    ref_db_name = args.db_references or mongo_config.db_references
    emb_db_name = args.db_embedded or mongo_config.db_embedded
    if ref_db_name == emb_db_name:
        parser.error("--db-references et --db-embedded doivent designer deux bases distinctes.")

    connection = None
    mongo = None

    try:
        connection = mysql.connector.connect(**mysql_cfg)

        print(f"Connexion MySQL reussie ({mysql_cfg['database']}).")

        mongo = MongoClient(
            mongo_config.uri, serverSelectionTimeoutMS=5000
        )

        mongo.admin.command("ping")

        print("Connexion MongoDB reussie.")

        references = mongo[ref_db_name]
        embedded = mongo[emb_db_name]

        if not set(TABLES).issubset(
            references.list_collection_names()
        ):
            raise RuntimeError(
                "Schema reference incomplet. "
                "Executer mongodb/schema_references.py"
            )

        if not set(EMBEDDED_COLLECTIONS).issubset(
            embedded.list_collection_names()
        ):
            raise RuntimeError(
                "Schema imbrique incomplet. "
                "Executer mongodb/schema_embedded.py"
            )

        connection.start_transaction(
            consistent_snapshot=True,
            isolation_level="REPEATABLE READ",
            readonly=True
        )

        expected = source_counts(connection)

        if expected["commandes"] == 0:
            raise RuntimeError("Aucune commande dans MySQL.")

        print("\n=== DONNEES SOURCE MYSQL ===")

        for table, count in expected.items():
            print(f"{table:20} : {count:,}")

        existing_data = (
            any(
                references[table].find_one({}, {"_id": 1})
                is not None
                for table in TABLES
            )
            or any(
                embedded[table].find_one({}, {"_id": 1})
                is not None
                for table in EMBEDDED_COLLECTIONS
            )
        )

        if existing_data:
            if not args.replace:
                raise RuntimeError(
                    "Les bases MongoDB contiennent des donnees. "
                    "Utiliser --replace pour les remplacer."
                )

            print("\nATTENTION : remplacement des donnees MongoDB.")

            if args.yes:
                print(
                    "Mode non interactif actif (--replace --yes) : "
                    "remplacement des anciennes donnees confirme."
                )
            else:
                confirmation = input(
                    "Confirmer la suppression des anciennes donnees (OUI) : "
                )

                if confirmation.strip() != "OUI":
                    print("Migration annulee.")
                    return

            for table in TABLES:
                references[table].delete_many({})

            for table in EMBEDDED_COLLECTIONS:
                embedded[table].delete_many({})

            print("Anciennes donnees supprimees.")

        t_ref_start = time.perf_counter_ns()
        migrate_references(
            connection, references, args.batch_size
        )
        ref_duration_s = (time.perf_counter_ns() - t_ref_start) / 1e9

        t_emb_start = time.perf_counter_ns()
        migrate_embedded(
            connection, embedded, args.batch_size
        )
        emb_duration_s = (time.perf_counter_ns() - t_emb_start) / 1e9

        t_verify_start = time.perf_counter_ns()
        if not verify_counts(expected, references, embedded):
            raise RuntimeError("Les comptages ne correspondent pas.")
        verify_duration_s = (time.perf_counter_ns() - t_verify_start) / 1e9

        connection.commit()

        if args.metrics_json:
            metrics_path = Path(args.metrics_json)
            metrics_path.parent.mkdir(parents=True, exist_ok=True)
            metrics_path.write_text(
                json.dumps(
                    {
                        "mysql_database": mysql_cfg["database"],
                        "db_references": ref_db_name,
                        "db_embedded": emb_db_name,
                        "batch_size": args.batch_size,
                        "source_counts": expected,
                        "durations_seconds": {
                            "references_migration": round(ref_duration_s, 6),
                            "embedded_migration": round(emb_duration_s, 6),
                            "preliminary_count_verification": round(verify_duration_s, 6),
                        },
                        "status": "SUCCESS",
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            print(f"Metriques enregistrees : {metrics_path}")

        print("\nMIGRATION TERMINEE AVEC SUCCES")
        print("Comptages preliminaires conformes.")

    except Exception as error:
        print(f"\nERREUR : {error}")
        raise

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
