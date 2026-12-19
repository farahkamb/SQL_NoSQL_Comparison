"""Service d'execution live et de comparaison cote a cote des 10 requetes Q1-Q10."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from app.config import ensure_repo_on_sys_path
from app.services.db_manager import (
    get_mongo_client,
    get_mysql_connection,
    resolve_dataset,
    sanitize_error_message,
    serialize_value,
)

ensure_repo_on_sys_path()

from benchmark.benchmark_mysql import QUERIES as MYSQL_QUERIES  # noqa: E402
from mongodb import queries_embedded as emb_q  # noqa: E402
from mongodb import queries_references as ref_q  # noqa: E402

ORDER_STATUSES = ("EN_ATTENTE", "PAYEE", "EXPEDIEE", "LIVREE", "ANNULEE")

QUERY_CATALOG_FULL: list[dict[str, Any]] = [
    {
        "id": "Q1",
        "name": "Commandes d'un client",
        "type": "lecture",
        "mutates_data": False,
        "description": "Liste l'historique des commandes d'un client triées par date décroissante.",
        "business_goal": "Afficher l'espace client 'Mes commandes' avec un temps de réponse immédiat.",
        "params": ["id_client"],
        "sql_code": MYSQL_QUERIES["Q1"].strip(),
        "mongo_ref_code": """db.commandes.aggregate([
  { $match: { id_client: <id_client> } },
  { $sort: { date_commande: -1 } },
  { $project: { _id: 0, id_commande: "$_id", date_commande: 1, statut: 1, montant_total: 1, ville_livraison: 1 } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $match: { "client.id_client": <id_client> } },
  { $sort: { date_commande: -1 } },
  { $project: { _id: 0, id_commande: "$_id", date_commande: 1, statut: 1, montant_total: 1, ville_livraison: 1 } }
])""",
    },
    {
        "id": "Q2",
        "name": "Détails complets d'une commande",
        "type": "jointure",
        "mutates_data": False,
        "description": "Assemble la commande, son client, ses lignes produits et son paiement.",
        "business_goal": "Générer la vue facture / suivi détaillé d'une commande.",
        "params": ["id_commande"],
        "sql_code": MYSQL_QUERIES["Q2"].strip(),
        "mongo_ref_code": """db.commandes.aggregate([
  { $match: { _id: <id_commande> } },
  { $lookup: { from: "clients", localField: "id_client", foreignField: "_id", as: "client" } },
  { $unwind: "$client" },
  { $lookup: { from: "lignes_commande", localField: "_id", foreignField: "id_commande", as: "ligne" } },
  { $unwind: "$ligne" },
  { $lookup: { from: "produits", localField: "ligne.id_produit", foreignField: "_id", as: "produit" } },
  { $unwind: "$produit" },
  { $lookup: { from: "paiements", localField: "_id", foreignField: "id_commande", as: "paiement" } },
  { $unwind: { path: "$paiement", preserveNullAndEmptyArrays: true } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $match: { _id: <id_commande> } },
  { $unwind: "$lignes_commande" },
  { $project: { _id: 0, id_commande: "$_id", date_commande: 1, statut: 1,
      nom_client: "$client.nom", email: "$client.email",
      nom_produit: "$lignes_commande.nom_produit", quantite: "$lignes_commande.quantite",
      prix_unitaire: "$lignes_commande.prix_unitaire", paiement: 1 } }
])""",
    },
    {
        "id": "Q3",
        "name": "Commandes entre deux dates",
        "type": "lecture",
        "mutates_data": False,
        "description": "Récupère toutes les commandes passées sur une plage temporelle donnée.",
        "business_goal": "Alimenter le suivi logistique et les exports périodiques.",
        "params": ["date_debut", "date_fin"],
        "sql_code": MYSQL_QUERIES["Q3"].strip(),
        "mongo_ref_code": """db.commandes.aggregate([
  { $match: { date_commande: { $gte: <date_debut>, $lt: <date_fin> } } },
  { $sort: { date_commande: 1 } },
  { $project: { _id: 0, id_commande: "$_id", id_client: 1, date_commande: 1, statut: 1, montant_total: 1, ville_livraison: 1 } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $match: { date_commande: { $gte: <date_debut>, $lt: <date_fin> } } },
  { $sort: { date_commande: 1 } },
  { $project: { _id: 0, id_commande: "$_id", id_client: "$client.id_client", date_commande: 1, statut: 1, montant_total: 1, ville_livraison: 1 } }
])""",
    },
    {
        "id": "Q4",
        "name": "Chiffre d'affaires mensuel",
        "type": "agregation",
        "mutates_data": False,
        "description": "Agrège le nombre et la somme des paiements acceptés par année et mois.",
        "business_goal": "Produire le reporting financier mensuel de la direction.",
        "params": [],
        "sql_code": MYSQL_QUERIES["Q4"].strip(),
        "mongo_ref_code": """db.paiements.aggregate([
  { $match: { statut: "ACCEPTE" } },
  { $group: {
      _id: { annee: { $year: "$date_paiement" }, mois: { $month: "$date_paiement" } },
      nombre_paiements: { $sum: 1 }, chiffre_affaires: { $sum: "$montant" }
  }},
  { $sort: { "_id.annee": 1, "_id.mois": 1 } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $match: { "paiement.statut": "ACCEPTE" } },
  { $group: {
      _id: { annee: { $year: "$paiement.date_paiement" }, mois: { $month: "$paiement.date_paiement" } },
      nombre_paiements: { $sum: 1 }, chiffre_affaires: { $sum: "$paiement.montant" }
  }},
  { $sort: { "_id.annee": 1, "_id.mois": 1 } }
])""",
    },
    {
        "id": "Q5",
        "name": "Top 10 des produits les plus vendus",
        "type": "agregation",
        "mutates_data": False,
        "description": "Classe les 10 produits par quantité vendue décroissante (tri secondaire déterministe sur id_produit).",
        "business_goal": "Identifier les best-sellers pour piloter le réapprovisionnement.",
        "params": [],
        "sql_code": MYSQL_QUERIES["Q5"].strip(),
        "mongo_ref_code": """db.lignes_commande.aggregate([
  { $group: { _id: "$id_produit", quantite_vendue: { $sum: "$quantite" },
      chiffre_affaires: { $sum: { $multiply: ["$quantite", "$prix_unitaire"] } } } },
  { $lookup: { from: "produits", localField: "_id", foreignField: "_id", as: "produit" } },
  { $unwind: "$produit" },
  { $sort: { quantite_vendue: -1, _id: 1 } },
  { $limit: 10 }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $unwind: "$lignes_commande" },
  { $group: { _id: "$lignes_commande.id_produit", nom_produit: { $first: "$lignes_commande.nom_produit" },
      quantite_vendue: { $sum: "$lignes_commande.quantite" },
      chiffre_affaires: { $sum: { $multiply: ["$lignes_commande.quantite", "$lignes_commande.prix_unitaire"] } } } },
  { $sort: { quantite_vendue: -1, _id: 1 } },
  { $limit: 10 }
])""",
    },
    {
        "id": "Q6",
        "name": "Commandes et CA par ville",
        "type": "agregation",
        "mutates_data": False,
        "description": "Calcule le volume de commandes, le CA validé (PAYEE/EXPEDIEE/LIVREE) et le panier moyen par ville.",
        "business_goal": "Analyser la performance commerciale géographique.",
        "params": [],
        "sql_code": MYSQL_QUERIES["Q6"].strip(),
        "mongo_ref_code": """db.commandes.aggregate([
  { $group: { _id: "$ville_livraison", nombre_commandes: { $sum: 1 },
      chiffre_affaires: { $sum: { $cond: [{ $in: ["$statut", ["PAYEE","EXPEDIEE","LIVREE"]] }, "$montant_total", 0] } },
      panier_moyen: { $avg: { $cond: [{ $in: ["$statut", ["PAYEE","EXPEDIEE","LIVREE"]] }, "$montant_total", null] } } } },
  { $sort: { nombre_commandes: -1 } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $group: { _id: "$ville_livraison", nombre_commandes: { $sum: 1 },
      chiffre_affaires: { $sum: { $cond: [{ $in: ["$statut", ["PAYEE","EXPEDIEE","LIVREE"]] }, "$montant_total", 0] } },
      panier_moyen: { $avg: { $cond: [{ $in: ["$statut", ["PAYEE","EXPEDIEE","LIVREE"]] }, "$montant_total", null] } } } },
  { $sort: { nombre_commandes: -1 } }
])""",
    },
    {
        "id": "Q7",
        "name": "Historique des paiements d'un client",
        "type": "jointure",
        "mutates_data": False,
        "description": "Récupère tous les paiements liés aux commandes d'un client par date décroissante.",
        "business_goal": "Permettre au support de vérifier rapidement la facturation d'un client.",
        "params": ["id_client"],
        "sql_code": MYSQL_QUERIES["Q7"].strip(),
        "mongo_ref_code": """db.commandes.aggregate([
  { $match: { id_client: <id_client> } },
  { $lookup: { from: "paiements", localField: "_id", foreignField: "id_commande", as: "paiement" } },
  { $unwind: "$paiement" },
  { $sort: { "paiement.date_paiement": -1 } }
])""",
        "mongo_emb_code": """db.commandes.aggregate([
  { $match: { "client.id_client": <id_client>, paiement: { $type: "object" } } },
  { $project: { _id: 0, id_paiement: "$paiement.id_paiement", id_commande: "$_id",
      date_commande: 1, date_paiement: "$paiement.date_paiement",
      mode_paiement: "$paiement.mode_paiement", montant: "$paiement.montant", statut: "$paiement.statut" } },
  { $sort: { date_paiement: -1 } }
])""",
    },
    {
        "id": "Q8",
        "name": "Produits en stock faible",
        "type": "jointure",
        "mutates_data": False,
        "description": "Détecte les produits dont la quantité disponible est inférieure ou égale au seuil d'alerte.",
        "business_goal": "Déclencher les alertes de réapprovisionnement par catégorie.",
        "params": [],
        "sql_code": MYSQL_QUERIES["Q8"].strip(),
        "mongo_ref_code": """db.stocks.aggregate([
  { $match: { $expr: { $lte: ["$quantite", "$seuil_alerte"] } } },
  { $lookup: { from: "produits", localField: "_id", foreignField: "_id", as: "produit" } },
  { $unwind: "$produit" },
  { $lookup: { from: "categories", localField: "produit.id_categorie", foreignField: "_id", as: "categorie" } },
  { $unwind: "$categorie" },
  { $sort: { quantite: 1 } }
])""",
        "mongo_emb_code": """db.produits.aggregate([
  { $match: { stock: { $type: "object" }, $expr: { $lte: ["$stock.quantite", "$stock.seuil_alerte"] } } },
  { $lookup: { from: "categories", localField: "id_categorie", foreignField: "_id", as: "categorie" } },
  { $unwind: "$categorie" },
  { $sort: { "stock.quantite": 1 } }
])""",
    },
    {
        "id": "Q9",
        "name": "Modification du statut d'une commande",
        "type": "mise_a_jour",
        "mutates_data": True,
        "description": "Met à jour le statut d'une commande ciblée (ex. EN_ATTENTE → EXPEDIEE).",
        "business_goal": "Tester le coût d'une écriture unitaire simple par clé primaire.",
        "params": ["id_commande", "nouveau_statut"],
        "sql_code": "UPDATE commandes\nSET statut = %s\nWHERE id_commande = %s;",
        "mongo_ref_code": """db.commandes.updateOne(
  { _id: <id_commande> },
  { $set: { statut: "<nouveau_statut>" } }
)""",
        "mongo_emb_code": """db.commandes.updateOne(
  { _id: <id_commande> },
  { $set: { statut: "<nouveau_statut>" } }
)""",
    },
    {
        "id": "Q10",
        "name": "Modification transactionnelle du prix et audit",
        "type": "mise_a_jour",
        "mutates_data": True,
        "description": "Met à jour le prix d'un produit et insère une trace dans audit_prix dans une transaction ACID (Replica Set requis côté MongoDB).",
        "business_goal": "Vérifier et mesurer les garanties transactionnelles multi-collections.",
        "params": ["id_produit", "nouveau_prix", "utilisateur"],
        "sql_code": """START TRANSACTION;
