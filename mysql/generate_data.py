
import os
import sys
import random
import argparse
from pathlib import Path

from datetime import date, datetime, timedelta
from decimal import Decimal

import mysql.connector

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common.mysql_config import get_mysql_config, load_project_env  # noqa: E402


# ==================================================
# 1. CONFIGURATION
# ==================================================

load_project_env()

config = get_mysql_config()

NB_CLIENTS = 1000
NB_CATEGORIES = 20
NB_PRODUITS = 500

START_DATE = datetime(2022, 1, 1)
END_DATE = datetime(2025, 12, 31, 23, 59, 59)

CATEGORIES = [
    "Informatique", "Telephonie", "Audio", "Video",
    "Accessoires", "Gaming", "Maison", "Cuisine",
    "Mobilier", "Decoration", "Sport", "Mode",
    "Beaute", "Jardin", "Livres", "Papeterie",
    "Automobile", "Bricolage", "Enfants", "Electromenager"
]

VILLES = [
    ("Casablanca", "Casablanca-Settat"),
    ("Rabat", "Rabat-Sale-Kenitra"),
    ("Marrakech", "Marrakech-Safi"),
    ("Fes", "Fes-Meknes"),
    ("Tanger", "Tanger-Tetouan-Al Hoceima"),
    ("Agadir", "Souss-Massa"),
    ("Oujda", "Oriental"),
    ("Meknes", "Fes-Meknes"),
    ("Kenitra", "Rabat-Sale-Kenitra"),
    ("Essaouira", "Marrakech-Safi"),
]


# ==================================================
# 2. FONCTIONS UTILITAIRES
# ==================================================

def table_count(cursor, table):
    """Retourne le nombre d'enregistrements d'une table."""

    allowed_tables = {
        "clients", "categories", "produits", "stocks",
        "commandes", "lignes_commande", "paiements"
    }

    if table not in allowed_tables:
        raise ValueError(f"Table non autorisee : {table}")

    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    return cursor.fetchone()[0]


def validate_configuration():
    """Verifie les variables de connexion MySQL."""

    required = ["MYSQL_HOST", "MYSQL_USER",
                "MYSQL_PASSWORD", "MYSQL_DATABASE"]

    missing = [
        key for key in required
        if not os.getenv(key)
    ]

    if missing:
        raise ValueError(
            "Variables manquantes dans .env : "
            + ", ".join(missing)
        )


# ==================================================
# 3. INITIALISATION DES DONNEES DE REFERENCE
# ==================================================

