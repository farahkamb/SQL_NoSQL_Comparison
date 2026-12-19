import os
from pathlib import Path
from datetime import timedelta
from pprint import pprint
from dotenv import load_dotenv
from pymongo import MongoClient

try:
    from .queries_common import q9, q10
except ImportError:
    from queries_common import q9, q10

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URI = (
    os.getenv("MONGODB_URI")
    or os.getenv("MONGO_URI")
    or "mongodb://localhost:27017"
)

DB_NAME = os.getenv(
    "MONGO_DB_REFERENCES",
    "ecommerce_references"
)

SOLD_STATUS = ["PAYEE", "EXPEDIEE", "LIVREE"]


# Q1 - Commandes d'un client

def q1(db, id_client):
    return list(db.commandes.aggregate([
        {"$match": {"id_client": id_client}},
        {"$sort": {"date_commande": -1}},
        {"$project": {
            "_id": 0,
            "id_commande": "$_id",
            "date_commande": 1,
            "statut": 1,
            "montant_total": 1,
            "ville_livraison": 1
        }}
    ]))


# Q2 - Details complets d'une commande

def q2(db, id_commande):
    return list(db.commandes.aggregate([
        {"$match": {"_id": id_commande}},
        {"$lookup": {
            "from": "clients",
            "localField": "id_client",
            "foreignField": "_id",
            "as": "client"
        }},
        {"$unwind": "$client"},
        {"$lookup": {
            "from": "lignes_commande",
            "localField": "_id",
            "foreignField": "id_commande",
            "as": "ligne"
        }},
        {"$unwind": "$ligne"},
        {"$lookup": {
            "from": "produits",
            "localField": "ligne.id_produit",
            "foreignField": "_id",
            "as": "produit"
        }},
        {"$unwind": "$produit"},
        {"$lookup": {
            "from": "paiements",
            "localField": "_id",
            "foreignField": "id_commande",
            "as": "paiement"
        }},
        {"$unwind": {
            "path": "$paiement",
            "preserveNullAndEmptyArrays": True
        }},
        {"$project": {
            "_id": 0,
            "id_commande": "$_id",
            "date_commande": 1,
            "statut": 1,
            "nom_client": "$client.nom",
            "email": "$client.email",
            "ville_livraison": 1,
            "nom_produit": "$produit.nom",
            "quantite": "$ligne.quantite",
            "prix_unitaire": "$ligne.prix_unitaire",
            "sous_total": {
                "$multiply": [
                    "$ligne.quantite",
                    "$ligne.prix_unitaire"
                ]
            },
            "mode_paiement": {
                "$ifNull": ["$paiement.mode_paiement", None]
            },
            "montant_paiement": {
                "$ifNull": ["$paiement.montant", None]
            },
            "statut_paiement": {
                "$ifNull": ["$paiement.statut", None]
            }
        }}
    ]))


# Q3 - Commandes entre deux dates

def q3(db, date_debut, date_fin):
    return list(db.commandes.aggregate([
        {"$match": {
            "date_commande": {
                "$gte": date_debut,
                "$lt": date_fin
            }
        }},
        {"$sort": {"date_commande": 1}},
        {"$project": {
            "_id": 0,
            "id_commande": "$_id",
            "id_client": 1,
            "date_commande": 1,
            "statut": 1,
            "montant_total": 1,
            "ville_livraison": 1
        }}
    ]))


# Q4 - Chiffre d'affaires mensuel

def q4(db):
    return list(db.paiements.aggregate([
        {"$match": {"statut": "ACCEPTE"}},
        {"$group": {
            "_id": {
                "annee": {"$year": "$date_paiement"},
                "mois": {"$month": "$date_paiement"}
            },
            "nombre_paiements": {"$sum": 1},
            "chiffre_affaires": {"$sum": "$montant"}
        }},
        {"$project": {
            "_id": 0,
            "annee": "$_id.annee",
            "mois": "$_id.mois",
            "nombre_paiements": 1,
            "chiffre_affaires": 1
        }},
        {"$sort": {"annee": 1, "mois": 1}}
    ]))


# Q5 - Top 10 des produits les plus vendus

