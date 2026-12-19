import sys
from pathlib import Path
from decimal import Decimal
from uuid import uuid4

import mysql.connector
from pymongo import MongoClient
from bson.decimal128 import Decimal128

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_mongo_config
from common.mysql_config import get_mysql_config

MYSQL_CONFIG = get_mysql_config()

from mongodb import queries_references as ref
from mongodb import queries_embedded as emb


# ---------------------------------------------------------
# OUTILS DE VERIFICATION
# ---------------------------------------------------------

def check(condition, message):
    if not condition:
        raise AssertionError(message)


def to_decimal(value):
    if isinstance(value, Decimal128):
        return value.to_decimal()

    return Decimal(str(value))


# ---------------------------------------------------------
# Q9 - MODIFICATION DU STATUT D'UNE COMMANDE
# ---------------------------------------------------------

def test_q9(conn, cursor, db_ref, db_emb):

    print("\n" + "=" * 65)
    print("Q9 - MODIFICATION DU STATUT")
    print("=" * 65)

    cursor.execute("""
        SELECT id_commande, statut
        FROM commandes
        ORDER BY id_commande
        LIMIT 1
    """)

    commande = cursor.fetchone()

    check(
        commande is not None,
        "Aucune commande trouvee"
    )

    id_commande = commande["id_commande"]
    ancien_statut = commande["statut"]

    nouveau_statut = (
        "LIVREE"
        if ancien_statut != "LIVREE"
        else "PAYEE"
    )

    filtre = {"_id": id_commande}

    # Verification de l'etat initial

    for db in [db_ref, db_emb]:

        document = db.commandes.find_one(filtre)

        check(
            document is not None
            and document["statut"] == ancien_statut,
            f"Etat initial different : {db.name}"
        )

    conn.commit()

    print(f"Commande       : {id_commande}")
    print(f"Ancien statut  : {ancien_statut}")
    print(f"Nouveau statut : {nouveau_statut}")

    try:

        # MySQL

        cursor.execute("""
            UPDATE commandes
            SET statut = %s
            WHERE id_commande = %s
        """, (nouveau_statut, id_commande))

        check(
            cursor.rowcount == 1,
            "Echec modification MySQL"
        )

        conn.commit()

        # MongoDB reference

        result_ref = ref.q9(
            db_ref,
            id_commande,
            nouveau_statut
        )

        check(
            result_ref["modified"] == 1,
            "Echec modification reference"
        )

        # MongoDB imbrique

        result_emb = emb.q9(
            db_emb,
            id_commande,
            nouveau_statut
        )

        check(
            result_emb["modified"] == 1,
            "Echec modification imbrique"
        )

        # Verification des resultats

        cursor.execute("""
            SELECT statut
            FROM commandes
            WHERE id_commande = %s
        """, (id_commande,))

        statut_sql = cursor.fetchone()["statut"]

        statut_ref = db_ref.commandes.find_one(
            filtre
        )["statut"]

        statut_emb = db_emb.commandes.find_one(
            filtre
        )["statut"]

        print(f"\nMySQL             : {statut_sql}")
        print(f"MongoDB reference : {statut_ref}")
        print(f"MongoDB imbrique  : {statut_emb}")

        check(
            statut_sql == statut_ref
            == statut_emb == nouveau_statut,
            "Les statuts sont differents"
        )

        print("[OK] Q9 - RESULTATS IDENTIQUES")

    finally:

        # Restauration MySQL

        conn.rollback()

        cursor.execute("""
            UPDATE commandes
            SET statut = %s
            WHERE id_commande = %s
        """, (ancien_statut, id_commande))

        conn.commit()

        # Restauration MongoDB

        for db in [db_ref, db_emb]:

            db.commandes.update_one(
                filtre,
                {"$set": {"statut": ancien_statut}}
            )

    # Verification de la restauration

    cursor.execute("""
        SELECT statut
        FROM commandes
        WHERE id_commande = %s
    """, (id_commande,))

    check(
        cursor.fetchone()["statut"] == ancien_statut,
        "Restauration MySQL incorrecte"
    )

    for db in [db_ref, db_emb]:

        check(
            db.commandes.find_one(filtre)["statut"]
            == ancien_statut,
            f"Restauration incorrecte : {db.name}"
        )

    conn.commit()

    print("[OK] Q9 - DONNEES INITIALES RESTAUREES")


# ---------------------------------------------------------
# Q10 - MODIFICATION DU PRIX AVEC TRANSACTION
# ---------------------------------------------------------

