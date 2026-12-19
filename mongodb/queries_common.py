from bson.decimal128 import Decimal128
from decimal import Decimal
from datetime import datetime, timezone
from bson import ObjectId


def q9(db, id_commande, nouveau_statut):
    result = db.commandes.update_one(
        {"_id": id_commande},
        {"$set": {"statut": nouveau_statut}}
    )

    return {
        "matched": result.matched_count,
        "modified": result.modified_count
    }


def q10(db, id_produit, nouveau_prix, utilisateur):

    nouveau_prix = Decimal128(
        Decimal(str(nouveau_prix)).quantize(Decimal("0.01"))
    )

    def transaction(session):

        produit = db.produits.find_one(
            {"_id": id_produit},
            session=session
        )

        if produit is None:
            raise ValueError("Produit introuvable")

        ancien_prix = produit["prix"]

        if ancien_prix == nouveau_prix:
            raise ValueError("Le prix doit etre different")

        result = db.produits.update_one(
            {"_id": id_produit},
            {"$set": {"prix": nouveau_prix}},
            session=session
        )

        if result.modified_count != 1:
            raise RuntimeError("Modification impossible")

        dernier_audit = db.audit_prix.find_one(
            sort=[("_id", -1)],
            session=session
        )

        id_audit = (
            dernier_audit["_id"] + 1
            if dernier_audit else 1
        )

        db.audit_prix.insert_one(
            {
                "_id": id_audit,
                "id_produit": id_produit,
                "ancien_prix": ancien_prix,
                "nouveau_prix": nouveau_prix,
                "date_modification": datetime.now(timezone.utc),
                "utilisateur": utilisateur
            },
            session=session
        )

        return {
            "modified": result.modified_count,
            "id_audit": id_audit,
            "ancien_prix": ancien_prix,
            "nouveau_prix": nouveau_prix
        }

    with db.client.start_session() as session:
        return session.with_transaction(transaction)