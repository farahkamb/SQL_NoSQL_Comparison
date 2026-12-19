
import os
from pathlib import Path
from datetime import datetime
from bson.decimal128 import Decimal128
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

DB_REFERENCES = os.getenv(
    "MONGO_DB_REFERENCES",
    "ecommerce_references"
)

DB_EMBEDDED = os.getenv(
    "MONGO_DB_EMBEDDED",
    "ecommerce_embedded"
)


def money(value):
    return Decimal128(str(value))


# ==========================================
# 2. Jeu de donnees commun
# ==========================================

clients = [
    {
        "_id": i,
        "nom": nom,
        "email": f"{nom.lower()}@example.com",
        "ville": ville,
        "region": region,
        "date_inscription": datetime(2026, 1, 1),
        "statut": "ACTIF"
    }
    for i, nom, ville, region in [
        (1, "Sara", "Rabat", "Rabat-Sale-Kenitra"),
        (2, "Ahmed", "Casablanca", "Casablanca-Settat"),
        (3, "Lina", "Marrakech", "Marrakech-Safi")
    ]
]


categories = [
    {"_id": 1, "libelle": "Informatique"},
    {"_id": 2, "libelle": "Mobilier"}
]


produits = [
    {
        "_id": i,
        "id_categorie": categorie,
        "nom": nom,
        "prix": money(prix),
        "actif": True
    }
    for i, categorie, nom, prix in [
        (1, 1, "Clavier", "200.00"),
        (2, 1, "Souris", "100.00"),
        (3, 1, "Ecran", "1500.00"),
        (4, 2, "Chaise", "800.00")
    ]
]


stocks = [
    {
        "_id": i,
        "quantite": quantite,
        "seuil_alerte": 10
    }
    for i, quantite in [
        (1, 100),
        (2, 150),
        (3, 50),
        (4, 30)
    ]
]


commandes = [
    {
        "_id": i,
        "id_client": client,
        "date_commande": datetime(2026, 12, jour),
        "statut": statut,
        "montant_total": money(montant),
        "ville_livraison": ville
    }
    for i, client, jour, statut, montant, ville in [
        (1, 1, 10, "LIVREE", "500.00", "Rabat"),
        (2, 2, 11, "PAYEE", "1500.00", "Casablanca"),
        (3, 1, 12, "EN_ATTENTE", "800.00", "Rabat"),
        (4, 3, 13, "LIVREE", "400.00", "Marrakech")
    ]
]


lignes_commande = [
    {
        "_id": i,
        "id_commande": commande,
        "id_produit": produit,
        "quantite": quantite,
        "prix_unitaire": money(prix)
    }
    for i, commande, produit, quantite, prix in [
        (1, 1, 1, 2, "200.00"),
        (2, 1, 2, 1, "100.00"),
        (3, 2, 3, 1, "1500.00"),
        (4, 3, 4, 1, "800.00"),
        (5, 4, 1, 1, "200.00"),
        (6, 4, 2, 2, "100.00")
    ]
]


paiements = [
    {
        "_id": i,
        "id_commande": commande,
        "date_paiement": datetime(2026, 12, jour),
        "mode_paiement": mode,
        "montant": money(montant),
        "statut": "ACCEPTE"
    }
    for i, commande, jour, mode, montant in [
        (1, 1, 10, "CARTE", "500.00"),
        (2, 2, 11, "VIREMENT", "1500.00"),
        (3, 4, 13, "ESPECES", "400.00")
    ]
]


audit_prix = [
    {
        "_id": 1,
        "id_produit": 1,
        "ancien_prix": money("180.00"),
        "nouveau_prix": money("200.00"),
        "date_modification": datetime(2026, 12, 1),
        "utilisateur": "admin"
    },
    {
        "_id": 2,
        "id_produit": 3,
        "ancien_prix": money("1400.00"),
        "nouveau_prix": money("1500.00"),
        "date_modification": datetime(2026, 12, 2),
        "utilisateur": "admin"
    }
]


DATA_REFERENCES = {
    "clients": clients,
    "categories": categories,
    "produits": produits,
    "stocks": stocks,
    "commandes": commandes,
    "lignes_commande": lignes_commande,
    "paiements": paiements,
    "audit_prix": audit_prix
}


# ==========================================
# 3. Construction du modele imbrique
# ==========================================

