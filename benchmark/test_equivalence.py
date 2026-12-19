import sys
from pathlib import Path
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from collections import Counter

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


SQL_QUERIES = {

    1: """
        SELECT id_commande, date_commande, statut,
               montant_total, ville_livraison
        FROM commandes
        WHERE id_client = %s
        ORDER BY date_commande DESC
    """,

    2: """
        SELECT c.id_commande, c.date_commande, c.statut,
               cl.nom AS nom_client, cl.email,
               c.ville_livraison,
               p.nom AS nom_produit,
               l.quantite, l.prix_unitaire,
               l.quantite * l.prix_unitaire AS sous_total,
               pa.mode_paiement,
               pa.montant AS montant_paiement,
               pa.statut AS statut_paiement
        FROM commandes c
        JOIN clients cl
            ON c.id_client = cl.id_client
        JOIN lignes_commande l
            ON c.id_commande = l.id_commande
        JOIN produits p
            ON l.id_produit = p.id_produit
        LEFT JOIN paiements pa
            ON c.id_commande = pa.id_commande
        WHERE c.id_commande = %s
    """,

    3: """
        SELECT id_commande, id_client, date_commande,
               statut, montant_total, ville_livraison
        FROM commandes
        WHERE date_commande >= %s
          AND date_commande < %s
        ORDER BY date_commande
    """,

    4: """
        SELECT YEAR(date_paiement) AS annee,
               MONTH(date_paiement) AS mois,
               COUNT(*) AS nombre_paiements,
               SUM(montant) AS chiffre_affaires
        FROM paiements
        WHERE statut = 'ACCEPTE'
        GROUP BY YEAR(date_paiement), MONTH(date_paiement)
        ORDER BY annee, mois
    """,

    5: """
        SELECT p.id_produit,
               p.nom AS nom_produit,
               SUM(l.quantite) AS quantite_vendue,
               SUM(l.quantite * l.prix_unitaire)
                   AS chiffre_affaires
        FROM lignes_commande l
        JOIN produits p
            ON l.id_produit = p.id_produit
        GROUP BY p.id_produit, p.nom
        ORDER BY quantite_vendue DESC, p.id_produit ASC
        LIMIT 10
    """,

    6: """
        SELECT ville_livraison,
               COUNT(*) AS nombre_commandes,
               SUM(
                   CASE
                       WHEN statut IN
                           ('PAYEE', 'EXPEDIEE', 'LIVREE')
                       THEN montant_total
                       ELSE 0
                   END
               ) AS chiffre_affaires,
               AVG(
                   CASE
                       WHEN statut IN
                           ('PAYEE', 'EXPEDIEE', 'LIVREE')
                       THEN montant_total
                   END
               ) AS panier_moyen
        FROM commandes
        GROUP BY ville_livraison
        ORDER BY nombre_commandes DESC
    """,

    7: """
        SELECT pa.id_paiement, pa.id_commande,
               c.date_commande, pa.date_paiement,
               pa.mode_paiement, pa.montant, pa.statut
        FROM paiements pa
        JOIN commandes c
            ON pa.id_commande = c.id_commande
        WHERE c.id_client = %s
        ORDER BY pa.date_paiement DESC
    """,

    8: """
        SELECT p.id_produit,
               p.nom AS nom_produit,
               cat.libelle AS categorie,
               s.quantite, s.seuil_alerte
        FROM stocks s
        JOIN produits p
            ON s.id_produit = p.id_produit
        JOIN categories cat
            ON p.id_categorie = cat.id_categorie
        WHERE s.quantite <= s.seuil_alerte
        ORDER BY s.quantite ASC
    """
}


# Normalisation des types numeriques

def normalize_value(key, value):

    if isinstance(value, Decimal128):
        value = value.to_decimal()

    if key == "panier_moyen" and value is not None:
        value = Decimal(str(value)).quantize(
            Decimal("0.000001"),
            rounding=ROUND_HALF_UP
        )

    return value


# Comparaison de toutes les lignes, doublons compris

def normalize_rows(rows):

    return Counter(
        tuple(
            sorted(
                (key, normalize_value(key, value))
                for key, value in row.items()
            )
        )
        for row in rows
    )


def main():

    print("=" * 65)
    print("VERIFICATION DE L'EQUIVALENCE SQL / NOSQL")
    print("=" * 65)

    mongo_config = get_mongo_config()

    sql_conn = mysql.connector.connect(**MYSQL_CONFIG)

    try:

        with MongoClient(
            mongo_config.uri,
            serverSelectionTimeoutMS=5000
        ) as mongo:

            mongo.admin.command("ping")

            db_ref = mongo[mongo_config.db_references]
            db_emb = mongo[mongo_config.db_embedded]

            cursor = sql_conn.cursor(dictionary=True)

            print("Connexion MySQL : OK")
            print("Connexion MongoDB : OK")

            # Parametres communs aux trois modeles

            cursor.execute("""
                SELECT id_commande, id_client, date_commande
                FROM commandes
                ORDER BY id_commande
                LIMIT 1
            """)

            commande = cursor.fetchone()

            if commande is None:
                raise RuntimeError("Aucune commande trouvee")

            id_client = commande["id_client"]
            id_commande = commande["id_commande"]

            date_debut = commande["date_commande"]
            date_fin = date_debut + timedelta(days=30)

            params = {
                1: (id_client,),
                2: (id_commande,),
                3: (date_debut, date_fin),
                4: (),
                5: (),
                6: (),
                7: (id_client,),
                8: ()
            }

            print(f"\nClient : {id_client}")
            print(f"Commande : {id_commande}")
            print(f"Date debut : {date_debut}")
            print(f"Date fin : {date_fin}")

            success = 0

            for numero in range(1, 9):

                arguments = params[numero]

                # Execution MySQL

                cursor.execute(
                    SQL_QUERIES[numero],
                    arguments
                )

                sql_rows = cursor.fetchall()

                # Execution MongoDB reference

                ref_function = getattr(ref, f"q{numero}")

                ref_rows = ref_function(
                    db_ref,
                    *arguments
                )

                # Execution MongoDB imbrique

                emb_function = getattr(emb, f"q{numero}")

                emb_rows = emb_function(
                    db_emb,
                    *arguments
                )

                # Comparaison

                sql_normalized = normalize_rows(sql_rows)
                ref_normalized = normalize_rows(ref_rows)
                emb_normalized = normalize_rows(emb_rows)

                equal = (
                    sql_normalized == ref_normalized
                    and sql_normalized == emb_normalized
                )

                print("\n" + "-" * 65)
                print(f"Q{numero}")
                print(f"MySQL             : {len(sql_rows)}")
                print(f"MongoDB reference : {len(ref_rows)}")
                print(f"MongoDB imbrique  : {len(emb_rows)}")

                if equal:
                    success += 1
                    print("[OK] RESULTATS IDENTIQUES")

                else:
                    print("[ERREUR] RESULTATS DIFFERENTS")

                    print(
                        "MySQL vs Reference :",
                        sql_normalized == ref_normalized
                    )

                    print(
                        "MySQL vs Imbrique :",
                        sql_normalized == emb_normalized
                    )

            cursor.close()

            print("\n" + "=" * 65)
            print(f"Requetes equivalentes : {success}/8")

            if success == 8:
                print("EQUIVALENCE DES REQUETES DE LECTURE VALIDEE")
            else:
                print("DES DIFFERENCES ONT ETE DETECTEES")

            print("AUCUNE DONNEE MODIFIEE")
            print("=" * 65)

    finally:
        sql_conn.close()


if __name__ == "__main__":
    main()