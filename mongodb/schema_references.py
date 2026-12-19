
import argparse
import sys
from pathlib import Path
from pymongo import MongoClient


# ==========================================
# 1. Configuration de la connexion MongoDB
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_db_references, get_mongo_uri


# ==========================================
# 2. Types de données communs
# ==========================================

ID_TYPE = {
    "bsonType": ["int", "long"],
    "minimum": 1
}

INTEGER_TYPE = {
    "bsonType": ["int", "long"]
}

STRING_TYPE = {
    "bsonType": "string"
}

DATE_TYPE = {
    "bsonType": "date"
}

DECIMAL_TYPE = {
    "bsonType": "decimal"
}


# ==========================================
# 3. Définition des huit collections
# ==========================================

SCHEMAS = {

    # --------------------------------------
    # Collection 1 : clients
    # --------------------------------------

    "clients": {
        "bsonType": "object",

        "required": [
            "_id",
            "nom",
            "email",
            "ville",
            "region",
            "date_inscription",
            "statut"
        ],

        "properties": {
            "_id": ID_TYPE,

            "nom": {
                "bsonType": "string",
                "maxLength": 80
            },

            "email": {
                "bsonType": "string",
                "maxLength": 150
            },

            "ville": {
                "bsonType": "string",
                "maxLength": 80
            },

            "region": {
                "bsonType": "string",
                "maxLength": 80
            },

            "date_inscription": DATE_TYPE,

            "statut": {
                "enum": ["ACTIF", "INACTIF"]
            }
        }
    },

    # --------------------------------------
    # Collection 2 : categories
    # --------------------------------------

    "categories": {
        "bsonType": "object",

        "required": [
            "_id",
            "libelle"
        ],

        "properties": {
            "_id": ID_TYPE,

            "libelle": {
                "bsonType": "string",
                "maxLength": 100
            }
        }
    },

    # --------------------------------------
    # Collection 3 : produits
    # --------------------------------------

    "produits": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_categorie",
            "nom",
            "prix",
            "actif"
        ],

        "properties": {
            "_id": ID_TYPE,

            "id_categorie": ID_TYPE,

            "nom": {
                "bsonType": "string",
                "maxLength": 150
            },

            "prix": DECIMAL_TYPE,

            "actif": {
                "bsonType": "bool"
            }
        }
    },

    # --------------------------------------
    # Collection 4 : stocks
    # --------------------------------------

    "stocks": {
        "bsonType": "object",

        "required": [
            "_id",
            "quantite",
            "seuil_alerte"
        ],

        "properties": {
            "_id": ID_TYPE,

            "quantite": INTEGER_TYPE,

            "seuil_alerte": INTEGER_TYPE
        }
    },

    # --------------------------------------
    # Collection 5 : commandes
    # --------------------------------------

    "commandes": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_client",
            "date_commande",
            "statut",
            "montant_total",
            "ville_livraison"
        ],

        "properties": {
            "_id": ID_TYPE,

            "id_client": ID_TYPE,

            "date_commande": DATE_TYPE,

            "statut": {
                "enum": [
                    "EN_ATTENTE",
                    "PAYEE",
                    "EXPEDIEE",
                    "LIVREE",
                    "ANNULEE"
                ]
            },

            "montant_total": DECIMAL_TYPE,

            "ville_livraison": {
                "bsonType": "string",
                "maxLength": 80
            }
        }
    },

    # --------------------------------------
    # Collection 6 : lignes_commande
    # --------------------------------------

    "lignes_commande": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_commande",
            "id_produit",
            "quantite",
            "prix_unitaire"
        ],

        "properties": {
            "_id": ID_TYPE,

            "id_commande": ID_TYPE,

            "id_produit": ID_TYPE,

            "quantite": {
                "bsonType": ["int", "long"],
                "minimum": 0,
                "maximum": 65535
            },

            "prix_unitaire": DECIMAL_TYPE
        }
    },

    # --------------------------------------
    # Collection 7 : paiements
    # --------------------------------------

    "paiements": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_commande",
            "date_paiement",
            "mode_paiement",
            "montant",
            "statut"
        ],

        "properties": {
            "_id": ID_TYPE,

            "id_commande": ID_TYPE,

            "date_paiement": DATE_TYPE,

            "mode_paiement": {
                "enum": [
                    "CARTE",
                    "VIREMENT",
                    "ESPECES",
                    "WALLET"
                ]
            },

            "montant": DECIMAL_TYPE,

            "statut": {
                "enum": [
                    "ACCEPTE",
                    "REFUSE",
                    "REMBOURSE"
                ]
            }
        }
    },

    # --------------------------------------
    # Collection 8 : audit_prix
    # --------------------------------------

    "audit_prix": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_produit",
            "ancien_prix",
            "nouveau_prix",
            "date_modification",
            "utilisateur"
        ],

        "properties": {
            "_id": ID_TYPE,

            "id_produit": ID_TYPE,

            "ancien_prix": DECIMAL_TYPE,

            "nouveau_prix": DECIMAL_TYPE,

            "date_modification": DATE_TYPE,

            "utilisateur": {
                "bsonType": "string",
                "maxLength": 150
            }
        }
    }
}


# ==========================================
# 4. Création des collections
# ==========================================

def create_schema(db_name_override=None):

    mongo_uri = get_mongo_uri()
    db_name = db_name_override or get_db_references()

    client = MongoClient(
        mongo_uri,
        serverSelectionTimeoutMS=5000
    )

    try:

        client.admin.command("ping")

        print("=" * 60)
        print("MODELE MONGODB AVEC REFERENCES")
        print("=" * 60)

        print("Connexion MongoDB reussie")

        db = client[db_name]

        print(f"Base de donnees : {db_name}")
        print("-" * 60)

        existing_collections = db.list_collection_names()

        for name, schema in SCHEMAS.items():

            validator = {
                "$jsonSchema": schema
            }

            if name not in existing_collections:

                db.create_collection(
                    name,
                    validator=validator,
                    validationLevel="strict",
                    validationAction="error"
                )

                print(f"[OK] Collection creee : {name}")

            else:

                db.command({
                    "collMod": name,
                    "validator": validator,
                    "validationLevel": "strict",
                    "validationAction": "error"
                })

                print(f"[OK] Validation actualisee : {name}")

        # Contraintes d'unicité du modèle MySQL

        db.clients.create_index(
            "email",
            unique=True,
            name="uq_clients_email"
        )

        db.categories.create_index(
            "libelle",
            unique=True,
            name="uq_categories_libelle"
        )

        db.paiements.create_index(
            "id_commande",
            unique=True,
            name="uq_paiement_commande"
        )

        print("-" * 60)
        print("[OK] Contraintes d'unicite configurees")

        print("\nCollections du modele :")

        collections = db.list_collection_names()

        for name in sorted(collections):
            print(f" - {name}")

        print(f"\nNombre de collections : {len(collections)}")

        print("=" * 60)
        print("SCHEMA AVEC REFERENCES CREE AVEC SUCCES")
        print("=" * 60)

    finally:

        client.close()


# ==========================================
# 5. Exécution principale
# ==========================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Creation du schema MongoDB references.")
    parser.add_argument("--database", default=None, help="Nom de base cible (defaut : MONGO_DB_REFERENCES).")
    args = parser.parse_args()
    create_schema(db_name_override=args.database)
