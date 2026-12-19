import sys
import csv

from pathlib import Path
from datetime import datetime, timezone

import mysql.connector
from pymongo import MongoClient


# =========================================================
# CONFIGURATION
# =========================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_mongo_config
from common.mysql_config import get_mysql_config

MYSQL_CONFIG = get_mysql_config()


RESULTS_DIR = ROOT_DIR / "benchmark" / "results"

MYSQL_TABLES = [
    "clients",
    "categories",
    "produits",
    "stocks",
    "commandes",
    "lignes_commande",
    "paiements",
    "audit_prix"
]

REFERENCE_COLLECTIONS = MYSQL_TABLES

EMBEDDED_COLLECTIONS = [
    "clients",
    "categories",
    "produits",
    "commandes",
    "audit_prix"
]


# =========================================================
# OUTILS
# =========================================================

def bytes_to_mib(value):

    return round(value / (1024 ** 2), 6)


def check(condition, message):

    if not condition:
        raise RuntimeError(message)


def build_result(
    model,
    database,
    engine,
    orders,
    objects,
    data_bytes,
    index_bytes,
    logical_bytes=None
):

    total_bytes = data_bytes + index_bytes

    return {
        "model": model,
        "database": database,
        "engine": engine,
        "orders": orders,
        "tables_collections": objects,
        "logical_data_bytes": logical_bytes,
        "data_storage_bytes": data_bytes,
        "index_storage_bytes": index_bytes,
        "total_storage_bytes": total_bytes,
        "logical_data_mib": (
            bytes_to_mib(logical_bytes)
            if logical_bytes is not None
            else None
        ),
        "data_storage_mib": bytes_to_mib(data_bytes),
        "index_storage_mib": bytes_to_mib(index_bytes),
        "total_storage_mib": bytes_to_mib(total_bytes),
        "bytes_per_order": round(
            total_bytes / orders, 4
        ) if orders > 0 else None
    }


# =========================================================
# MESURE DU STOCKAGE MYSQL
# =========================================================

