"""Implémentation des 10 opérations pour le modèle avec références."""

import os
from pathlib import Path
from pprint import pprint
from dotenv import load_dotenv
from pymongo import MongoClient


# ==========================================
# 1. Configuration
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017"
)

DB_NAME = os.getenv(
    "MONGO_DB_REFERENCES",
    "ecommerce_references"
)


# ==========================================
# Q1 - Rechercher un client par ID
# ==========================================

def q1(db, id_client):
    return db.clients.find_one({
        "_id": id_client
    })


# ==========================================
# Q2 - Commandes d'un client
# ==========================================

def q2(db, id_client):
    return list(
        db.commandes.find({
            "id_client": id_client
        }).sort([
            ("date_commande", -1),
            ("_id", 1)
        ])
    )


# ==========================================
# Q3 - Details complets d'une commande
# ==========================================

def q3(db, id_commande):
    return list(db.commandes.aggregate([
        {
            "$match": {
                "_id": id_commande
            }
        },
        {
            "$lookup": {
                "from": "clients",
                "localField": "id_client",
                "foreignField": "_id",
                "as": "client"
            }
        },
        {
            "$lookup": {
                "from": "lignes_commande",
                "localField": "_id",
                "foreignField": "id_commande",
                "pipeline": [
                    {
                        "$lookup": {
                            "from": "produits",
                            "localField": "id_produit",
                            "foreignField": "_id",
                            "as": "produit"
                        }
                    },
                    {
                        "$unwind": "$produit"
                    },
                    {
                        "$project": {
                            "_id": 0,
                            "id_ligne": "$_id",
                            "id_produit": 1,
                            "id_categorie":
                                "$produit.id_categorie",
                            "nom_produit": "$produit.nom",
                            "quantite": 1,
                            "prix_unitaire": 1
                        }
                    },
                    {
                        "$sort": {"id_ligne": 1}
                    }
                ],
                "as": "lignes_commande"
            }
        },
        {
            "$lookup": {
                "from": "paiements",
                "localField": "_id",
                "foreignField": "id_commande",
                "as": "paiement"
            }
        },
        {
            "$set": {
                "client": {
                    "$arrayElemAt": ["$client", 0]
                },
                "paiement": {
                    "$ifNull": [
                        {"$arrayElemAt": ["$paiement", 0]},
                        None
                    ]
                }
            }
        },
        {
            "$set": {
                "client.id_client": "$client._id"
            }
        },
        {
            "$set": {
                "paiement": {
                    "$cond": [
                        {"$ne": ["$paiement", None]},
                        {
                            "id_paiement": "$paiement._id",
                            "date_paiement":
                                "$paiement.date_paiement",
                            "mode_paiement":
                                "$paiement.mode_paiement",
                            "montant": "$paiement.montant",
                            "statut": "$paiement.statut"
                        },
                        None
                    ]
                }
            }
        },
        {
            "$unset": [
                "id_client",
                "client._id"
            ]
        }
    ]))


# ==========================================
# Q4 - Clients ayant achete un produit
# ==========================================

def q4(db, id_produit):
    return list(db.lignes_commande.aggregate([
        {
            "$match": {
                "id_produit": id_produit
            }
        },
        {
            "$lookup": {
                "from": "commandes",
                "localField": "id_commande",
                "foreignField": "_id",
                "as": "commande"
            }
        },
        {
            "$unwind": "$commande"
        },
        {
            "$match": {
                "commande.statut": {
                    "$in": [
                        "PAYEE",
                        "EXPEDIEE",
                        "LIVREE"
                    ]
                }
            }
        },
        {
            "$group": {
                "_id": "$commande.id_client"
            }
        },
        {
            "$lookup": {
                "from": "clients",
                "localField": "_id",
                "foreignField": "_id",
                "as": "client"
            }
        },
        {
            "$unwind": "$client"
        },
        {
            "$project": {
                "_id": 0,
                "id_client": "$client._id",
                "nom": "$client.nom",
                "email": "$client.email"
            }
        },
        {
            "$sort": {"id_client": 1}
        }
    ]))


# ==========================================
# Q5 - Chiffre d'affaires encaisse
# ==========================================

def q5(db):
    return list(db.paiements.aggregate([
        {
            "$match": {
                "statut": "ACCEPTE"
            }
        },
        {
            "$group": {
                "_id": None,
                "chiffre_affaires": {
                    "$sum": "$montant"
                }
            }
        },
        {
            "$project": {"_id": 0}
        }
    ]))


# ==========================================
# Q6 - Chiffre d'affaires mensuel
# ==========================================

def q6(db):
    return list(db.paiements.aggregate([
        {
            "$match": {
                "statut": "ACCEPTE"
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {
                        "format": "%Y-%m",
                        "date": "$date_paiement"
                    }
                },
                "chiffre_affaires": {
                    "$sum": "$montant"
                }
            }
        },
        {
            "$project": {
                "_id": 0,
                "mois": "$_id",
                "chiffre_affaires": 1
            }
        },
        {
            "$sort": {"mois": 1}
        }
    ]))


# ==========================================
# Q7 - Top 10 des produits les plus vendus
# ==========================================

