
import sys
import argparse
from pathlib import Path
from pymongo import MongoClient, ASCENDING, DESCENDING


# ==========================================
# 1. Configuration
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_mongo_config


# ==========================================
# 2. Index du modele references
# ==========================================

INDEXES_REFERENCES = [

    (
        "commandes",
        [
            ("id_client", ASCENDING),
            ("date_commande", DESCENDING),
            ("_id", ASCENDING)
        ],
        "idx_commandes_client_date"
    ),

    (
        "commandes",
        [("date_commande", ASCENDING)],
        "idx_commandes_date"
    ),

    (
        "lignes_commande",
        [("id_commande", ASCENDING)],
        "idx_lignes_commande"
    ),

    (
        "paiements",
        [
            ("statut", ASCENDING),
            ("date_paiement", ASCENDING)
        ],
        "idx_paiements_statut_date"
    )
]


# ==========================================
# 3. Index du modele imbrique
# ==========================================

INDEXES_EMBEDDED = [

    (
        "commandes",
        [
            ("client.id_client", ASCENDING),
            ("date_commande", DESCENDING),
            ("_id", ASCENDING)
        ],
        "idx_emb_client_date"
    ),

    (
        "commandes",
        [("date_commande", ASCENDING)],
        "idx_emb_date"
    ),

    (
        "commandes",
        [
            ("paiement.statut", ASCENDING),
            ("paiement.date_paiement", ASCENDING)
        ],
        "idx_emb_paiement_statut_date"
    )
]

# ==========================================
# 4. Creation des index
# ==========================================

def create_indexes(db, indexes):

    print(f"\nBase : {db.name}")
    print("-" * 60)

    for collection, fields, name in indexes:

        db[collection].create_index(
            fields,
            name=name
        )

        print(f"[OK] {collection} : {name}")

    print(
        f"Nombre d'index de performance : "
        f"{len(indexes)}"
    )


# ==========================================
# 5. Suppression des index de performance
# ==========================================

def drop_indexes(db, indexes):

    print(f"\nBase : {db.name}")
    print("-" * 60)

    for collection, fields, name in indexes:

        existing = db[collection].index_information()

        if name in existing:

            db[collection].drop_index(name)

            print(f"[OK] Index supprime : {name}")

        else:

            print(f"[INFO] Index absent : {name}")

    print("Index obligatoires conserves.")


# ==========================================
# 6. Affichage des index
# ==========================================

def show_indexes(db):

    print(f"\nBase : {db.name}")
    print("-" * 60)

    total = 0

    for collection in sorted(
        db.list_collection_names()
    ):

        print(f"\nCollection : {collection}")

        indexes = list(
            db[collection].list_indexes()
        )

        for index in indexes:

            unique = index.get("unique", False)

            print(
                f" - {index['name']} "
                f"| {dict(index['key'])} "
                f"| unique={unique}"
            )

        total += len(indexes)

    print(f"\nNombre total d'index : {total}")


# ==========================================
# 7. Execution principale
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=["create", "drop", "show"],
        nargs="?",
        default="create"
    )

    parser.add_argument(
        "--db-references",
        default=None,
        help="Base MongoDB references cible (defaut : MONGO_DB_REFERENCES)."
    )

    parser.add_argument(
        "--db-embedded",
        default=None,
        help="Base MongoDB imbriquee cible (defaut : MONGO_DB_EMBEDDED)."
    )

    args = parser.parse_args()

    mongo_config = get_mongo_config()
    ref_db_name = args.db_references or mongo_config.db_references
    emb_db_name = args.db_embedded or mongo_config.db_embedded
    if ref_db_name == emb_db_name:
        parser.error("--db-references et --db-embedded doivent designer deux bases distinctes.")

    with MongoClient(
        mongo_config.uri,
        serverSelectionTimeoutMS=5000
    ) as client:

        client.admin.command("ping")

        print("=" * 60)
        print("GESTION DES INDEX MONGODB")
        print("=" * 60)
        print("Connexion MongoDB reussie")

        ref = client[ref_db_name]
        emb = client[emb_db_name]

        models = [
            (ref, INDEXES_REFERENCES),
            (emb, INDEXES_EMBEDDED)
        ]

        # Verification des collections

        for db, indexes in models:

            existing = set(db.list_collection_names())

            required = {
                collection
                for collection, fields, name in indexes
            }

            if not required.issubset(existing):

                raise RuntimeError(
                    f"Collections manquantes : {db.name}"
                )

        # Execution de l'action demandee

        for db, indexes in models:

            if args.action == "create":

                create_indexes(db, indexes)

            elif args.action == "drop":

                drop_indexes(db, indexes)

            elif args.action == "show":

                show_indexes(db)

        print("\n" + "=" * 60)
        print("OPERATION TERMINEE AVEC SUCCES")
        print("=" * 60)


if __name__ == "__main__":
    main()
