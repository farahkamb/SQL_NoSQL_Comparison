
import sys
import csv
import math
import time
import argparse
import statistics

from pathlib import Path
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from pymongo import MongoClient
from bson.decimal128 import Decimal128


# =========================================================
# CONFIGURATION
# =========================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mongodb.config import get_mongo_config

from mongodb import queries_references as ref
from mongodb import queries_embedded as emb

from mongodb.indexes import (
    INDEXES_REFERENCES,
    INDEXES_EMBEDDED
)


RESULTS_DIR = ROOT_DIR / "benchmark" / "results"

WARMUP = 3
REPETITIONS = 20

QUERY_NAMES = {
    1: "Commandes d'un client",
    2: "Details d'une commande",
    3: "Commandes par periode",
    4: "Chiffre affaires mensuel",
    5: "Top 10 produits",
    6: "Statistiques par ville",
    7: "Paiements d'un client",
    8: "Stocks en alerte",
    9: "Modification statut commande",
    10: "Modification prix et audit"
}


# =========================================================
# OUTILS
# =========================================================

def check(condition, message):

    if not condition:
        raise RuntimeError(message)


def to_decimal(value):

    if isinstance(value, Decimal128):
        return value.to_decimal()

    return Decimal(str(value))


def percentile_95(values):

    values = sorted(values)

    position = math.ceil(0.95 * len(values)) - 1

    return values[position]


# =========================================================
# GESTION DES INDEX DE PERFORMANCE
# =========================================================

def create_performance_indexes(db, indexes):

    for collection, keys, name in indexes:

        db[collection].create_index(
            keys,
            name=name
        )


def drop_performance_indexes(db, indexes):

    for collection, keys, name in indexes:

        existing = db[collection].index_information()

        if name in existing:

            db[collection].drop_index(name)


def verify_performance_indexes(db, indexes, expected):

    for collection, keys, name in indexes:

        existing = db[collection].index_information()

        present = name in existing

        check(
            present == expected,
            f"Etat incorrect de l'index {name}"
        )


def configure_indexes(models, enabled):

    for model in models:

        db = model["db"]
        indexes = model["indexes"]

        if enabled:

            create_performance_indexes(db, indexes)

        else:

            drop_performance_indexes(db, indexes)

        verify_performance_indexes(
            db,
            indexes,
            enabled
        )

        print(
            f"[OK] {model['name']} : "
            f"{'avec' if enabled else 'sans'} "
            "index de performance"
        )


# =========================================================
# PARAMETRES COMMUNS
# =========================================================

def get_parameters(db_ref, db_emb):

    commande = db_ref.commandes.find_one(
        sort=[("_id", 1)]
    )

    produit = db_ref.produits.find_one(
        sort=[("_id", 1)]
    )

    check(
        commande is not None,
        "Aucune commande trouvee"
    )

    check(
        produit is not None,
        "Aucun produit trouve"
    )

    id_commande = commande["_id"]
    id_client = commande["id_client"]
    id_produit = produit["_id"]

    date_debut = commande["date_commande"]

    date_fin = date_debut + timedelta(days=30)

    ancien_statut = commande["statut"]

    nouveau_statut = (
        "LIVREE"
        if ancien_statut != "LIVREE"
        else "PAYEE"
    )

    ancien_prix = to_decimal(produit["prix"])

    nouveau_prix = ancien_prix + Decimal("10.00")

    if nouveau_prix > Decimal("99999999.99"):

        nouveau_prix = ancien_prix - Decimal("10.00")

    # Verification des donnees initiales

    commande_emb = db_emb.commandes.find_one(
        {"_id": id_commande}
    )

    produit_emb = db_emb.produits.find_one(
        {"_id": id_produit}
    )

    check(
        commande_emb is not None
        and commande_emb["statut"] == ancien_statut,
        "Statuts initiaux differents"
    )

    check(
        produit_emb is not None
        and to_decimal(produit_emb["prix"]) == ancien_prix,
        "Prix initiaux differents"
    )

    return {
        "id_client": id_client,
        "id_commande": id_commande,
        "id_produit": id_produit,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "ancien_statut": ancien_statut,
        "nouveau_statut": nouveau_statut,
        "ancien_prix": ancien_prix,
        "nouveau_prix": nouveau_prix
    }


def get_query_arguments(numero, params):

    arguments = {
        1: (params["id_client"],),
        2: (params["id_commande"],),
        3: (
            params["date_debut"],
            params["date_fin"]
        ),
        4: (),
        5: (),
        6: (),
        7: (params["id_client"],),
        8: ()
    }

    return arguments[numero]