def insert_reference_data(connection):

    cursor = connection.cursor()

    try:
        expected = {
            "clients": NB_CLIENTS,
            "categories": NB_CATEGORIES,
            "produits": NB_PRODUITS,
            "stocks": NB_PRODUITS,
        }

        current = {
            table: table_count(cursor, table)
            for table in expected
        }

        if all(
            current[table] == expected[table]
            for table in expected
        ):
            print("Les donnees de reference existent deja.")
            return

        if any(value != 0 for value in current.values()):
            raise RuntimeError(
                "Les tables de reference contiennent "
                "des donnees partielles ou inattendues."
            )

        print("\nCreation des categories...")

        cursor.executemany(
            "INSERT INTO categories (libelle) VALUES (%s)",
            [(name,) for name in CATEGORIES]
        )

        cursor.execute(
            "SELECT id_categorie FROM categories ORDER BY id_categorie"
        )
        category_ids = [row[0] for row in cursor.fetchall()]

        print("Creation des clients...")

        clients = []

        start_date = date(2022, 1, 1)
        end_date = date(2025, 12, 31)

        days_range = (end_date - start_date).days

        for i in range(1, NB_CLIENTS + 1):

            city, region = random.choice(VILLES)

            registration_date = start_date + timedelta(
                days=random.randint(0, days_range)
            )

            clients.append((
                f"Client {i:04d}",
                f"client{i:04d}@example.com",
                city,
                region,
                registration_date,
                random.choice(["ACTIF", "INACTIF"])
            ))

        cursor.executemany(
            """
            INSERT INTO clients
            (nom, email, ville, region,
             date_inscription, statut)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            clients
        )

        print("Creation des produits...")

        products = []

        for i in range(1, NB_PRODUITS + 1):

            category_id = random.choice(category_ids)

            price = Decimal(
                str(round(random.uniform(10, 5000), 2))
            )

            products.append((
                category_id,
                f"Produit {i:04d}",
                price,
                random.choice([True, True, True, False])
            ))

        cursor.executemany(
            """
            INSERT INTO produits
            (id_categorie, nom, prix, actif)
            VALUES (%s, %s, %s, %s)
            """,
            products
        )

        print("Creation des stocks...")

        cursor.execute(
            "SELECT id_produit FROM produits ORDER BY id_produit"
        )

        product_ids = [
            row[0] for row in cursor.fetchall()
        ]

        stocks = [
            (
                product_id,
                random.randint(0, 500),
                random.randint(5, 30)
            )
            for product_id in product_ids
        ]

        cursor.executemany(
            """
            INSERT INTO stocks
            (id_produit, quantite, seuil_alerte)
            VALUES (%s, %s, %s)
            """,
            stocks
        )

        connection.commit()

        print("\nDonnees de reference creees avec succes !")
        print(f"Clients     : {NB_CLIENTS:,}")
        print(f"Categories  : {NB_CATEGORIES:,}")
        print(f"Produits    : {NB_PRODUITS:,}")
        print(f"Stocks      : {NB_PRODUITS:,}")

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()


# ==================================================
# 4. GENERATION DES COMMANDES
# ==================================================

def generate_orders(connection, number_orders, batch_size):

    cursor = connection.cursor()

    try:
        # Verifier la configuration AUTO_INCREMENT
        cursor.execute("SELECT @@auto_increment_increment")
        increment = cursor.fetchone()[0]

        if increment != 1:
            raise RuntimeError(
                "auto_increment_increment doit etre egal a 1."
            )

        # Recuperer les clients
        cursor.execute(
            "SELECT id_client FROM clients ORDER BY id_client"
        )

        client_ids = [
            row[0] for row in cursor.fetchall()
        ]

        # Recuperer les produits et leurs prix
        cursor.execute(
            "SELECT id_produit, prix FROM produits"
        )

        products = cursor.fetchall()

        if not client_ids or not products:
            raise RuntimeError(
                "Les clients ou les produits sont absents."
            )

        if number_orders <= 0 or batch_size <= 0:
            raise ValueError(
                "Le nombre de commandes et la taille du lot "
                "doivent etre positifs."
            )

        # Nombre de commandes avant generation
        initial_count = table_count(cursor, "commandes")

        start_date = START_DATE
        date_range = int(
            (END_DATE - START_DATE).total_seconds()
        )

        statuses = [
            "EN_ATTENTE",
            "PAYEE",
            "EXPEDIEE",
            "LIVREE",
            "ANNULEE"
        ]

        status_weights = [10, 20, 20, 45, 5]

        payment_status = {
            "EN_ATTENTE": "REFUSE",
            "PAYEE": "ACCEPTE",
            "EXPEDIEE": "ACCEPTE",
            "LIVREE": "ACCEPTE",
            "ANNULEE": "REMBOURSE"
        }

        total_batches = (
            number_orders + batch_size - 1
        ) // batch_size

        print(
            f"\nGeneration de {number_orders:,} commandes..."
        )
        print(f"Taille d'un lot : {batch_size:,}")

        for batch_number, batch_start in enumerate(
            range(0, number_orders, batch_size),
            start=1
        ):

            current_batch_size = min(
                batch_size,
                number_orders - batch_start
            )

            orders = []
            pending_lines = []
            pending_payments = []

            # ------------------------------------------
            # Construire les commandes
            # ------------------------------------------

            for _ in range(current_batch_size):

                client_id = random.choice(client_ids)

                order_date = start_date + timedelta(
                    seconds=random.randint(0, date_range)
                )

                status = random.choices(
                    statuses,
                    weights=status_weights,
                    k=1
                )[0]

                delivery_city = random.choice(VILLES)[0]

                # Entre 1 et 5 produits par commande
                number_lines = random.randint(1, 5)

                selected_products = random.sample(
                    products,
                    number_lines
                )

                order_lines = []
                total_amount = Decimal("0.00")

                for product_id, product_price in selected_products:

                    quantity = random.randint(1, 5)

                    # Prix historique au moment de la commande
                    unit_price = Decimal(str(product_price))

                    line_total = unit_price * quantity
                    total_amount += line_total

                    order_lines.append((
                        product_id,
                        quantity,
                        unit_price
                    ))

                total_amount = total_amount.quantize(
                    Decimal("0.01")
                )

                orders.append((
                    client_id,
                    order_date,
                    status,
                    total_amount,
                    delivery_city
                ))

                pending_lines.append(order_lines)

                payment_date = order_date + timedelta(
                    minutes=random.randint(1, 1440)
                )

                pending_payments.append((
                    payment_date,
                    random.choice([
                        "CARTE",
                        "VIREMENT",
                        "ESPECES",
                        "WALLET"
                    ]),
                    total_amount,
                    payment_status[status]
                ))

            # ------------------------------------------
            # Inserer les commandes
            # ------------------------------------------

            cursor.executemany(
                """
                INSERT INTO commandes
                (id_client, date_commande, statut,
                 montant_total, ville_livraison)
                VALUES (%s, %s, %s, %s, %s)
                """,
                orders
            )

            # Recuperer le premier identifiant genere
            first_order_id = cursor.lastrowid

            if not first_order_id:
                raise RuntimeError(
                    "Impossible de recuperer le premier "
                    "identifiant des commandes."
                )

            # Verifier la plage des identifiants generes
            expected_last_id = (
                first_order_id + current_batch_size - 1
            )

            cursor.execute(
                """
                SELECT MIN(id_commande), MAX(id_commande),
                       COUNT(*)
                FROM commandes
                WHERE id_commande BETWEEN %s AND %s
                """,
                (first_order_id, expected_last_id)
            )

            min_id, max_id, generated_count = cursor.fetchone()

            if (
                min_id != first_order_id
                or max_id != expected_last_id
                or generated_count != current_batch_size
            ):
                raise RuntimeError(
                    "Les identifiants generes ne sont pas "
                    "consecutifs. Lot annule."
                )

            # ------------------------------------------
            # Construire lignes et paiements
            # ------------------------------------------

            lines_to_insert = []
            payments_to_insert = []

            for index in range(current_batch_size):

                order_id = first_order_id + index

                for product_id, quantity, unit_price in pending_lines[index]:

                    lines_to_insert.append((
                        order_id,
                        product_id,
                        quantity,
                        unit_price
                    ))

                (
                    payment_date,
                    payment_mode,
                    amount,
                    payment_state
                ) = pending_payments[index]

                payments_to_insert.append((
                    order_id,
                    payment_date,
                    payment_mode,
                    amount,
                    payment_state
                ))

            # ------------------------------------------
            # Inserer les lignes de commande
            # ------------------------------------------

            cursor.executemany(
                """
                INSERT INTO lignes_commande
                (id_commande, id_produit, quantite, prix_unitaire)
                VALUES (%s, %s, %s, %s)
                """,
                lines_to_insert
            )

            # ------------------------------------------
            # Inserer les paiements
            # ------------------------------------------

            cursor.executemany(
                """
                INSERT INTO paiements
                (id_commande, date_paiement, mode_paiement,
                 montant, statut)
                VALUES (%s, %s, %s, %s, %s)
                """,
                payments_to_insert
            )

            # Valider le lot
            connection.commit()

            inserted = batch_start + current_batch_size

            print(
                f"Lot {batch_number}/{total_batches} termine : "
                f"{inserted:,}/{number_orders:,} commandes"
            )

        # ----------------------------------------------
        # Verification finale
        # ----------------------------------------------

        final_count = table_count(cursor, "commandes")

        print("\nGeneration terminee !")
        print(f"Commandes avant   : {initial_count:,}")
        print(f"Commandes ajoutees : {number_orders:,}")
        print(f"Commandes apres   : {final_count:,}")

        if final_count != initial_count + number_orders:
            raise RuntimeError(
                "Le nombre final de commandes est incorrect."
            )

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()


# ==================================================
# 5. POINT D'ENTREE
# ==================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Generateur de donnees e-commerce MySQL"
    )

    parser.add_argument(
        "--orders",
        type=int,
        default=100000,
        help="Nombre de commandes a ajouter"
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Nombre de commandes par lot"
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Graine aleatoire"
    )

    parser.add_argument(
        "--database",
        type=str,
        default=None,
        help="Base MySQL cible (defaut : MYSQL_DATABASE dans .env)"
    )

    args = parser.parse_args()

    if args.orders <= 0 or args.batch_size <= 0:
        parser.error(
            "--orders et --batch-size doivent etre positifs."
        )

    random.seed(args.seed)

    connection = None

    try:
        validate_configuration()

        target_config = get_mysql_config(database=args.database)
        connection = mysql.connector.connect(**target_config)

        if connection.is_connected():

            print("Connexion MySQL reussie.")
            print(f"Base cible : {target_config['database']}")

            insert_reference_data(connection)

            generate_orders(
                connection,
                args.orders,
                args.batch_size
            )

    except Exception as error:
        print(f"\nErreur : {error}")
        raise

    finally:
        if connection and connection.is_connected():
            connection.close()
            print("Connexion fermee.")