def q7(db):
    return list(db.lignes_commande.aggregate([
        {
            "$lookup": {
                "from": "commandes",
                "localField": "id_commande",
                "foreignField": "_id",
                "as": "commande"
            }
        },
        {
            "$unwind": "$commande"
        },
        {
            "$match": {
                "commande.statut": {
                    "$in": [
                        "PAYEE",
                        "EXPEDIEE",
                        "LIVREE"
                    ]
                }
            }
        },
        {
            "$group": {
                "_id": "$id_produit",
                "quantite_vendue": {
                    "$sum": "$quantite"
                }
            }
        },
        {
            "$sort": {
                "quantite_vendue": -1,
                "_id": 1
            }
        },
        {
            "$limit": 10
        },
        {
            "$lookup": {
                "from": "produits",
                "localField": "_id",
                "foreignField": "_id",
                "as": "produit"
            }
        },
        {
            "$unwind": "$produit"
        },
        {
            "$project": {
                "_id": 0,
                "id_produit": "$_id",
                "nom": "$produit.nom",
                "quantite_vendue": 1
            }
        }
    ]))


# ==========================================
# Q8 - Top 10 des meilleurs clients
# ==========================================

def q8(db):
    return list(db.paiements.aggregate([
        {
            "$match": {
                "statut": "ACCEPTE"
            }
        },
        {
            "$lookup": {
                "from": "commandes",
                "localField": "id_commande",
                "foreignField": "_id",
                "as": "commande"
            }
        },
        {
            "$unwind": "$commande"
        },
        {
            "$group": {
                "_id": "$commande.id_client",
                "total_depense": {
                    "$sum": "$montant"
                }
            }
        },
        {
            "$sort": {
                "total_depense": -1,
                "_id": 1
            }
        },
        {
            "$limit": 10
        },
        {
            "$lookup": {
                "from": "clients",
                "localField": "_id",
                "foreignField": "_id",
                "as": "client"
            }
        },
        {
            "$unwind": "$client"
        },
        {
            "$project": {
                "_id": 0,
                "id_client": "$_id",
                "nom": "$client.nom",
                "total_depense": 1
            }
        }
    ]))


# ==========================================
# Q9 - Modifier le statut d'une commande
# ==========================================

def q9(db, id_commande, nouveau_statut):
    result = db.commandes.update_one(
        {"_id": id_commande},
        {"$set": {"statut": nouveau_statut}}
    )

    return {
        "matched": result.matched_count,
        "modified": result.modified_count
    }


# ==========================================
# Q10 - Modifier la ville d'un client
# ==========================================

def q10(db, id_client, nouvelle_ville):
    result = db.clients.update_one(
        {"_id": id_client},
        {"$set": {"ville": nouvelle_ville}}
    )

    return {
        "matched": result.matched_count,
        "modified": result.modified_count
    }


# ==========================================
# 2. Affichage des resultats
# ==========================================

def afficher(titre, resultat):
    print("\n" + "=" * 60)
    print(titre)
    print("=" * 60)
    pprint(resultat, sort_dicts=False)


# ==========================================
# 3. Execution des dix requetes
# ==========================================

def main():

    with MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    ) as client:

        client.admin.command("ping")

        db = client[DB_NAME]

        print("Connexion MongoDB reussie")
        print(f"Base : {DB_NAME}")

        # Verification des donnees de test

        client_test = db.clients.find_one({
            "_id": 1,
            "email": "sara@example.com"
        })

        commande_test = db.commandes.find_one({
            "_id": 3,
            "id_client": 1
        })

        if not client_test or not commande_test:
            raise RuntimeError(
                "Donnees de la tache 4 introuvables."
            )

        # Requetes de lecture et d'agregation

        afficher("Q1 - Recherche client", q1(db, 1))

        afficher("Q2 - Commandes du client", q2(db, 1))

        afficher("Q3 - Details commande", q3(db, 1))

        afficher("Q4 - Clients par produit", q4(db, 1))

        afficher("Q5 - Chiffre d'affaires", q5(db))

        afficher("Q6 - Chiffre d'affaires mensuel", q6(db))

        afficher("Q7 - Top 10 produits", q7(db))

        afficher("Q8 - Top 10 clients", q8(db))

        # Sauvegarde des valeurs initiales

        ancien_statut = commande_test["statut"]
        ancienne_ville = client_test["ville"]

        # Requetes de mise a jour

        try:

            afficher(
                "Q9 - Modification du statut",
                q9(db, 3, "ANNULEE")
            )

            afficher(
                "Verification Q9",
                db.commandes.find_one(
                    {"_id": 3},
                    {"statut": 1}
                )
            )

            afficher(
                "Q10 - Modification de la ville",
                q10(db, 1, "Tanger")
            )

            afficher(
                "Verification Q10",
                db.clients.find_one(
                    {"_id": 1},
                    {"ville": 1}
                )
            )

        finally:

            # Restauration des donnees initiales

            q9(db, 3, ancien_statut)
            q10(db, 1, ancienne_ville)

        print("\n" + "=" * 60)
        print("LES 10 REQUETES ONT ETE EXECUTEES")
        print("DONNEES INITIALES RESTAUREES")
        print("=" * 60)


if __name__ == "__main__":
    main()