SELECT prix FROM produits WHERE id_produit = %s FOR UPDATE;
UPDATE produits SET prix = %s WHERE id_produit = %s;
INSERT INTO audit_prix (id_produit, ancien_prix, nouveau_prix, utilisateur)
VALUES (%s, %s, %s, %s);
COMMIT;""",
        "mongo_ref_code": """session.withTransaction(() => {
  const p = db.produits.findOne({ _id: <id_produit> }, { session });
  db.produits.updateOne({ _id: <id_produit> }, { $set: { prix: Decimal128(<nouveau_prix>) } }, { session });
  db.audit_prix.insertOne({ _id: nextId, id_produit: <id_produit>,
    ancien_prix: p.prix, nouveau_prix: Decimal128(<nouveau_prix>),
    date_modification: new Date(), utilisateur: "<utilisateur>" }, { session });
});""",
        "mongo_emb_code": """session.withTransaction(() => {
  const p = db.produits.findOne({ _id: <id_produit> }, { session });
  db.produits.updateOne({ _id: <id_produit> }, { $set: { prix: Decimal128(<nouveau_prix>) } }, { session });
  db.audit_prix.insertOne({ _id: nextId, id_produit: <id_produit>,
    ancien_prix: p.prix, nouveau_prix: Decimal128(<nouveau_prix>),
    date_modification: new Date(), utilisateur: "<utilisateur>" }, { session });
});""",
    },
]

QUERY_BY_ID = {q["id"]: q for q in QUERY_CATALOG_FULL}


def get_default_params(dataset: str = "10k") -> dict[str, Any]:
    ds = resolve_dataset(dataset)
    conn = get_mysql_connection(str(ds["mysql_db"]), autocommit=True)
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id_client FROM commandes
            GROUP BY id_client ORDER BY COUNT(*) DESC, id_client ASC LIMIT 1
            """
        )
        id_client = int(cur.fetchone()[0])

        cur.execute(
            """
            SELECT c.id_commande FROM commandes c
            JOIN lignes_commande l ON c.id_commande = l.id_commande
            ORDER BY c.id_commande ASC LIMIT 1
            """
        )
        id_commande = int(cur.fetchone()[0])

        cur.execute("SELECT id_produit, prix FROM produits ORDER BY id_produit ASC LIMIT 1")
        prod_row = cur.fetchone()
        id_produit = int(prod_row[0])
        current_price = float(prod_row[1])

        cur.execute("SELECT MAX(date_commande) FROM commandes")
        max_date = cur.fetchone()[0]
        date_debut = (max_date - timedelta(days=7)).strftime("%Y-%m-%d")
        date_fin = (max_date + timedelta(days=1)).strftime("%Y-%m-%d")

        return {
            "dataset": ds["key"],
            "id_client": id_client,
            "id_commande": id_commande,
            "id_produit": id_produit,
            "date_debut": date_debut,
            "date_fin": date_fin,
            "nouveau_statut": "EXPEDIEE",
            "nouveau_prix": round(current_price + 1.00, 2),
            "utilisateur": "web_lab_user",
        }
    finally:
        cur.close()
        conn.close()


