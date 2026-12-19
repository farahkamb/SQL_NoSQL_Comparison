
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

from mongodb.config import get_db_embedded, get_mongo_uri


# ==========================================
# 2. Types de donnees communs
# ==========================================

ID_TYPE = {
    "bsonType": ["int", "long"],
    "minimum": 1
}

INTEGER_TYPE = {
    "bsonType": ["int", "long"]
}

DATE_TYPE = {
    "bsonType": "date"
}

DECIMAL_TYPE = {
    "bsonType": "decimal"
}

CLIENT_STATUS = {
    "enum": ["ACTIF", "INACTIF"]
}

ORDER_STATUS = {
    "enum": [
        "EN_ATTENTE",
        "PAYEE",
        "EXPEDIEE",
        "LIVREE",
        "ANNULEE"
    ]
}

PAYMENT_STATUS = {
    "enum": [
        "ACCEPTE",
        "REFUSE",
        "REMBOURSE"
    ]
}

PAYMENT_MODE = {
    "enum": [
        "CARTE",
        "VIREMENT",
        "ESPECES",
        "WALLET"
    ]
}


# ==========================================
# 3. Definition des sous-documents
# ==========================================

# Sous-document client

CLIENT_EMBEDDED = {
    "bsonType": "object",

    "required": [
        "id_client",
        "nom",
        "email",
        "ville",
        "region",
        "date_inscription",
        "statut"
    ],

    "properties": {
        "id_client": ID_TYPE,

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

        "statut": CLIENT_STATUS
    }
}


# Sous-document stock

STOCK_EMBEDDED = {
    "bsonType": ["object", "null"],

    "required": [
        "quantite",
        "seuil_alerte"
    ],

    "properties": {
        "quantite": INTEGER_TYPE,
        "seuil_alerte": INTEGER_TYPE
    }
}


# Sous-document ligne de commande

LINE_EMBEDDED = {
    "bsonType": "object",

    "required": [
        "id_ligne",
        "id_produit",
        "id_categorie",
        "nom_produit",
        "quantite",
        "prix_unitaire"
    ],

    "properties": {
        "id_ligne": ID_TYPE,

        "id_produit": ID_TYPE,

        "id_categorie": ID_TYPE,

        "nom_produit": {
            "bsonType": "string",
            "maxLength": 150
        },

        "quantite": {
            "bsonType": ["int", "long"],
            "minimum": 0,
            "maximum": 65535
        },

        "prix_unitaire": DECIMAL_TYPE
    }
}


# Sous-document paiement

PAYMENT_EMBEDDED = {
    "bsonType": ["object", "null"],

    "required": [
        "id_paiement",
        "date_paiement",
        "mode_paiement",
        "montant",
        "statut"
    ],

    "properties": {
        "id_paiement": ID_TYPE,

        "date_paiement": DATE_TYPE,

        "mode_paiement": PAYMENT_MODE,

        "montant": DECIMAL_TYPE,

        "statut": PAYMENT_STATUS
    }
}


# ==========================================
# 4. Definition des cinq collections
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

            "statut": CLIENT_STATUS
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
    # Collection 3 : produits avec stock
    # --------------------------------------

    "produits": {
        "bsonType": "object",

        "required": [
            "_id",
            "id_categorie",
            "nom",
            "prix",
            "actif",
            "stock"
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
            },

            "stock": STOCK_EMBEDDED
        }
    },

    # --------------------------------------
    # Collection 4 : commandes imbriquees
    # --------------------------------------

    "commandes": {
        "bsonType": "object",

        "required": [
            "_id",
            "client",
            "date_commande",
            "statut",
            "montant_total",
            "ville_livraison",
            "lignes_commande",
            "paiement"
        ],

        "properties": {
            "_id": ID_TYPE,

            "client": CLIENT_EMBEDDED,

            "date_commande": DATE_TYPE,

            "statut": ORDER_STATUS,

            "montant_total": DECIMAL_TYPE,

            "ville_livraison": {
                "bsonType": "string",
                "maxLength": 80
            },

            "lignes_commande": {
                "bsonType": "array",
                "items": LINE_EMBEDDED
            },

            "paiement": PAYMENT_EMBEDDED
        }
    },

    # --------------------------------------
    # Collection 5 : audit_prix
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
# 5. Creation des collections
# ==========================================

def create_schema(db_name_override=None):

    mongo_uri = get_mongo_uri()
    db_name = db_name_override or get_db_embedded()

    client = MongoClient(
        mongo_uri,
        serverSelectionTimeoutMS=5000
    )

    try:

        client.admin.command("ping")

        print("=" * 60)
        print("MODELE MONGODB AVEC DOCUMENTS IMBRIQUES")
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

        # Contraintes d'unicite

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

        # Un identifiant de paiement ne doit pas
        # etre reutilise dans plusieurs commandes.
        # Les commandes sans paiement sont exclues.

        db.commandes.create_index(
            "paiement.id_paiement",
            unique=True,
            partialFilterExpression={
                "paiement.id_paiement": {
                    "$exists": True
                }
            },
            name="uq_paiement_id"
        )

        # Un identifiant de ligne ne doit pas
        # etre reutilise dans plusieurs commandes.

        db.commandes.create_index(
            "lignes_commande.id_ligne",
            unique=True,
            partialFilterExpression={
                "lignes_commande.id_ligne": {
                    "$exists": True
                }
            },
            name="uq_ligne_id"
        )

        print("-" * 60)
        print("[OK] Contraintes d'unicite configurees")

        print("\nCollections du modele :")

        collections = db.list_collection_names()

        for name in sorted(collections):
            print(f" - {name}")

        print(f"\nNombre de collections : {len(collections)}")

        print("=" * 60)
        print("SCHEMA IMBRIQUE CREE AVEC SUCCES")
        print("=" * 60)

    finally:

        client.close()


# ==========================================
# 6. Execution principale
# ==========================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Creation du schema MongoDB imbrique.")
    parser.add_argument("--database", default=None, help="Nom de base cible (defaut : MONGO_DB_EMBEDDED).")
    args = parser.parse_args()
    create_schema(db_name_override=args.database)
