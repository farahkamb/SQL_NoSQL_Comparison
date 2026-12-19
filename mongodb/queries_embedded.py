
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
    "MONGO_DB_EMBEDDED",
    "ecommerce_embedded"
)

SOLD_STATUS = ["PAYEE", "EXPEDIEE", "LIVREE"]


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

    return list(db.commandes.aggregate([
        {
            "$match": {
                "client.id_client": id_client
            }
        },
        {
            "$project": {
                "_id": 1,
                "id_client": "$client.id_client",
                "date_commande": 1,
                "statut": 1,
                "montant_total": 1,
                "ville_livraison": 1
            }
        },
        {
            "$sort": {
                "date_commande": -1,
                "_id": 1
            }
        }
    ]))


# ==========================================
# Q3 - Details complets d'une commande
# ==========================================

def q3(db, id_commande):

    document = db.commandes.find_one({
        "_id": id_commande
    })

    if document is None:
        return []

    document["lignes_commande"].sort(
        key=lambda ligne: ligne["id_ligne"]
    )

    return [document]


# ==========================================
# Q4 - Clients ayant achete un produit
# ==========================================

def q4(db, id_produit):

    return list(db.commandes.aggregate([
        {
            "$match": {
                "lignes_commande.id_produit": id_produit,
                "statut": {"$in": SOLD_STATUS}
            }
        },
        {
            "$group": {
                "_id": "$client.id_client",
                "nom": {"$first": "$client.nom"},
                "email": {"$first": "$client.email"}
            }
        },
        {
            "$project": {
                "_id": 0,
                "id_client": "$_id",
                "nom": 1,
                "email": 1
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

    return list(db.commandes.aggregate([
        {
            "$match": {
                "paiement.statut": "ACCEPTE"
            }
        },
        {
            "$group": {
                "_id": None,
                "chiffre_affaires": {
                    "$sum": "$paiement.montant"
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

    return list(db.commandes.aggregate([
        {
            "$match": {
                "paiement.statut": "ACCEPTE"
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {
                        "format": "%Y-%m",
                        "date": "$paiement.date_paiement"
                    }
                },
                "chiffre_affaires": {
                    "$sum": "$paiement.montant"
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

    return list(db.commandes.aggregate([
        {
            "$match": {
                "statut": {"$in": SOLD_STATUS}
            }
        },
        {
            "$unwind": "$lignes_commande"
        },
        {
            "$group": {
                "_id": "$lignes_commande.id_produit",
                "nom": {
                    "$first": "$lignes_commande.nom_produit"
                },
                "quantite_vendue": {
                    "$sum": "$lignes_commande.quantite"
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
            "$project": {
                "_id": 0,
                "id_produit": "$_id",
                "nom": 1,
                "quantite_vendue": 1
            }
        }
    ]))


# ==========================================
# Q8 - Top 10 des meilleurs clients
# ==========================================

def q8(db):

    return list(db.commandes.aggregate([
        {
            "$match": {
                "paiement.statut": "ACCEPTE"
            }
        },
        {
            "$group": {
                "_id": "$client.id_client",
                "nom": {"$first": "$client.nom"},
                "total_depense": {
                    "$sum": "$paiement.montant"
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
            "$project": {
                "_id": 0,
                "id_client": "$_id",
                "nom": 1,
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

    # Modification du client principal

    result_client = db.clients.update_one(
        {"_id": id_client},
        {"$set": {"ville": nouvelle_ville}}
    )

    # Synchronisation des copies imbriquees

    result_commandes = db.commandes.update_many(
        {"client.id_client": id_client},
        {
            "$set": {
                "client.ville": nouvelle_ville
            }
        }
    )

    return {
        "matched": result_client.matched_count,
        "modified": result_client.modified_count,
        "commandes_matched":
            result_commandes.matched_count,
        "commandes_modified":
            result_commandes.modified_count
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
            "client.id_client": 1
        })

        if not client_test or not commande_test:
            raise RuntimeError(
                "Donnees de la tache 4 introuvables."
            )

        # Lectures et agregations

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

        anciennes_commandes = list(
            db.commandes.find(
                {"client.id_client": 1},
                {"client.ville": 1}
            )
        )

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
                "Verification client",
                db.clients.find_one(
                    {"_id": 1},
                    {"ville": 1}
                )
            )

            afficher(
                "Verification copies imbriquees",
                list(db.commandes.find(
                    {"client.id_client": 1},
                    {"client.ville": 1}
                ))
            )

        finally:

            # Restauration des donnees initiales

            q9(db, 3, ancien_statut)

            db.clients.update_one(
                {"_id": 1},
                {"$set": {"ville": ancienne_ville}}
            )

            for commande in anciennes_commandes:

                db.commandes.update_one(
                    {"_id": commande["_id"]},
                    {
                        "$set": {
                            "client.ville":
                                commande["client"]["ville"]
                        }
                    }
                )

        print("\n" + "=" * 60)
        print("LES 10 REQUETES ONT ETE EXECUTEES")
        print("DONNEES INITIALES RESTAUREES")
        print("=" * 60)


if __name__ == "__main__":
    main()