def _parse_dt(raw: str) -> datetime:
    try:
        if "T" in raw or " " in raw:
            return datetime.fromisoformat(raw.replace("Z", ""))
        return datetime.fromisoformat(raw[:10])
    except ValueError as exc:
        raise ValueError(f"Format de date invalide : '{raw}' (attendu YYYY-MM-DD).") from exc


def execute_single_query(
    query_id: str,
    model: str,
    dataset: str = "10k",
    params: dict[str, Any] | None = None,
    confirm_write: bool = False,
    dry_run_rollback: bool = True,
    max_rows: int = 100,
) -> dict[str, Any]:
    qid = (query_id or "").strip().upper()
    if qid not in QUERY_BY_ID:
        raise ValueError(f"Requete invalide : '{query_id}'. Valeurs autorisees : Q1-Q10.")
    m = (model or "").strip().lower()
    if m not in ("mysql", "references", "embedded"):
        raise ValueError("Modele invalide : mysql, references ou embedded.")

    meta = QUERY_BY_ID[qid]
    ds = resolve_dataset(dataset)
    p = params or {}

    if meta["mutates_data"] and not confirm_write:
        raise PermissionError(
            f"La requete {qid} modifie des donnees. Confirmation explicite requise (confirm_write=true)."
        )

    db_name = str(ds["mysql_db"] if m == "mysql" else ds["references_db"] if m == "references" else ds["embedded_db"])
    rolled_back = False

    try:
        if m == "mysql":
            conn = get_mysql_connection(db_name, autocommit=not meta["mutates_data"])
            cur = conn.cursor(dictionary=True)
            try:
                t0 = time.perf_counter_ns()
                if qid == "Q1":
                    cur.execute(MYSQL_QUERIES["Q1"], (int(p["id_client"]),))
                    rows = cur.fetchall()
                elif qid == "Q2":
                    cur.execute(MYSQL_QUERIES["Q2"], (int(p["id_commande"]),))
                    rows = cur.fetchall()
                elif qid == "Q3":
                    cur.execute(MYSQL_QUERIES["Q3"], (_parse_dt(str(p["date_debut"])), _parse_dt(str(p["date_fin"]))))
                    rows = cur.fetchall()
                elif qid in ("Q4", "Q5", "Q6", "Q8"):
                    cur.execute(MYSQL_QUERIES[qid])
                    rows = cur.fetchall()
                elif qid == "Q7":
                    cur.execute(MYSQL_QUERIES["Q7"], (int(p["id_client"]),))
                    rows = cur.fetchall()
                elif qid == "Q9":
                    cid = int(p["id_commande"])
                    new_st = str(p.get("nouveau_statut", "EXPEDIEE")).upper()
                    if new_st not in ORDER_STATUSES:
                        raise ValueError("Statut commande invalide.")
                    cur.execute("SELECT statut FROM commandes WHERE id_commande = %s", (cid,))
                    prev = cur.fetchone()
                    if not prev:
                        raise ValueError(f"Commande #{cid} introuvable.")
                    cur.execute("UPDATE commandes SET statut = %s WHERE id_commande = %s", (new_st, cid))
                    rows = [{"id_commande": cid, "ancien_statut": prev["statut"], "nouveau_statut": new_st, "modified": cur.rowcount}]
                    if dry_run_rollback:
                        conn.rollback()
                        rolled_back = True
                    else:
                        conn.commit()
                else:  # Q10
                    pid = int(p["id_produit"])
                    new_price = Decimal(str(p["nouveau_prix"])).quantize(Decimal("0.01"))
                    user = str(p.get("utilisateur", "web_lab_user")).strip()[:150] or "web_lab_user"
                    cur.execute("SELECT prix FROM produits WHERE id_produit = %s FOR UPDATE", (pid,))
                    prev = cur.fetchone()
                    if not prev:
                        raise ValueError(f"Produit #{pid} introuvable.")
                    old_price = Decimal(str(prev["prix"])).quantize(Decimal("0.01"))
                    if old_price == new_price:
                        raise ValueError("Le nouveau prix doit etre different de l'ancien prix.")
                    cur.execute("UPDATE produits SET prix = %s WHERE id_produit = %s", (new_price, pid))
                    cur.execute(
                        "INSERT INTO audit_prix (id_produit, ancien_prix, nouveau_prix, utilisateur) VALUES (%s, %s, %s, %s)",
                        (pid, old_price, new_price, user),
                    )
                    audit_id = int(cur.lastrowid)
                    rows = [{"id_produit": pid, "id_audit": audit_id, "ancien_prix": float(old_price), "nouveau_prix": float(new_price), "utilisateur": user}]
                    if dry_run_rollback:
                        conn.rollback()
                        rolled_back = True
                    else:
                        conn.commit()
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000
                serialized = [serialize_value(r) for r in rows]
                return {
                    "query_id": qid,
                    "model": m,
                    "database": db_name,
                    "duration_ms": round(elapsed_ms, 3),
                    "row_count": len(serialized),
                    "truncated": len(serialized) > max_rows,
                    "rows": serialized[:max_rows],
                    "rolled_back": rolled_back,
                    "error": None,
                }
            finally:
                cur.close()
                conn.close()

        # MongoDB (references ou embedded)
        mod = ref_q if m == "references" else emb_q
        db = get_mongo_client()[db_name]
        t0 = time.perf_counter_ns()
        if qid == "Q1":
            rows = mod.q1(db, int(p["id_client"]))
        elif qid == "Q2":
            rows = mod.q2(db, int(p["id_commande"]))
        elif qid == "Q3":
            rows = mod.q3(db, _parse_dt(str(p["date_debut"])), _parse_dt(str(p["date_fin"])))
        elif qid == "Q4":
            rows = mod.q4(db)
        elif qid == "Q5":
            rows = mod.q5(db)
        elif qid == "Q6":
            rows = mod.q6(db)
        elif qid == "Q7":
            rows = mod.q7(db, int(p["id_client"]))
        elif qid == "Q8":
            rows = mod.q8(db)
        elif qid == "Q9":
            cid = int(p["id_commande"])
            new_st = str(p.get("nouveau_statut", "EXPEDIEE")).upper()
            if new_st not in ORDER_STATUSES:
                raise ValueError("Statut commande invalide.")
            prev = db.commandes.find_one({"_id": cid}, {"statut": 1})
            if not prev:
                raise ValueError(f"Commande #{cid} introuvable.")
            res = mod.q9(db, cid, new_st)
            if dry_run_rollback:
                db.commandes.update_one({"_id": cid}, {"$set": {"statut": prev["statut"]}})
                rolled_back = True
            rows = [{"id_commande": cid, "ancien_statut": prev["statut"], "nouveau_statut": new_st, **res}]
        else:  # Q10
            pid = int(p["id_produit"])
            new_price = float(p["nouveau_prix"])
            user = str(p.get("utilisateur", "web_lab_user")).strip()[:150] or "web_lab_user"
            res = mod.q10(db, pid, new_price, user)
            if dry_run_rollback:
                db.produits.update_one({"_id": pid}, {"$set": {"prix": res["ancien_prix"]}})
                db.audit_prix.delete_one({"_id": res["id_audit"]})
                rolled_back = True
            rows = [{"id_produit": pid, "id_audit": res["id_audit"], "ancien_prix": serialize_value(res["ancien_prix"]), "nouveau_prix": serialize_value(res["nouveau_prix"]), "utilisateur": user}]

        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000
        serialized = [serialize_value(r) for r in rows]
        return {
            "query_id": qid,
            "model": m,
            "database": db_name,
            "duration_ms": round(elapsed_ms, 3),
            "row_count": len(serialized),
            "truncated": len(serialized) > max_rows,
            "rows": serialized[:max_rows],
            "rolled_back": rolled_back,
            "error": None,
        }
    except Exception as exc:
        return {
            "query_id": qid,
            "model": m,
            "database": db_name,
            "duration_ms": None,
            "row_count": 0,
            "truncated": False,
            "rows": [],
            "rolled_back": rolled_back,
            "error": sanitize_error_message(exc),
        }