def test_q10(conn, cursor, db_ref, db_emb):

    print("\n" + "=" * 65)
    print("Q10 - MODIFICATION DU PRIX ET AUDIT")
    print("=" * 65)

    cursor.execute("""
        SELECT id_produit, prix
        FROM produits
        ORDER BY id_produit
        LIMIT 1
    """)

    produit = cursor.fetchone()

    check(
        produit is not None,
        "Aucun produit trouve"
    )

    id_produit = produit["id_produit"]
    ancien_prix = to_decimal(produit["prix"])

    nouveau_prix = ancien_prix + Decimal("10.00")

    # Respect de DECIMAL(10,2)

    if nouveau_prix > Decimal("99999999.99"):
        nouveau_prix = ancien_prix - Decimal("10.00")

    ancien_prix_bson = Decimal128(ancien_prix)

    filtre = {"_id": id_produit}

    # Identifiant unique pour isoler les audits du test

    utilisateur = "TEST_Q10_" + uuid4().hex

    filtre_audit = {
        "id_produit": id_produit,
        "utilisateur": utilisateur
    }

    # Verification de l'etat initial

    for db in [db_ref, db_emb]:

        document = db.produits.find_one(filtre)

        check(
            document is not None
            and to_decimal(document["prix"]) == ancien_prix,
            f"Prix initial different : {db.name}"
        )

    conn.commit()

    print(f"Produit       : {id_produit}")
    print(f"Ancien prix   : {ancien_prix}")
    print(f"Nouveau prix  : {nouveau_prix}")

    try:

        # -------------------------------------------------
        # Transaction MySQL
        # -------------------------------------------------

        conn.start_transaction()

        cursor.execute("""
            SELECT prix
            FROM produits
            WHERE id_produit = %s
            FOR UPDATE
        """, (id_produit,))

        prix_verrouille = cursor.fetchone()["prix"]

        check(
            to_decimal(prix_verrouille) == ancien_prix,
            "Le prix initial a change"
        )

        cursor.execute("""
            UPDATE produits
            SET prix = %s
            WHERE id_produit = %s
        """, (nouveau_prix, id_produit))

        check(
            cursor.rowcount == 1,
            "Echec modification du prix MySQL"
        )

        cursor.execute("""
            INSERT INTO audit_prix (
                id_produit,
                ancien_prix,
                nouveau_prix,
                date_modification,
                utilisateur
            )
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP, %s)
        """, (
            id_produit,
            ancien_prix,
            nouveau_prix,
            utilisateur
        ))

        conn.commit()

        print("[OK] Transaction MySQL validee")

        # -------------------------------------------------
        # Transaction MongoDB reference
        # -------------------------------------------------

        result_ref = ref.q10(
            db_ref,
            id_produit,
            nouveau_prix,
            utilisateur
        )

        check(
            result_ref["modified"] == 1,
            "Echec transaction reference"
        )

        print("[OK] Transaction MongoDB reference validee")

        # -------------------------------------------------
        # Transaction MongoDB imbrique
        # -------------------------------------------------

        result_emb = emb.q10(
            db_emb,
            id_produit,
            nouveau_prix,
            utilisateur
        )

        check(
            result_emb["modified"] == 1,
            "Echec transaction imbrique"
        )

        print("[OK] Transaction MongoDB imbrique validee")

        # -------------------------------------------------
        # Verification des prix
        # -------------------------------------------------

        cursor.execute("""
            SELECT prix
            FROM produits
            WHERE id_produit = %s
        """, (id_produit,))

        prix_sql = to_decimal(
            cursor.fetchone()["prix"]
        )

        prix_ref = to_decimal(
            db_ref.produits.find_one(filtre)["prix"]
        )

        prix_emb = to_decimal(
            db_emb.produits.find_one(filtre)["prix"]
        )

        print("\nVerification des prix :")
        print(f"MySQL             : {prix_sql}")
        print(f"MongoDB reference : {prix_ref}")
        print(f"MongoDB imbrique  : {prix_emb}")

        check(
            prix_sql == prix_ref
            == prix_emb == nouveau_prix,
            "Les prix sont differents"
        )

        # -------------------------------------------------
        # Verification des audits
        # -------------------------------------------------

        cursor.execute("""
            SELECT id_produit, ancien_prix,
                   nouveau_prix, utilisateur,
                   date_modification
            FROM audit_prix
            WHERE id_produit = %s
              AND utilisateur = %s
        """, (id_produit, utilisateur))

        audits_sql = cursor.fetchall()

        audits_ref = list(
            db_ref.audit_prix.find(filtre_audit)
        )

        audits_emb = list(
            db_emb.audit_prix.find(filtre_audit)
        )

        print("\nNombre d'audits crees :")
        print(f"MySQL             : {len(audits_sql)}")
        print(f"MongoDB reference : {len(audits_ref)}")
        print(f"MongoDB imbrique  : {len(audits_emb)}")

        for audits in [
            audits_sql,
            audits_ref,
            audits_emb
        ]:

            check(
                len(audits) == 1,
                "Nombre d'audits incorrect"
            )

            audit = audits[0]

            check(
                audit["id_produit"] == id_produit
                and to_decimal(audit["ancien_prix"])
                    == ancien_prix
                and to_decimal(audit["nouveau_prix"])
                    == nouveau_prix
                and audit["utilisateur"] == utilisateur
                and audit["date_modification"] is not None,
                "Contenu de l'audit incorrect"
            )

        print("[OK] Q10 - RESULTATS IDENTIQUES")
        print("[OK] HISTORIQUES D'AUDIT COHERENTS")

    finally:

        # -------------------------------------------------
        # Restauration MySQL
        # -------------------------------------------------

        conn.rollback()

        conn.start_transaction()

        try:

            cursor.execute("""
                UPDATE produits
                SET prix = %s
                WHERE id_produit = %s
            """, (ancien_prix, id_produit))

            cursor.execute("""
                DELETE FROM audit_prix
                WHERE id_produit = %s
                  AND utilisateur = %s
            """, (id_produit, utilisateur))

            conn.commit()

        except Exception:

            conn.rollback()
            raise

        # -------------------------------------------------
        # Restauration MongoDB
        # -------------------------------------------------

        for db in [db_ref, db_emb]:

            with db.client.start_session() as session:

                with session.start_transaction():

                    db.produits.update_one(
                        filtre,
                        {
                            "$set": {
                                "prix": ancien_prix_bson
                            }
                        },
                        session=session
                    )

                    db.audit_prix.delete_many(
                        filtre_audit,
                        session=session
                    )

    # -----------------------------------------------------
    # Verification finale de la restauration
    # -----------------------------------------------------

    cursor.execute("""
        SELECT prix
        FROM produits
        WHERE id_produit = %s
    """, (id_produit,))

    check(
        to_decimal(cursor.fetchone()["prix"])
        == ancien_prix,
        "Prix MySQL non restaure"
    )

    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM audit_prix
        WHERE id_produit = %s
          AND utilisateur = %s
    """, (id_produit, utilisateur))

    check(
        cursor.fetchone()["total"] == 0,
        "Audit MySQL non supprime"
    )

    for db in [db_ref, db_emb]:

        check(
            to_decimal(
                db.produits.find_one(filtre)["prix"]
            ) == ancien_prix,
            f"Prix non restaure : {db.name}"
        )

        check(
            db.audit_prix.count_documents(
                filtre_audit
            ) == 0,
            f"Audit non supprime : {db.name}"
        )

    conn.commit()

    print("[OK] Q10 - PRIX INITIAUX RESTAURES")
    print("[OK] AUDITS DE TEST SUPPRIMES")


# ---------------------------------------------------------
# PROGRAMME PRINCIPAL
# ---------------------------------------------------------

def main():

    print("=" * 65)
    print("TEST DES REQUETES DE MODIFICATION SQL / NOSQL")
    print("=" * 65)

    mongo_config = get_mongo_config()

    conn = mysql.connector.connect(**MYSQL_CONFIG)

    cursor = None

    try:

        with MongoClient(
            mongo_config.uri,
            serverSelectionTimeoutMS=5000
        ) as mongo:

            mongo.admin.command("ping")

            db_ref = mongo[mongo_config.db_references]
            db_emb = mongo[mongo_config.db_embedded]

            cursor = conn.cursor(dictionary=True)

            print("Connexion MySQL : OK")
            print("Connexion MongoDB : OK")

            test_q9(
                conn,
                cursor,
                db_ref,
                db_emb
            )

            test_q10(
                conn,
                cursor,
                db_ref,
                db_emb
            )

            print("\n" + "=" * 65)
            print("REQUETES DE MODIFICATION VALIDEES : 2/2")
            print("EQUIVALENCE Q9 ET Q10 VALIDEE")
            print("DONNEES INITIALES RESTAUREES")
            print("=" * 65)

    finally:

        if cursor is not None:
            cursor.close()

        conn.close()

        print("Connexions fermees")


if __name__ == "__main__":
    main()