def build_embedded():

    clients_map = {c["_id"]: c for c in clients}
    produits_map = {p["_id"]: p for p in produits}
    stocks_map = {s["_id"]: s for s in stocks}

    paiements_map = {
        p["id_commande"]: p for p in paiements
    }

    produits_embedded = []
    commandes_embedded = []

    # Produits avec stocks imbriques

    for produit in produits:

        document = produit.copy()

        stock = stocks_map.get(produit["_id"])

        document["stock"] = (
            {
                "quantite": stock["quantite"],
                "seuil_alerte": stock["seuil_alerte"]
            }
            if stock is not None
            else None
        )

        produits_embedded.append(document)

    # Commandes avec sous-documents

    for commande in commandes:

        document = commande.copy()

        id_client = document.pop("id_client")

        client = clients_map[id_client].copy()

        client["id_client"] = client.pop("_id")

        document["client"] = client

        document["lignes_commande"] = []

        for ligne in lignes_commande:

            if ligne["id_commande"] == commande["_id"]:

                produit = produits_map[
                    ligne["id_produit"]
                ]

                document["lignes_commande"].append({
                    "id_ligne": ligne["_id"],
                    "id_produit": ligne["id_produit"],
                    "id_categorie": produit["id_categorie"],
                    "nom_produit": produit["nom"],
                    "quantite": ligne["quantite"],
                    "prix_unitaire": ligne["prix_unitaire"]
                })

        paiement = paiements_map.get(commande["_id"])

        if paiement is not None:

            paiement = paiement.copy()

            paiement["id_paiement"] = paiement.pop("_id")

            paiement.pop("id_commande")

        document["paiement"] = paiement

        commandes_embedded.append(document)

    return {
        "clients": clients,
        "categories": categories,
        "produits": produits_embedded,
        "commandes": commandes_embedded,
        "audit_prix": audit_prix
    }


# ==========================================
# 4. Verification avant insertion
# ==========================================

def check_empty(db, data):

    if set(db.list_collection_names()) != set(data):
        raise RuntimeError(
            f"Schema incorrect ou incomplet : {db.name}"
        )

    for name in data:

        if db[name].count_documents({}) != 0:

            raise RuntimeError(
                f"La collection {db.name}.{name} "
                "contient deja des donnees. "
                "Insertion annulee par securite."
            )


# ==========================================
# 5. Insertion des donnees
# ==========================================

def insert_data(db, data):

    print(f"\nBase : {db.name}")
    print("-" * 50)

    for name, documents in data.items():

        result = db[name].insert_many(documents)

        print(
            f"[OK] {name} : "
            f"{len(result.inserted_ids)} documents"
        )


# ==========================================
# 6. Verification des resultats
# ==========================================

def verify_models(ref, emb):

    print("\n" + "=" * 60)
    print("VERIFICATION DES DEUX MODELES")
    print("=" * 60)

    # Comptage des enregistrements logiques

    counts_ref = {
        name: ref[name].count_documents({})
        for name in DATA_REFERENCES
    }

    counts_emb = {
        name: emb[name].count_documents({})
        for name in [
            "clients",
            "categories",
            "produits",
            "commandes",
            "audit_prix"
        ]
    }

    counts_emb["stocks"] = emb.produits.count_documents({
        "stock": {"$type": "object"}
    })

    counts_emb["paiements"] = emb.commandes.count_documents({
        "paiement": {"$type": "object"}
    })

    counts_emb["lignes_commande"] = sum(
        len(c["lignes_commande"])
        for c in emb.commandes.find({})
    )

    for name in counts_ref:

        a = counts_ref[name]
        b = counts_emb[name]

        assert a == b, f"Difference : {name}"

        print(f"[OK] {name} : {a} = {b}")

    # Verification des montants

    total_ref = sum(
        c["montant_total"].to_decimal()
        for c in ref.commandes.find({})
    )

    total_emb = sum(
        c["montant_total"].to_decimal()
        for c in emb.commandes.find({})
    )

    assert total_ref == total_emb

    print(f"\nTotal commandes references : {total_ref}")
    print(f"Total commandes imbriquees : {total_emb}")

    # Verification des donnees inserees

    for db, expected in [
        (ref, DATA_REFERENCES),
        (emb, build_embedded())
    ]:

        for name, documents in expected.items():

            actual = list(
                db[name].find({}).sort("_id", 1)
            )

            expected_sorted = sorted(
                documents,
                key=lambda d: d["_id"]
            )

            assert actual == expected_sorted, (
                f"Difference de contenu : {db.name}.{name}"
            )

    print("\n[OK] Contenu des documents conforme")
    print("[OK] Comptages identiques")
    print("[OK] Montants identiques")

    print("=" * 60)
    print("TOUS LES TESTS AUTOMATIQUES ONT REUSSI")
    print("=" * 60)


# ==========================================
# 7. Execution principale
# ==========================================

def main():

    with MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    ) as client:

        client.admin.command("ping")

        print("Connexion MongoDB reussie")

        if DB_REFERENCES == DB_EMBEDDED:
            raise RuntimeError(
                "Les deux bases doivent etre differentes."
            )

        ref = client[DB_REFERENCES]
        emb = client[DB_EMBEDDED]

        data_embedded = build_embedded()

        # Protection des donnees existantes

        check_empty(ref, DATA_REFERENCES)
        check_empty(emb, data_embedded)

        # Insertion

        insert_data(ref, DATA_REFERENCES)
        insert_data(emb, data_embedded)

        # Verification

        verify_models(ref, emb)


if __name__ == "__main__":
    main()