def _normalize_row_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    items = []
    for k in sorted(row.keys()):
        v = row[k]
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            v = round(float(v), 2)
        items.append((k, v))
    return tuple(items)


def compare_query_across_models(
    query_id: str,
    models: list[str] | None = None,
    dataset: str = "10k",
    params: dict[str, Any] | None = None,
    confirm_write: bool = False,
    dry_run_rollback: bool = True,
) -> dict[str, Any]:
    target_models = [m.lower() for m in (models or ["mysql", "references", "embedded"])]
    resolved_params = dict(params or {})
    if not resolved_params:
        resolved_params = get_default_params(dataset)

    results: dict[str, dict[str, Any]] = {}
    for m in target_models:
        results[m] = execute_single_query(
            query_id=query_id,
            model=m,
            dataset=dataset,
            params=resolved_params,
            confirm_write=confirm_write,
            dry_run_rollback=dry_run_rollback,
        )

    valid_timings = {
        m: r["duration_ms"]
        for m, r in results.items()
        if r["error"] is None and r["duration_ms"] is not None
    }
    fastest_model = min(valid_timings, key=valid_timings.get) if valid_timings else None
    fastest_ms = valid_timings[fastest_model] if fastest_model else None
    speedups = {
        m: (round(t / fastest_ms, 2) if fastest_ms and fastest_ms > 0 else None)
        for m, t in valid_timings.items()
    }

    # Verification d'equivalence fonctionnelle pour Q1-Q8
    equivalence: dict[str, Any] | None = None
    if query_id.upper() not in ("Q9", "Q10") and len(valid_timings) >= 2:
        row_counts = {m: results[m]["row_count"] for m in valid_timings}
        counts_equal = len(set(row_counts.values())) == 1
        sigs = {}
        for m in valid_timings:
            if not results[m]["truncated"]:
                sigs[m] = sorted(_normalize_row_signature(r) for r in results[m]["rows"])
        values_equal = (len(set(map(str, sigs.values()))) == 1) if len(sigs) == len(valid_timings) else None
        equivalence = {
            "row_counts": row_counts,
            "counts_equal": counts_equal,
            "values_equal": values_equal,
            "equivalent": counts_equal and (values_equal is not False),
        }

    return {
        "query_id": query_id.upper(),
        "dataset": resolve_dataset(dataset)["key"],
        "params_used": resolved_params,
        "dry_run_rollback": dry_run_rollback if QUERY_BY_ID[query_id.upper()]["mutates_data"] else False,
        "fastest_model": fastest_model,
        "speedups_vs_fastest": speedups,
        "equivalence": equivalence,
        "results": results,
    }
