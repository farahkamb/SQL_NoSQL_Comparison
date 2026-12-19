"""Service de migration MySQL -> MongoDB (references / embedded) avec progression reelle."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from app.config import PROTECTED_SOURCE_DBS, ensure_repo_on_sys_path
from app.services.db_manager import (
    ALL_TABLES,
    EMBEDDED_COLLECTIONS,
    get_mongo_client,
    get_mysql_connection,
    sanitize_error_message,
    validate_safe_db_name,
)

ensure_repo_on_sys_path()

from migration.mysql_to_mongodb import (  # noqa: E402
    TABLES,
    convert_row,
    convert_value,
    fetch_related,
    read_batches,
    source_counts,
)
from mongodb.indexes import INDEXES_EMBEDDED, INDEXES_REFERENCES, create_indexes  # noqa: E402
from mongodb.schema_embedded import create_schema as create_embedded_schema  # noqa: E402
from mongodb.schema_references import create_schema as create_references_schema  # noqa: E402


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def preview_migration(
    source_mysql_db: str = "ecommerce_10k",
    target_ref_db: str = "ecommerce_mig_ref_demo",
    target_emb_db: str = "ecommerce_mig_emb_demo",
) -> dict[str, Any]:
    """Inspecte source MySQL et destinations MongoDB sans modifier aucune donnee."""
    src = validate_safe_db_name(source_mysql_db, "source_mysql_db")
    ref_name = validate_safe_db_name(target_ref_db, "target_ref_db")
    emb_name = validate_safe_db_name(target_emb_db, "target_emb_db")
    if ref_name == emb_name:
        raise ValueError("Les deux bases MongoDB cibles doivent etre distinctes.")

    conn = get_mysql_connection(src, autocommit=True)
    try:
        src_counts = source_counts(conn)
    finally:
        conn.close()

    client = get_mongo_client()
    client.admin.command("ping")
    all_dbs = set(client.list_database_names())

    def _inspect_target(name: str, cols: tuple[str, ...]) -> dict[str, Any]:
        exists = name in all_dbs
        col_counts: dict[str, int] = {}
        total_docs = 0
        if exists:
            db = client[name]
            existing_cols = set(db.list_collection_names())
            for c in cols:
                cnt = int(db[c].estimated_document_count()) if c in existing_cols else 0
                col_counts[c] = cnt
                total_docs += cnt
        return {
            "database": name,
            "exists": exists,
            "non_empty": total_docs > 0,
            "total_documents": total_docs,
            "counts": col_counts,
            "is_protected_reference": name in PROTECTED_SOURCE_DBS,
        }

    return {
        "source_mysql_db": src,
        "source_counts": src_counts,
        "source_total_rows": sum(src_counts.values()),
        "target_references": _inspect_target(ref_name, ALL_TABLES),
        "target_embedded": _inspect_target(emb_name, EMBEDDED_COLLECTIONS),
        "warning": (
            "La base source MySQL est strictement lue en lecture seule et n'est jamais modifiee ni supprimee."
        ),
    }


class MigrationManager:
    """Execute une migration unique en tache de fond avec suivi reel et journalisation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._state: dict[str, Any] = {
            "status": "idle",  # idle | running | completed | failed
            "source_mysql_db": None,
            "target_ref_db": None,
            "target_emb_db": None,
            "targets": [],
            "current_phase": None,
            "current_entity": None,
            "processed_units": 0,
            "total_units": 0,
            "progress_percent": 0.0,
            "started_at": None,
            "finished_at": None,
            "elapsed_seconds": 0.0,
            "logs": [],
            "errors": [],
            "summary": None,
        }
        self._t0: float | None = None

    def _log(self, message: str, level: str = "info") -> None:
        with self._lock:
            self._state["logs"].append({"ts": _now_iso(), "level": level, "message": message})
            if len(self._state["logs"]) > 250:
                self._state["logs"] = self._state["logs"][-250:]

    def _set_progress(self, phase: str, entity: str, delta: int = 0) -> None:
        with self._lock:
            self._state["current_phase"] = phase
            self._state["current_entity"] = entity
            self._state["processed_units"] += delta
            tot = self._state["total_units"]
            if tot > 0:
                pct = min(99.9, (self._state["processed_units"] / tot) * 100.0)
                self._state["progress_percent"] = round(pct, 1)
            if self._t0 is not None:
                self._state["elapsed_seconds"] = round(time.perf_counter() - self._t0, 2)

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self._state)
            snap["logs"] = list(self._state["logs"])
            snap["errors"] = list(self._state["errors"])
            if self._state["status"] == "running" and self._t0 is not None:
                snap["elapsed_seconds"] = round(time.perf_counter() - self._t0, 2)
            return snap

    def start(
        self,
        source_mysql_db: str,
        target_ref_db: str,
        target_emb_db: str,
        targets: list[str],
        batch_size: int = 1000,
        replace_existing: bool = False,
        confirm_replace: bool = False,
    ) -> dict[str, Any]:
        src = validate_safe_db_name(source_mysql_db, "source_mysql_db")
        ref_name = validate_safe_db_name(target_ref_db, "target_ref_db")
        emb_name = validate_safe_db_name(target_emb_db, "target_emb_db")
        norm_targets = [t.lower() for t in targets if t.lower() in ("references", "embedded")]
        if not norm_targets:
            raise ValueError("Selectionnez au moins une destination ('references' et/ou 'embedded').")
        if ref_name == emb_name:
            raise ValueError("Les bases cibles references et embedded doivent etre distinctes.")
        if replace_existing and not confirm_replace:
            raise PermissionError("Confirmation explicite requise pour remplacer une base cible non vide.")

        # Empecher d'ecraser accidentellement les bases de reference v2.0
        for target_type, db_name in (("references", ref_name), ("embedded", emb_name)):
            if target_type in norm_targets and db_name in PROTECTED_SOURCE_DBS and replace_existing:
                raise PermissionError(
                    f"La base '{db_name}' est une base de reference protegee. Choisissez un nouveau nom de destination."
                )

        batch_size = max(100, min(int(batch_size), 5000))

        # Verification prealable avant de lancer le thread
        preview = preview_migration(src, ref_name, emb_name)
        if "references" in norm_targets and preview["target_references"]["non_empty"] and not replace_existing:
            raise RuntimeError(
                f"La destination '{ref_name}' n'est pas vide ({preview['target_references']['total_documents']} docs). "
                "Choisissez un autre nom de base ou activez l'option de remplacement."
            )
        if "embedded" in norm_targets and preview["target_embedded"]["non_empty"] and not replace_existing:
            raise RuntimeError(
                f"La destination '{emb_name}' n'est pas vide ({preview['target_embedded']['total_documents']} docs). "
                "Choisissez un autre nom de base ou activez l'option de remplacement."
            )

        # Eviter toute execution simultanee avec un test de charge
        from app.services.loadtest_service import loadtest_manager
        if loadtest_manager.get_status()["status"] == "running":
            raise RuntimeError(
                "Un test de charge est actuellement en cours. Attendez sa fin avant de lancer une migration."
            )

        with self._lock:
            if self._state["status"] == "running":
                raise RuntimeError("Une migration est deja en cours d'execution.")

            sc = preview["source_counts"]
            total_units = 0
            if "references" in norm_targets:
                total_units += sum(sc.values())
            if "embedded" in norm_targets:
                total_units += (
                    sc["clients"] + sc["categories"] + sc["audit_prix"]
                    + sc["produits"] + sc["commandes"]
                )

            self._t0 = time.perf_counter()
            self._state = {
                "status": "running",
                "source_mysql_db": src,
                "target_ref_db": ref_name if "references" in norm_targets else None,
                "target_emb_db": emb_name if "embedded" in norm_targets else None,
                "targets": norm_targets,
                "current_phase": "initialisation",
                "current_entity": "connexion",
                "processed_units": 0,
                "total_units": max(1, total_units),
                "progress_percent": 0.0,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "elapsed_seconds": 0.0,
                "logs": [{"ts": _now_iso(), "level": "info", "message": f"Migration demarree depuis '{src}' (lecture seule)."}],
                "errors": [],
                "summary": None,
            }

        self._thread = threading.Thread(
            target=self._run_worker,
            args=(src, ref_name, emb_name, norm_targets, batch_size, replace_existing, preview["source_counts"]),
            daemon=True,
        )
        self._thread.start()
        return self.get_status()

    def _run_worker(
        self,
        src: str,
        ref_name: str,
        emb_name: str,
        targets: list[str],
        batch_size: int,
        replace_existing: bool,
        src_counts: dict[str, int],
    ) -> None:
        conn = None
        summary: dict[str, Any] = {
            "source_mysql_db": src,
            "source_counts": src_counts,
            "targets": {},
        }
        try:
            conn = get_mysql_connection(src, autocommit=True)
            client = get_mongo_client()

            if "references" in targets:
                t_start = time.perf_counter()
                ref_db = client[ref_name]
                if replace_existing:
                    self._log(f"Reinitialisation de la cible references '{ref_name}'...", "warn")
                    client.drop_database(ref_name)
                    ref_db = client[ref_name]
                self._log(f"Creation du schema JSON + contraintes sur '{ref_name}'...")
                create_references_schema(db_name_override=ref_name)
                ref_db = client[ref_name]

                migrated_ref: dict[str, int] = {}
                for table, pk in TABLES.items():
                    count = 0
                    self._set_progress("references", table, 0)
                    for rows in read_batches(conn, table, pk, batch_size):
                        docs = [convert_row(r, pk) for r in rows]
                        ref_db[table].insert_many(docs, ordered=False)
                        count += len(docs)
                        self._set_progress("references", table, len(docs))
                    migrated_ref[table] = count
                    self._log(f"[references] {table} : {count:,} documents migres.")

                self._log(f"Creation des index de performance sur '{ref_name}'...")
                create_indexes(ref_db, INDEXES_REFERENCES)
                ref_sec = round(time.perf_counter() - t_start, 2)
                summary["targets"]["references"] = {
                    "database": ref_name,
                    "duration_seconds": ref_sec,
                    "counts": migrated_ref,
                    "total_documents": sum(migrated_ref.values()),
                }

            if "embedded" in targets:
                t_start = time.perf_counter()
                emb_db = client[emb_name]
                if replace_existing:
                    self._log(f"Reinitialisation de la cible embedded '{emb_name}'...", "warn")
                    client.drop_database(emb_name)
                    emb_db = client[emb_name]
                self._log(f"Creation du schema JSON + contraintes sur '{emb_name}'...")
                create_embedded_schema(db_name_override=emb_name)
                emb_db = client[emb_name]

                migrated_emb: dict[str, int] = {}
                for table in ("clients", "categories", "audit_prix"):
                    pk = TABLES[table]
                    count = 0
                    self._set_progress("embedded", table, 0)
                    for rows in read_batches(conn, table, pk, batch_size):
                        docs = [convert_row(r, pk) for r in rows]
                        emb_db[table].insert_many(docs, ordered=False)
                        count += len(docs)
                        self._set_progress("embedded", table, len(docs))
                    migrated_emb[table] = count
                    self._log(f"[embedded] {table} : {count:,} documents migres.")

                # Produits + stocks imbriques
                count = 0
                self._set_progress("embedded", "produits", 0)
                for products in read_batches(conn, "produits", "id_produit", batch_size):
                    pids = [p["id_produit"] for p in products]
                    stocks = fetch_related(conn, "stocks", "id_produit", pids)
                    stock_map = {
                        s["id_produit"]: {"quantite": s["quantite"], "seuil_alerte": s["seuil_alerte"]}
                        for s in stocks
                    }
                    docs = []
                    for p in products:
                        doc = convert_row(p, "id_produit")
                        doc["stock"] = stock_map.get(doc["_id"])
                        docs.append(doc)
                    emb_db.produits.insert_many(docs, ordered=False)
                    count += len(docs)
                    self._set_progress("embedded", "produits", len(docs))
                migrated_emb["produits"] = count
                self._log(f"[embedded] produits (avec stock) : {count:,} documents migres.")

                # Commandes + client + lignes + paiement imbriques
                count = 0
                self._set_progress("embedded", "commandes", 0)
                for orders in read_batches(conn, "commandes", "id_commande", batch_size):
                    oids = [o["id_commande"] for o in orders]
                    cids = list({o["id_client"] for o in orders})
                    clients = fetch_related(conn, "clients", "id_client", cids)
                    lines = fetch_related(conn, "lignes_commande", "id_commande", oids)
                    payments = fetch_related(conn, "paiements", "id_commande", oids)
                    prod_ids = list({l["id_produit"] for l in lines})
                    products = fetch_related(conn, "produits", "id_produit", prod_ids)

                    client_map = {r["id_client"]: convert_row(r) for r in clients}
                    product_map = {r["id_produit"]: r for r in products}
                    line_map: dict[int, list[dict[str, Any]]] = {}
                    for l in lines:
                        pr = product_map[l["id_produit"]]
                        line_map.setdefault(l["id_commande"], []).append({
                            "id_ligne": l["id_ligne"],
                            "id_produit": l["id_produit"],
                            "id_categorie": pr["id_categorie"],
                            "nom_produit": pr["nom"],
                            "quantite": l["quantite"],
                            "prix_unitaire": convert_value(l["prix_unitaire"]),
                        })
                    pay_map: dict[int, dict[str, Any]] = {}
                    for pay in payments:
                        d = convert_row(pay)
                        oid = d.pop("id_commande")
                        pay_map[oid] = d

                    docs = []
                    for o in orders:
                        oid = o["id_commande"]
                        doc = convert_row(o, "id_commande")
                        doc.pop("id_client")
                        doc["client"] = client_map[o["id_client"]]
                        doc["lignes_commande"] = sorted(line_map.get(oid, []), key=lambda x: x["id_ligne"])
                        doc["paiement"] = pay_map.get(oid)
                        docs.append(doc)
                    emb_db.commandes.insert_many(docs, ordered=False)
                    count += len(docs)
                    self._set_progress("embedded", "commandes", len(docs))
                migrated_emb["commandes"] = count
                self._log(f"[embedded] commandes (imbriquees) : {count:,} documents migres.")

                self._log(f"Creation des index de performance sur '{emb_name}'...")
                create_indexes(emb_db, INDEXES_EMBEDDED)
                emb_sec = round(time.perf_counter() - t_start, 2)
                summary["targets"]["embedded"] = {
                    "database": emb_name,
                    "duration_seconds": emb_sec,
                    "counts": migrated_emb,
                    "total_documents": sum(migrated_emb.values()),
                }

            with self._lock:
                self._state["status"] = "completed"
                self._state["progress_percent"] = 100.0
                self._state["current_phase"] = "termine"
                self._state["current_entity"] = "ok"
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                self._state["elapsed_seconds"] = round(time.perf_counter() - (self._t0 or time.perf_counter()), 2)
                self._state["summary"] = summary
            self._log("Migration terminee avec succes. Source MySQL intacte.")
        except Exception as exc:
            err = sanitize_error_message(exc)
            with self._lock:
                self._state["status"] = "failed"
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                self._state["errors"].append(err)
            self._log(f"Echec de la migration : {err}", "error")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


migration_manager = MigrationManager()
