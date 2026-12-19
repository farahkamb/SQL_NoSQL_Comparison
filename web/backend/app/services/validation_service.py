"""Service reel de validation d'integrite MySQL vs MongoDB (references et embedded)."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

from bson.decimal128 import Decimal128

from app.config import ensure_repo_on_sys_path
from app.services.db_manager import (
    ALL_TABLES,
    get_mongo_client,
    get_mongo_emb_counts,
    get_mongo_ref_counts,
    get_mysql_connection,
    get_mysql_entity_counts,
    validate_safe_db_name,
)

ensure_repo_on_sys_path()

from migration.mysql_to_mongodb import TABLES, convert_row, fetch_rows  # noqa: E402
from migration.validate_data import compare  # noqa: E402


def _to_dec(val: Any) -> Decimal:
    if val is None:
        return Decimal("0.00")
    if isinstance(val, Decimal128):
        return val.to_decimal().quantize(Decimal("0.01"))
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _mysql_financial_totals(conn) -> dict[str, Decimal]:
    cmd = fetch_rows(conn, "SELECT COALESCE(SUM(montant_total), 0) AS s FROM commandes")[0]["s"]
    pay = fetch_rows(conn, "SELECT COALESCE(SUM(montant), 0) AS s FROM paiements")[0]["s"]
    lgn = fetch_rows(conn, "SELECT COALESCE(SUM(quantite * prix_unitaire), 0) AS s FROM lignes_commande")[0]["s"]
    return {
        "commandes_total": _to_dec(cmd),
        "paiements_total": _to_dec(pay),
        "lignes_total": _to_dec(lgn),
    }


def _mongo_ref_financial_totals(db) -> dict[str, Decimal]:
    c_agg = list(db.commandes.aggregate([{"$group": {"_id": None, "s": {"$sum": "$montant_total"}}}]))
    p_agg = list(db.paiements.aggregate([{"$group": {"_id": None, "s": {"$sum": "$montant"}}}]))
    l_agg = list(db.lignes_commande.aggregate([
        {"$group": {"_id": None, "s": {"$sum": {"$multiply": ["$quantite", "$prix_unitaire"]}}}}
    ]))
    return {
        "commandes_total": _to_dec(c_agg[0]["s"]) if c_agg else Decimal("0.00"),
        "paiements_total": _to_dec(p_agg[0]["s"]) if p_agg else Decimal("0.00"),
        "lignes_total": _to_dec(l_agg[0]["s"]) if l_agg else Decimal("0.00"),
    }


def _mongo_emb_financial_totals(db) -> dict[str, Decimal]:
    agg = list(db.commandes.aggregate([
        {"$group": {
            "_id": None,
            "cmd_s": {"$sum": "$montant_total"},
            "pay_s": {"$sum": {"$cond": [{"$eq": [{"$type": "$paiement"}, "object"]}, "$paiement.montant", 0]}},
        }}
    ]))
    l_agg = list(db.commandes.aggregate([
        {"$unwind": "$lignes_commande"},
        {"$group": {"_id": None, "s": {"$sum": {"$multiply": ["$lignes_commande.quantite", "$lignes_commande.prix_unitaire"]}}}},
    ]))
    return {
        "commandes_total": _to_dec(agg[0]["cmd_s"]) if agg else Decimal("0.00"),
        "paiements_total": _to_dec(agg[0]["pay_s"]) if agg else Decimal("0.00"),
        "lignes_total": _to_dec(l_agg[0]["s"]) if l_agg else Decimal("0.00"),
    }


def _count_duplicates_email(db) -> int:
    res = list(db.clients.aggregate([
        {"$group": {"_id": "$email", "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}},
        {"$count": "dups"},
    ]))
    return int(res[0]["dups"]) if res else 0


def _count_orphan_refs(db) -> dict[str, int]:
    """Verifie les references orphelines cote MongoDB references (via $lookup)."""
    cmd_cli = list(db.commandes.aggregate([
        {"$lookup": {"from": "clients", "localField": "id_client", "foreignField": "_id", "as": "c"}},
        {"$match": {"c": {"$size": 0}}},
        {"$count": "n"},
    ]))
    pay_cmd = list(db.paiements.aggregate([
        {"$lookup": {"from": "commandes", "localField": "id_commande", "foreignField": "_id", "as": "o"}},
        {"$match": {"o": {"$size": 0}}},
        {"$count": "n"},
    ]))
    return {
        "commandes_sans_client": int(cmd_cli[0]["n"]) if cmd_cli else 0,
        "paiements_sans_commande": int(pay_cmd[0]["n"]) if pay_cmd else 0,
    }


def run_validation(
    source_mysql_db: str = "ecommerce_10k",
    target_ref_db: str = "ecommerce_ref_10k",
    target_emb_db: str = "ecommerce_emb_10k",
    sample_size: int = 200,
) -> dict[str, Any]:
    """Execute un controle reel complet : comptages, montants, doublons, relations, documents."""
    t0 = time.perf_counter()
    src = validate_safe_db_name(source_mysql_db, "source_mysql_db")
    ref_name = validate_safe_db_name(target_ref_db, "target_ref_db")
    emb_name = validate_safe_db_name(target_emb_db, "target_emb_db")
    sample_size = max(20, min(int(sample_size), 1000))

    conn = get_mysql_connection(src, autocommit=True)
    client = get_mongo_client()
    errors_detail: list[dict[str, Any]] = []

    try:
        src_counts = get_mysql_entity_counts(src, fast=False)
        src_fin = _mysql_financial_totals(conn)
        is_large = src_counts["commandes"] >= 200_000

        ref_db = client[ref_name]
        emb_db = client[emb_name]
        all_dbs = set(client.list_database_names())
        ref_exists = ref_name in all_dbs
        emb_exists = emb_name in all_dbs

        ref_counts = get_mongo_ref_counts(ref_name, fast=False) if ref_exists else {t: 0 for t in ALL_TABLES}
        emb_counts = get_mongo_emb_counts(emb_name, fast=False) if emb_exists else {t: 0 for t in ALL_TABLES}

        # 1. Comparaison des comptages
        count_checks = []
        missing_total = 0
        for table in ALL_TABLES:
            s_val = src_counts[table]
            r_val = ref_counts.get(table, 0)
            e_val = emb_counts.get(table, 0)
            r_ok = ref_exists and (r_val == s_val)
            e_ok = emb_exists and (e_val == s_val)
            if ref_exists and r_val != s_val:
                missing_total += abs(s_val - r_val)
                errors_detail.append({"scope": "counts", "model": "references", "entity": table, "detail": f"Attendu {s_val}, trouve {r_val}"})
            if emb_exists and e_val != s_val:
                missing_total += abs(s_val - e_val)
                errors_detail.append({"scope": "counts", "model": "embedded", "entity": table, "detail": f"Attendu {s_val}, trouve {e_val}"})
            count_checks.append({
                "entity": table,
                "mysql": s_val,
                "references": r_val if ref_exists else None,
                "embedded": e_val if emb_exists else None,
                "references_match": r_ok if ref_exists else None,
                "embedded_match": e_ok if emb_exists else None,
            })

        # 2. Comparaison financiere exacte
        ref_fin = _mongo_ref_financial_totals(ref_db) if ref_exists else {}
        emb_fin = _mongo_emb_financial_totals(emb_db) if emb_exists else {}
        financial_checks = []
        for k, s_dec in src_fin.items():
            r_dec = ref_fin.get(k) if ref_exists else None
            e_dec = emb_fin.get(k) if emb_exists else None
            r_ok = (r_dec == s_dec) if r_dec is not None else None
            e_ok = (e_dec == s_dec) if e_dec is not None else None
            if r_ok is False:
                errors_detail.append({"scope": "financial", "model": "references", "entity": k, "detail": f"MySQL={s_dec} vs Ref={r_dec}"})
            if e_ok is False:
                errors_detail.append({"scope": "financial", "model": "embedded", "entity": k, "detail": f"MySQL={s_dec} vs Emb={e_dec}"})
            financial_checks.append({
                "metric": k,
                "mysql": float(s_dec),
                "references": float(r_dec) if r_dec is not None else None,
                "embedded": float(e_dec) if e_dec is not None else None,
                "references_match": r_ok,
                "embedded_match": e_ok,
            })

        # 3. Doublons & relations
        duplicates = {
            "references_email_duplicates": _count_duplicates_email(ref_db) if ref_exists else None,
            "embedded_email_duplicates": _count_duplicates_email(emb_db) if emb_exists else None,
        }
        for k, v in duplicates.items():
            if v and v > 0:
                errors_detail.append({"scope": "duplicates", "model": k.split("_")[0], "entity": "clients.email", "detail": f"{v} doublon(s)"})

        relations: dict[str, Any] = {}
        if ref_exists and not is_large:
            relations = _count_orphan_refs(ref_db)
            for k, v in relations.items():
                if v > 0:
                    errors_detail.append({"scope": "relations", "model": "references", "entity": k, "detail": f"{v} relation(s) orpheline(s)"})
        elif ref_exists:
            relations = {"commandes_sans_client": None, "paiements_sans_commande": None, "note": "Verification FK rapide ignoree sur >=200k (utiliser validate_data.py)."}

        # 4. Comparaison document par document (echantillon deterministe sur les premieres/dernieres commandes & clients)
        checked_docs = 0
        conforming_docs = 0
        different_docs = 0
        missing_docs = 0
        sample_cmd = fetch_rows(
            conn,
            "SELECT * FROM commandes ORDER BY id_commande ASC LIMIT %s",
            (sample_size,),
        )
        sample_ids = [r["id_commande"] for r in sample_cmd]
        ref_cmd_map = {d["_id"]: d for d in ref_db.commandes.find({"_id": {"$in": sample_ids}})} if ref_exists else {}
        emb_cmd_map = {d["_id"]: d for d in emb_db.commandes.find({"_id": {"$in": sample_ids}})} if emb_exists else {}

        for row in sample_cmd:
            oid = row["id_commande"]
            exp_ref = convert_row(row, "id_commande")
            if ref_exists:
                checked_docs += 1
                actual_r = ref_cmd_map.get(oid)
                if actual_r is None:
                    missing_docs += 1
                    if len(errors_detail) < 50:
                        errors_detail.append({"scope": "document", "model": "references", "entity": "commandes", "detail": f"Commande #{oid} manquante"})
                elif compare(exp_ref, actual_r):
                    conforming_docs += 1
                else:
                    different_docs += 1
                    if len(errors_detail) < 50:
                        errors_detail.append({"scope": "document", "model": "references", "entity": "commandes", "detail": f"Ecart sur commande #{oid}"})

            if emb_exists:
                checked_docs += 1
                actual_e = emb_cmd_map.get(oid)
                if actual_e is None:
                    missing_docs += 1
                    if len(errors_detail) < 50:
                        errors_detail.append({"scope": "document", "model": "embedded", "entity": "commandes", "detail": f"Commande #{oid} manquante"})
                else:
                    core_ok = (
                        actual_e.get("statut") == exp_ref["statut"]
                        and actual_e.get("ville_livraison") == exp_ref["ville_livraison"]
                        and _to_dec(actual_e.get("montant_total")) == _to_dec(exp_ref["montant_total"])
                        and (actual_e.get("client") or {}).get("id_client") == exp_ref["id_client"]
                    )
                    if core_ok:
                        conforming_docs += 1
                    else:
                        different_docs += 1
                        if len(errors_detail) < 50:
                            errors_detail.append({"scope": "document", "model": "embedded", "entity": "commandes", "detail": f"Ecart sur commande #{oid}"})

        # Taux de conformite global
        total_checks = (
            len(count_checks) * ((1 if ref_exists else 0) + (1 if emb_exists else 0))
            + len(financial_checks) * ((1 if ref_exists else 0) + (1 if emb_exists else 0))
            + checked_docs
        )
        passed_checks = (
            sum((1 if c["references_match"] else 0) + (1 if c["embedded_match"] else 0) for c in count_checks)
            + sum((1 if f["references_match"] else 0) + (1 if f["embedded_match"] else 0) for f in financial_checks)
            + conforming_docs
        )
        conformity_rate = round((passed_checks / total_checks) * 100.0, 2) if total_checks > 0 else 0.0

        return {
            "source_mysql_db": src,
            "target_ref_db": ref_name,
            "target_emb_db": emb_name,
            "ref_exists": ref_exists,
            "emb_exists": emb_exists,
            "duration_seconds": round(time.perf_counter() - t0, 2),
            "validation_scope": f"Comptages exacts + sommes financieres exactes + doublons + echantillon documentaire ({len(sample_cmd)} commandes)",
            "count_checks": count_checks,
            "financial_checks": financial_checks,
            "duplicates": duplicates,
            "relations": relations,
            "summary": {
                "conforming": conforming_docs,
                "missing": missing_docs + missing_total,
                "different": different_docs,
                "errors_detected": len(errors_detail),
                "sample_checked": checked_docs,
                "conformity_rate_pct": conformity_rate,
                "all_passed": len(errors_detail) == 0 and (ref_exists or emb_exists),
            },
            "errors": errors_detail[:50],
        }
    finally:
        conn.close()