# =========================================================
# EXECUTION DES REQUETES DE LECTURE
# =========================================================

def execute_read(db, module, numero, params):

    function = getattr(module, f"q{numero}")

    arguments = get_query_arguments(
        numero,
        params
    )

    start = time.perf_counter_ns()

    result = function(db, *arguments)

    # Materialisation complete des resultats

    if not isinstance(result, list):

        result = list(result)

    end = time.perf_counter_ns()

    duration_ms = (end - start) / 1_000_000

    return duration_ms, len(result)


# =========================================================
# Q9 - MODIFICATION DU STATUT
# =========================================================

def execute_q9(db, module, params):

    id_commande = params["id_commande"]

    ancien_statut = params["ancien_statut"]
    nouveau_statut = params["nouveau_statut"]

    filtre = {"_id": id_commande}

    document = db.commandes.find_one(filtre)

    check(
        document is not None
        and document["statut"] == ancien_statut,
        "Etat initial incorrect avant Q9"
    )

    try:

        # Debut du chronometrage

        start = time.perf_counter_ns()

        result = module.q9(
            db,
            id_commande,
            nouveau_statut
        )

        end = time.perf_counter_ns()

        # Fin du chronometrage

        check(
            result["modified"] == 1,
            "Q9 : aucune modification"
        )

        check(
            db.commandes.find_one(filtre)["statut"]
            == nouveau_statut,
            "Q9 : nouveau statut incorrect"
        )

        duration_ms = (end - start) / 1_000_000

    finally:

        # Restauration hors chronometrage

        db.commandes.update_one(
            filtre,
            {
                "$set": {
                    "statut": ancien_statut
                }
            }
        )

        check(
            db.commandes.find_one(filtre)["statut"]
            == ancien_statut,
            "Q9 : restauration impossible"
        )

    return duration_ms, 1


# =========================================================
# Q10 - MODIFICATION DU PRIX ET AUDIT
# =========================================================

def execute_q10(db, module, params):

    id_produit = params["id_produit"]

    ancien_prix = params["ancien_prix"]
    nouveau_prix = params["nouveau_prix"]

    utilisateur = "BENCHMARK_" + uuid4().hex

    filtre = {"_id": id_produit}

    filtre_audit = {
        "id_produit": id_produit,
        "utilisateur": utilisateur
    }

    document = db.produits.find_one(filtre)

    check(
        document is not None
        and to_decimal(document["prix"]) == ancien_prix,
        "Etat initial incorrect avant Q10"
    )

    try:

        # Debut du chronometrage

        start = time.perf_counter_ns()

        result = module.q10(
            db,
            id_produit,
            nouveau_prix,
            utilisateur
        )

        end = time.perf_counter_ns()

        # Fin du chronometrage

        check(
            result["modified"] == 1,
            "Q10 : modification impossible"
        )

        check(
            to_decimal(
                db.produits.find_one(filtre)["prix"]
            ) == nouveau_prix,
            "Q10 : prix incorrect"
        )

        audits = list(
            db.audit_prix.find(filtre_audit)
        )

        check(
            len(audits) == 1,
            "Q10 : nombre d'audits incorrect"
        )

        audit = audits[0]

        check(
            to_decimal(audit["ancien_prix"])
            == ancien_prix
            and to_decimal(audit["nouveau_prix"])
            == nouveau_prix,
            "Q10 : contenu audit incorrect"
        )

        duration_ms = (end - start) / 1_000_000

    finally:

        # Restauration transactionnelle
        # hors chronometrage

        with db.client.start_session() as session:

            with session.start_transaction():

                db.produits.update_one(
                    filtre,
                    {
                        "$set": {
                            "prix": Decimal128(ancien_prix)
                        }
                    },
                    session=session
                )

                db.audit_prix.delete_many(
                    filtre_audit,
                    session=session
                )

        check(
            to_decimal(
                db.produits.find_one(filtre)["prix"]
            ) == ancien_prix,
            "Q10 : prix non restaure"
        )

        check(
            db.audit_prix.count_documents(
                filtre_audit
            ) == 0,
            "Q10 : audit non supprime"
        )

    return duration_ms, 1


# =========================================================
# EXECUTION GENERIQUE
# =========================================================

def execute_query(db, module, numero, params):

    if numero <= 8:

        return execute_read(
            db,
            module,
            numero,
            params
        )

    if numero == 9:

        return execute_q9(
            db,
            module,
            params
        )

    if numero == 10:

        return execute_q10(
            db,
            module,
            params
        )

    raise ValueError("Numero de requete invalide")


# =========================================================
# BENCHMARK D'UNE REQUETE
# =========================================================