def measure_mysql(conn):

    print("\n" + "=" * 75)
    print("MESURE DU STOCKAGE MYSQL")
    print("=" * 75)

    cursor = conn.cursor(dictionary=True)

    try:

        database = MYSQL_CONFIG["database"]

        # Desactiver le cache des statistiques
        # pour cette session MySQL.

        cursor.execute("""
            SET SESSION information_schema_stats_expiry = 0
        """)

        # Nombre exact de commandes

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM commandes
        """)

        orders = cursor.fetchone()["total"]

        # Informations de stockage des tables

        cursor.execute("""
            SELECT
                TABLE_NAME AS table_name,
                ENGINE AS engine,
                COALESCE(DATA_LENGTH, 0) AS data_bytes,
                COALESCE(INDEX_LENGTH, 0) AS index_bytes
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s
              AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
        """, (database,))

        rows = cursor.fetchall()

        tables = {
            row["table_name"]: row
            for row in rows
        }

        check(
            set(MYSQL_TABLES).issubset(tables),
            "Certaines tables MySQL sont absentes"
        )

        data_bytes = 0
        index_bytes = 0

        print(
            f"{'Table':<22}"
            f"{'Donnees MiB':>16}"
            f"{'Index MiB':>16}"
            f"{'Total MiB':>16}"
        )

        print("-" * 75)

        for table_name in MYSQL_TABLES:

            row = tables[table_name]

            data = int(row["data_bytes"])
            indexes = int(row["index_bytes"])

            data_bytes += data
            index_bytes += indexes

            print(
                f"{table_name:<22}"
                f"{bytes_to_mib(data):>16.4f}"
                f"{bytes_to_mib(indexes):>16.4f}"
                f"{bytes_to_mib(data + indexes):>16.4f}"
            )

        engines = sorted({
            tables[name]["engine"]
            for name in MYSQL_TABLES
        })

        print("-" * 75)

        print(
            f"{'TOTAL':<22}"
            f"{bytes_to_mib(data_bytes):>16.4f}"
            f"{bytes_to_mib(index_bytes):>16.4f}"
            f"{bytes_to_mib(data_bytes + index_bytes):>16.4f}"
        )

        return build_result(
            model="mysql",
            database=database,
            engine="+".join(engines),
            orders=orders,
            objects=len(MYSQL_TABLES),
            data_bytes=data_bytes,
            index_bytes=index_bytes
        )

    finally:

        cursor.close()


# =========================================================
# MESURE DU STOCKAGE MONGODB
# =========================================================

def measure_mongodb(
    db,
    model,
    collections,
    engine
):

    print("\n" + "=" * 75)
    print(f"MESURE DU STOCKAGE MONGODB : {model.upper()}")
    print("=" * 75)

    existing = set(db.list_collection_names())

    check(
        set(collections).issubset(existing),
        f"Collections manquantes dans {db.name}"
    )

    orders = db.commandes.count_documents({})

    logical_bytes = 0
    data_bytes = 0
    index_bytes = 0

    print(
        f"{'Collection':<22}"
        f"{'Donnees MiB':>16}"
        f"{'Index MiB':>16}"
        f"{'Total MiB':>16}"
    )

    print("-" * 75)

    for collection_name in collections:

        stats = db.command(
            "collStats",
            collection_name,
            scale=1
        )

        logical = int(stats.get("size", 0))

        data = int(stats["storageSize"])

        indexes = int(stats["totalIndexSize"])

        logical_bytes += logical
        data_bytes += data
        index_bytes += indexes

        print(
            f"{collection_name:<22}"
            f"{bytes_to_mib(data):>16.4f}"
            f"{bytes_to_mib(indexes):>16.4f}"
            f"{bytes_to_mib(data + indexes):>16.4f}"
        )

    print("-" * 75)

    print(
        f"{'TOTAL':<22}"
        f"{bytes_to_mib(data_bytes):>16.4f}"
        f"{bytes_to_mib(index_bytes):>16.4f}"
        f"{bytes_to_mib(data_bytes + index_bytes):>16.4f}"
    )

    print(
        f"Taille logique BSON : "
        f"{bytes_to_mib(logical_bytes):.4f} MiB"
    )

    return build_result(
        model=model,
        database=db.name,
        engine=engine,
        orders=orders,
        objects=len(collections),
        data_bytes=data_bytes,
        index_bytes=index_bytes,
        logical_bytes=logical_bytes
    )


# =========================================================
# VERIFICATION DES INDEX MONGODB
# =========================================================

def verify_mongodb_indexes(db_ref, db_emb):

    from mongodb.indexes import (
        INDEXES_REFERENCES,
        INDEXES_EMBEDDED
    )

    for db, indexes in [
        (db_ref, INDEXES_REFERENCES),
        (db_emb, INDEXES_EMBEDDED)
    ]:

        for collection, keys, name in indexes:

            existing = db[collection].index_information()

            check(
                name in existing,
                f"Index de performance absent : "
                f"{db.name}.{name}"
            )

        print(
            f"[OK] {db.name} : "
            f"{len(indexes)} index de performance presents"
        )


# =========================================================
# COMPARAISON DES TROIS MODELES
# =========================================================

def compare_storage(results):

    mysql_result = next(
        row for row in results
        if row["model"] == "mysql"
    )

    mysql_total = mysql_result["total_storage_bytes"]

    check(
        mysql_total > 0,
        "Taille MySQL invalide"
    )

    for row in results:

        total = row["total_storage_bytes"]

        ratio = total / mysql_total

        gain = (
            (mysql_total - total)
            / mysql_total
        ) * 100

        row["ratio_vs_mysql"] = round(ratio, 6)

        row["storage_gain_vs_mysql_percent"] = round(
            gain, 4
        )

    return results


# =========================================================
# AFFICHAGE DE LA SYNTHESE
# =========================================================

def print_summary(results):

    print("\n" + "=" * 85)
    print("COMPARAISON GLOBALE DU STOCKAGE")
    print("=" * 85)

    print(
        f"{'Modele':<20}"
        f"{'Commandes':>12}"
        f"{'Donnees MiB':>15}"
        f"{'Index MiB':>13}"
        f"{'Total MiB':>13}"
        f"{'Gain %':>12}"
    )

    print("-" * 85)

    for row in results:

        print(
            f"{row['model']:<20}"
            f"{row['orders']:>12,}"
            f"{row['data_storage_mib']:>15.4f}"
            f"{row['index_storage_mib']:>13.4f}"
            f"{row['total_storage_mib']:>13.4f}"
            f"{row['storage_gain_vs_mysql_percent']:>12.2f}"
        )

    print("-" * 85)

    best = min(
        results,
        key=lambda row: row["total_storage_bytes"]
    )

    print(
        f"\nModele avec le plus petit stockage mesure : "
        f"{best['model']}"
    )

    print(
        f"Taille totale : "
        f"{best['total_storage_mib']:.4f} MiB"
    )


# =========================================================
# EXPORTATION CSV
# =========================================================

def export_results(results):

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = RESULTS_DIR / "storage_comparison.csv"

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(results[0].keys())
        )

        writer.writeheader()

        writer.writerows(results)

    print("\n[OK] Exportation CSV reussie")

    print(f"Fichier : {path}")

    print(f"Nombre de lignes : {len(results)}")


# =========================================================
# PROGRAMME PRINCIPAL
# =========================================================

def main():

    print("=" * 75)
    print("BENCHMARK DU STOCKAGE SQL / NOSQL")
    print("=" * 75)

    mongo_config = get_mongo_config()

    conn = mysql.connector.connect(**MYSQL_CONFIG)

    try:

        with MongoClient(
            mongo_config.uri,
            serverSelectionTimeoutMS=5000
        ) as mongo:

            mongo.admin.command("ping")

            print("Connexion MySQL : OK")
            print("Connexion MongoDB : OK")

            db_ref = mongo[mongo_config.db_references]
            db_emb = mongo[mongo_config.db_embedded]

            check(
                db_ref.name != db_emb.name,
                "Les deux bases MongoDB sont identiques"
            )

            print("\nVERIFICATION DES INDEX MONGODB")

            verify_mongodb_indexes(
                db_ref,
                db_emb
            )

            server_status = mongo.admin.command(
                "serverStatus"
            )

            engine = server_status[
                "storageEngine"
            ]["name"]

            mysql_result = measure_mysql(conn)

            reference_result = measure_mongodb(
                db_ref,
                "mongodb_references",
                REFERENCE_COLLECTIONS,
                engine
            )

            embedded_result = measure_mongodb(
                db_emb,
                "mongodb_embedded",
                EMBEDDED_COLLECTIONS,
                engine
            )

            results = [
                mysql_result,
                reference_result,
                embedded_result
            ]

            # Verification du volume commun

            orders = mysql_result["orders"]

            check(
                orders > 0,
                "Aucune commande trouvee"
            )

            check(
                all(
                    row["orders"] == orders
                    for row in results
                ),
                "Nombre de commandes different"
            )

            print(
                "\n[OK] Meme nombre de commandes "
                "dans les trois modeles"
            )

            results = compare_storage(results)

            measured_at = datetime.now(
                timezone.utc
            ).isoformat()

            for row in results:

                row["measured_at_utc"] = measured_at

                row["index_scenario"] = (
                    "mongodb_performance_indexes_present"
                    if row["model"] != "mysql"
                    else "mysql_current_indexes"
                )

            print_summary(results)

            export_results(results)

            print("\n" + "=" * 75)
            print("BENCHMARK DU STOCKAGE TERMINE AVEC SUCCES")
            print("=" * 75)

            print(f"Commandes comparees : {orders:,}")
            print("Modeles compares    : 3")
            print("Fichier CSV cree    : 1")
            print("Aucune donnee modifiee")

    finally:

        conn.close()

        print("Connexions fermees")


if __name__ == "__main__":

    main()