def q5(db):
    return list(db.lignes_commande.aggregate([
        {"$group": {
            "_id": "$id_produit",
            "quantite_vendue": {"$sum": "$quantite"},
            "chiffre_affaires": {
                "$sum": {
                    "$multiply": [
                        "$quantite",
                        "$prix_unitaire"
                    ]
                }
            }
        }},
        {"$lookup": {
            "from": "produits",
            "localField": "_id",
            "foreignField": "_id",
            "as": "produit"
        }},
        {"$unwind": "$produit"},
        {"$sort": {"quantite_vendue": -1, "_id": 1}},
        {"$limit": 10},
        {"$project": {
            "_id": 0,
            "id_produit": "$_id",
            "nom_produit": "$produit.nom",
            "quantite_vendue": 1,
            "chiffre_affaires": 1
        }}
    ]))


# Q6 - Commandes et chiffre d'affaires par ville

def q6(db):
    return list(db.commandes.aggregate([
        {"$group": {
            "_id": "$ville_livraison",
            "nombre_commandes": {"$sum": 1},
            "chiffre_affaires": {
                "$sum": {
                    "$cond": [
                        {"$in": ["$statut", SOLD_STATUS]},
                        "$montant_total",
                        0
                    ]
                }
            },
            "panier_moyen": {
                "$avg": {
                    "$cond": [
                        {"$in": ["$statut", SOLD_STATUS]},
                        "$montant_total",
                        None
                    ]
                }
            }
        }},
        {"$project": {
            "_id": 0,
            "ville_livraison": "$_id",
            "nombre_commandes": 1,
            "chiffre_affaires": 1,
            "panier_moyen": 1
        }},
        {"$sort": {"nombre_commandes": -1}}
    ]))


# Q7 - Historique des paiements d'un client

def q7(db, id_client):
    return list(db.commandes.aggregate([
        {"$match": {"id_client": id_client}},
        {"$lookup": {
            "from": "paiements",
            "localField": "_id",
            "foreignField": "id_commande",
            "as": "paiement"
        }},
        {"$unwind": "$paiement"},
        {"$project": {
            "_id": 0,
            "id_paiement": "$paiement._id",
            "id_commande": "$_id",
            "date_commande": 1,
            "date_paiement": "$paiement.date_paiement",
            "mode_paiement": "$paiement.mode_paiement",
            "montant": "$paiement.montant",
            "statut": "$paiement.statut"
        }},
        {"$sort": {"date_paiement": -1}}
    ]))


# Q8 - Produits en stock faible

def q8(db):
    return list(db.stocks.aggregate([
        {"$match": {
            "$expr": {
                "$lte": ["$quantite", "$seuil_alerte"]
            }
        }},
        {"$lookup": {
            "from": "produits",
            "localField": "_id",
            "foreignField": "_id",
            "as": "produit"
        }},
        {"$unwind": "$produit"},
        {"$lookup": {
            "from": "categories",
            "localField": "produit.id_categorie",
            "foreignField": "_id",
            "as": "categorie"
        }},
        {"$unwind": "$categorie"},
        {"$project": {
            "_id": 0,
            "id_produit": "$_id",
            "nom_produit": "$produit.nom",
            "categorie": "$categorie.libelle",
            "quantite": 1,
            "seuil_alerte": 1
        }},
        {"$sort": {"quantite": 1}}
    ]))


# Q9 et Q10 importees depuis queries_common.py


# Test des requetes de lecture

def main():

    with MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    ) as client:

        client.admin.command("ping")
        db = client[DB_NAME]

        print("Connexion MongoDB reussie")
        print(f"Base : {db.name}")

        commande = db.commandes.find_one()

        if commande is None:
            raise RuntimeError("Aucune commande trouvee")

        id_client = commande["id_client"]
        id_commande = commande["_id"]

        date_debut = commande["date_commande"]
        date_fin = date_debut + timedelta(days=30)

        tests = [
            ("Q1 - Commandes client", q1, (id_client,)),
            ("Q2 - Details commande", q2, (id_commande,)),
            ("Q3 - Commandes par date", q3,
             (date_debut, date_fin)),
            ("Q4 - CA mensuel", q4, ()),
            ("Q5 - Top 10 produits", q5, ()),
            ("Q6 - CA par ville", q6, ()),
            ("Q7 - Historique paiements", q7, (id_client,)),
            ("Q8 - Stock faible", q8, ())
        ]

        for titre, fonction, arguments in tests:

            resultat = fonction(db, *arguments)

            print("\n" + "=" * 60)
            print(titre)
            print(f"Nombre de resultats : {len(resultat)}")
            pprint(resultat[:3])
            print("[OK] Requete executee")

        print("\n" + "=" * 60)
        print("LES 8 REQUETES DE LECTURE SONT EXECUTEES")
        print("AUCUNE DONNEE MODIFIEE")
        print("=" * 60)


if __name__ == "__main__":
    main()