def benchmark_query(
    model,
    scenario,
    numero,
    params,
    warmup,
    repetitions,
    order_count,
    run_id
):

    db = model["db"]
    module = model["module"]

    # Echauffement non enregistre

    for _ in range(warmup):

        execute_query(
            db,
            module,
            numero,
            params
        )

    durations = []
    raw_results = []

    # Executions mesurees

    for repetition in range(1, repetitions + 1):

        duration_ms, result_count = execute_query(
            db,
            module,
            numero,
            params
        )

        durations.append(duration_ms)

        raw_results.append({
            "run_id": run_id,
            "orders": order_count,
            "model": model["name"],
            "scenario": scenario,
            "query": f"Q{numero}",
            "description": QUERY_NAMES[numero],
            "repetition": repetition,
            "duration_ms": round(duration_ms, 6),
            "result_count": result_count
        })

    summary = {
        "run_id": run_id,
        "orders": order_count,
        "model": model["name"],
        "scenario": scenario,
        "query": f"Q{numero}",
        "description": QUERY_NAMES[numero],
        "warmup": warmup,
        "repetitions": repetitions,
        "mean_ms": round(
            statistics.mean(durations), 6
        ),
        "median_ms": round(
            statistics.median(durations), 6
        ),
        "min_ms": round(min(durations), 6),
        "max_ms": round(max(durations), 6),
        "std_ms": round(
            statistics.stdev(durations)
            if len(durations) > 1
            else 0,
            6
        ),
        "p95_ms": round(
            percentile_95(durations), 6
        )
    }

    print(
        f"[OK] Q{numero:<2} | "
        f"{QUERY_NAMES[numero]:<32} | "
        f"Moyenne : {summary['mean_ms']:>10.3f} ms"
    )

    return raw_results, summary


# =========================================================
# COMPARAISON AVEC / SANS INDEX
# =========================================================

def compare_indexes(summaries):

    comparison = []

    for model in ["references", "embedded"]:

        for numero in range(1, 11):

            query = f"Q{numero}"

            without_index = next(
                row for row in summaries
                if row["model"] == model
                and row["query"] == query
                and row["scenario"] == "sans_index"
            )

            with_index = next(
                row for row in summaries
                if row["model"] == model
                and row["query"] == query
                and row["scenario"] == "avec_index"
            )

            before = without_index["mean_ms"]
            after = with_index["mean_ms"]

            speedup = (
                before / after
                if after > 0
                else None
            )

            gain = (
                (before - after) / before * 100
                if before > 0
                else None
            )

            comparison.append({
                "run_id": without_index["run_id"],
                "orders": without_index["orders"],
                "model": model,
                "query": query,
                "description": QUERY_NAMES[numero],
                "without_index_ms": before,
                "with_index_ms": after,
                "speedup": (
                    round(speedup, 6)
                    if speedup is not None
                    else None
                ),
                "gain_percent": (
                    round(gain, 4)
                    if gain is not None
                    else None
                )
            })

    return comparison


# =========================================================
# EXPORTATION CSV
# =========================================================

def export_csv(filename, rows):

    check(
        len(rows) > 0,
        "Aucune donnee a exporter"
    )

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = RESULTS_DIR / filename

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()

        writer.writerows(rows)

    print(
        f"[OK] {filename} : "
        f"{len(rows)} lignes de donnees"
    )


# =========================================================
# VERIFICATION FINALE
# =========================================================

def verify_final_state(models, params, initial_counts):

    for model in models:

        db = model["db"]

        commande = db.commandes.find_one({
            "_id": params["id_commande"]
        })

        produit = db.produits.find_one({
            "_id": params["id_produit"]
        })

        check(
            commande["statut"] == params["ancien_statut"],
            f"Statut final incorrect : {db.name}"
        )

        check(
            to_decimal(produit["prix"])
            == params["ancien_prix"],
            f"Prix final incorrect : {db.name}"
        )

        for collection, count in initial_counts[
            model["name"]
        ].items():

            check(
                db[collection].count_documents({}) == count,
                f"Comptage final incorrect : "
                f"{db.name}.{collection}"
            )

        print(
            f"[OK] {model['name']} : "
            "etat initial conserve"
        )


# =========================================================
# PROGRAMME PRINCIPAL
# =========================================================

def main():

    parser = argparse.ArgumentParser(
        description="Benchmark MongoDB"
    )

    parser.add_argument(
        "--warmup",
        type=int,
        default=WARMUP
    )

    parser.add_argument(
        "--repetitions",
        type=int,
        default=REPETITIONS
    )

    args = parser.parse_args()

    if args.warmup < 0 or args.repetitions < 1:

        parser.error(
            "warmup >= 0 et repetitions >= 1"
        )

    run_id = uuid4().hex

    all_raw_results = []
    all_summaries = []

    print("=" * 70)
    print("BENCHMARK DES PERFORMANCES MONGODB")
    print("=" * 70)

    mongo_config = get_mongo_config()

    with MongoClient(
        mongo_config.uri,
        serverSelectionTimeoutMS=5000
    ) as mongo:

        mongo.admin.command("ping")

        print("Connexion MongoDB reussie")

        db_ref = mongo[mongo_config.db_references]
        db_emb = mongo[mongo_config.db_embedded]

        models = [
            {
                "name": "references",
                "db": db_ref,
                "module": ref,
                "indexes": INDEXES_REFERENCES
            },
            {
                "name": "embedded",
                "db": db_emb,
                "module": emb,
                "indexes": INDEXES_EMBEDDED
            }
        ]

        params = get_parameters(
            db_ref,
            db_emb
        )

        order_count = db_ref.commandes.count_documents({})

        check(
            db_emb.commandes.count_documents({})
            == order_count,
            "Nombre de commandes different"
        )

        initial_counts = {}

        for model in models:

            db = model["db"]

            initial_counts[model["name"]] = {
                collection: db[collection].count_documents({})
                for collection in db.list_collection_names()
            }

        print("\nPARAMETRES EXPERIMENTAUX")
        print("-" * 70)

        print(f"Commandes     : {order_count:,}")
        print(f"Client        : {params['id_client']}")
        print(f"Commande      : {params['id_commande']}")
        print(f"Produit       : {params['id_produit']}")
        print(f"Date debut    : {params['date_debut']}")
        print(f"Date fin      : {params['date_fin']}")
        print(f"Echauffement  : {args.warmup}")
        print(f"Repetitions   : {args.repetitions}")

        total_measurements = (
            10 * 2 * 2 * args.repetitions
        )

        print(f"Mesures       : {total_measurements}")

        benchmark_start = time.perf_counter()

        try:

            for scenario, enabled in [
                ("sans_index", False),
                ("avec_index", True)
            ]:

                print("\n" + "=" * 70)
                print(f"SCENARIO : {scenario.upper()}")
                print("=" * 70)

                configure_indexes(
                    models,
                    enabled
                )

                for model in models:

                    print("\n" + "-" * 70)

                    print(
                        f"MODELE : "
                        f"{model['name'].upper()}"
                    )

                    print("-" * 70)

                    for numero in range(1, 11):

                        raw, summary = benchmark_query(
                            model,
                            scenario,
                            numero,
                            params,
                            args.warmup,
                            args.repetitions,
                            order_count,
                            run_id
                        )

                        all_raw_results.extend(raw)

                        all_summaries.append(summary)

        finally:

            # Toujours tenter de remettre les index
            # de performance a la fin du benchmark.

            print("\nRESTAURATION DES INDEX")

            configure_indexes(
                models,
                True
            )

        # Verification de l'etat des bases

        print("\n" + "=" * 70)
        print("VERIFICATION FINALE DES DONNEES")
        print("=" * 70)

        verify_final_state(
            models,
            params,
            initial_counts
        )

        check(
            len(all_raw_results) == total_measurements,
            "Nombre de mesures incorrect"
        )

        check(
            len(all_summaries) == 40,
            "Nombre de syntheses incorrect"
        )

        comparison = compare_indexes(
            all_summaries
        )

        print("\n" + "=" * 70)
        print("EXPORTATION DES RESULTATS")
        print("=" * 70)

        export_csv(
            "mongodb_raw_results.csv",
            all_raw_results
        )

        export_csv(
            "mongodb_summary.csv",
            all_summaries
        )

        export_csv(
            "mongodb_index_comparison.csv",
            comparison
        )

        elapsed = (
            time.perf_counter() - benchmark_start
        )

        print("\n" + "=" * 70)
        print("BENCHMARK TERMINE AVEC SUCCES")
        print("=" * 70)

        print(f"Commandes          : {order_count:,}")

        print(
            f"Mesures realisees  : "
            f"{len(all_raw_results)}"
        )

        print(
            f"Syntheses          : "
            f"{len(all_summaries)}"
        )

        print(
            f"Comparaisons       : "
            f"{len(comparison)}"
        )

        print(f"Duree totale       : {elapsed:.2f} s")

        print("Donnees initiales conservees")

        print("Index de performance restaures")

        print(f"Resultats : {RESULTS_DIR}")

        print("=" * 70)


if __name__ == "__main__":

    main()
