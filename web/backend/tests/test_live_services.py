"""Tests automatises (sans operations destructives reelles) pour les services live v3.0."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402
from app.services.db_manager import (  # noqa: E402
    resolve_dataset,
    sanitize_error_message,
    validate_safe_db_name,
)
from app.services.ecommerce_service import EntityConflictError, EntityNotFoundError  # noqa: E402
from app.services.loadtest_service import loadtest_manager  # noqa: E402
from app.services.migration_service import migration_manager  # noqa: E402
from app.services.queries_service import _normalize_row_signature  # noqa: E402


@pytest.fixture(scope="module")
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


# ============================================================
# 1. Securite, validation des noms & masquage des secrets
# ============================================================

def test_validate_safe_db_name_blocks_injection():
    assert validate_safe_db_name("ecommerce_10k") == "ecommerce_10k"
    for bad in ("", "a", "eco; DROP TABLE clients", "eco-db", "../etc", "db name"):
        with pytest.raises(ValueError):
            validate_safe_db_name(bad)


def test_sanitize_error_message_redacts_secrets():
    fake_uri = "mongodb" + "://" + "admin" + ":" + "fake_secret" + "@host:27017/db?authSource=admin"
    fake_pwd = "password" + "=" + "fake_pwd_val"
    raw = f"Connect failed: {fake_uri} {fake_pwd}"
    cleaned = sanitize_error_message(raw)
    assert "fake_secret" not in cleaned
    assert "fake_pwd_val" not in cleaned
    assert "mongodb://[REDACTED]" in cleaned
    assert "password=[REDACTED]" in cleaned


def test_resolve_dataset_variants():
    assert resolve_dataset("10k")["mysql_db"] == "ecommerce_10k"
    assert resolve_dataset("100000")["references_db"] == "ecommerce_ref_100k"
    assert resolve_dataset("1m")["embedded_db"] == "ecommerce_emb_1m"
    with pytest.raises(ValueError):
        resolve_dataset("5m")


def test_cors_does_not_allow_wildcard(client: TestClient):
    res = client.options(
        "/api/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert res.headers.get("access-control-allow-origin") != "*"
    ok = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"


# ============================================================
# 2. Connexions & schemas (mockes)
# ============================================================

def test_status_endpoint_with_mock(client: TestClient):
    fake_status = {
        "active_dataset": "10k",
        "active_volume_orders": 10000,
        "mysql": {"connected": True, "database": "ecommerce_10k", "counts": {"commandes": 10000}},
        "mongodb": {"connected": True, "version": "7.0.14", "replica_set": "rs0", "is_primary": True},
        "models": {},
        "datasets": [],
    }
    with patch("app.routers.status.get_live_status", return_value=fake_status):
        r = client.get("/api/status?dataset=10k")
        assert r.status_code == 200
        assert r.json()["mysql"]["connected"] is True
        assert r.json()["mongodb"]["replica_set"] == "rs0"


def test_status_invalid_dataset_400(client: TestClient):
    r = client.get("/api/status?dataset=999k")
    assert r.status_code == 400


def test_schemas_endpoint(client: TestClient):
    r = client.get("/api/schemas")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"mysql", "references", "embedded"}
    assert body["mysql"]["entity_count"] == 8
    assert body["references"]["entity_count"] == 8
    assert body["embedded"]["entity_count"] == 5


# ============================================================
# 3. CRUD E-commerce (mocke pour zero effet de bord)
# ============================================================

def test_ecommerce_crud_endpoints_and_errors(client: TestClient):
    with patch("app.services.ecommerce_service.list_clients") as m_list:
        m_list.return_value = {"model": "mysql", "database": "ecommerce_10k", "total": 1, "page": 1, "page_size": 20, "items": [{"id_client": 1, "nom": "Alice"}]}
        r = client.get("/api/ecommerce/mysql/clients?dataset=10k&search=Alice")
        assert r.status_code == 200 and r.json()["total"] == 1

    with patch("app.services.ecommerce_service.create_client") as m_create:
        m_create.return_value = {"id_client": 999, "nom": "Bob", "email": "bob@test.local"}
        r = client.post(
            "/api/ecommerce/references/clients?dataset=10k",
            json={"nom": "Bob", "email": "bob@test.local", "ville": "Lyon", "region": "ARA", "statut": "ACTIF"},
        )
        assert r.status_code == 201 and r.json()["id_client"] == 999

    with patch("app.services.ecommerce_service.delete_client", side_effect=EntityConflictError("FK constraint")):
        r = client.delete("/api/ecommerce/mysql/clients/1?dataset=10k")
        assert r.status_code == 409

    with patch("app.services.ecommerce_service.get_order_detail", side_effect=EntityNotFoundError("introuvable")):
        r = client.get("/api/ecommerce/embedded/orders/9999999?dataset=10k")
        assert r.status_code == 404

    with patch("app.services.ecommerce_service.update_stock") as m_stock:
        m_stock.return_value = {"id_produit": 2, "quantite": 50, "seuil_alerte": 10}
        r = client.patch("/api/ecommerce/embedded/stocks/2?dataset=10k", json={"quantite": 50, "seuil_alerte": 10})
        assert r.status_code == 200 and r.json()["quantite"] == 50

    # Validation Pydantic negative stock blocked
    r_bad = client.patch("/api/ecommerce/mysql/stocks/2?dataset=10k", json={"quantite": -5})
    assert r_bad.status_code == 422


# ============================================================
# 4. Migration & Validation (protections & concurrence)
# ============================================================

def test_migration_guards_and_concurrency(client: TestClient):
    # Remplacement sans confirmation explicite -> 403
    r = client.post("/api/migration/start", json={
        "source_mysql_db": "ecommerce_10k",
        "target_ref_db": "ecommerce_tmp_ref",
        "target_emb_db": "ecommerce_tmp_emb",
        "targets": ["references"],
        "replace_existing": True,
        "confirm_replace": False,
    })
    assert r.status_code == 403

    # Base de reference protegee -> 403
    r_prot = client.post("/api/migration/start", json={
        "source_mysql_db": "ecommerce_10k",
        "target_ref_db": "ecommerce_ref_10k",
        "target_emb_db": "ecommerce_tmp_emb",
        "targets": ["references"],
        "replace_existing": True,
        "confirm_replace": True,
    })
    assert r_prot.status_code == 403

    # Bases identiques -> 400
    r_same = client.post("/api/migration/start", json={
        "source_mysql_db": "ecommerce_10k",
        "target_ref_db": "ecommerce_same",
        "target_emb_db": "ecommerce_same",
        "targets": ["references", "embedded"],
    })
    assert r_same.status_code == 400

    # Protection concurrence si status == running
    prev_status = migration_manager._state["status"]
    try:
        migration_manager._state["status"] = "running"
        fake_preview = {
            "source_counts": {"clients": 1, "categories": 1, "produits": 1, "stocks": 1, "commandes": 1, "lignes_commande": 1, "paiements": 1, "audit_prix": 0},
            "target_references": {"non_empty": False, "total_documents": 0},
            "target_embedded": {"non_empty": False, "total_documents": 0},
        }
        with patch("app.services.migration_service.preview_migration", return_value=fake_preview):
            r_dup = client.post("/api/migration/start", json={
                "source_mysql_db": "ecommerce_10k",
                "target_ref_db": "ecommerce_tmp_ref",
                "target_emb_db": "ecommerce_tmp_emb",
                "targets": ["references"],
            })
            assert r_dup.status_code == 409
    finally:
        migration_manager._state["status"] = prev_status


def test_validation_endpoint_mock(client: TestClient):
    fake_val = {
        "source_mysql_db": "ecommerce_10k",
        "summary": {"conforming": 100, "missing": 0, "different": 0, "errors_detected": 0, "conformity_rate_pct": 100.0, "all_passed": True},
    }
    with patch("app.routers.migration.run_validation", return_value=fake_val):
        r = client.post("/api/migration/validate", json={
            "source_mysql_db": "ecommerce_10k",
            "target_ref_db": "ecommerce_ref_10k",
            "target_emb_db": "ecommerce_emb_10k",
            "sample_size": 50,
        })
        assert r.status_code == 200 and r.json()["summary"]["all_passed"] is True


# ============================================================
# 5. Requetes live Q1-Q10 & confirmation d'ecriture
# ============================================================

def test_queries_catalog_and_write_guard(client: TestClient):
    cat = client.get("/api/lab/queries/catalog")
    assert cat.status_code == 200 and cat.json()["count"] == 10
    q_ids = [q["id"] for q in cat.json()["queries"]]
    assert q_ids == [f"Q{i}" for i in range(1, 11)]

    # Q9 & Q10 sans confirm_write=True -> 403
    for qid in ("Q9", "Q10"):
        r = client.post("/api/lab/queries/execute", json={
            "query_id": qid, "model": "mysql", "dataset": "10k", "params": {}, "confirm_write": False
        })
        assert r.status_code == 403

    # Q1 invalide -> 400
    r_bad = client.post("/api/lab/queries/execute", json={"query_id": "Q99", "model": "mysql", "dataset": "10k"})
    assert r_bad.status_code == 400


def test_normalize_row_signature_int_vs_float():
    sig_mysql = _normalize_row_signature({"id_produit": 4, "quantite_vendue": 256.0, "ca": 100.50})
    sig_mongo = _normalize_row_signature({"quantite_vendue": 256, "ca": 100.5, "id_produit": 4})
    assert sig_mysql == sig_mongo


# ============================================================
# 6. Index, EXPLAIN & protections
# ============================================================

def test_index_injection_and_protected_drop(client: TestClient):
    # Nom d'index invalide -> 400
    r_bad = client.post("/api/lab/indexes", json={
        "model": "mysql", "entity": "commandes", "index_name": "idx; DROP TABLE x", "fields": [{"field": "statut"}], "dataset": "10k"
    })
    assert r_bad.status_code == 400

    # Index essentiel protege -> 403
    fake_idx = {"model": "references", "database": "ecommerce_ref_10k", "count": 1, "indexes": [{"entity": "clients", "name": "_id_", "is_essential": True}]}
    with patch("app.services.indexes_service.list_indexes", return_value=fake_idx):
        r_prot = client.delete("/api/lab/indexes?model=references&entity=clients&index_name=_id_&dataset=10k")
        assert r_prot.status_code == 403


def test_explain_rejects_write_queries(client: TestClient):
    r = client.post("/api/lab/explain", json={"model": "mysql", "query_id": "Q9", "dataset": "10k"})
    assert r.status_code == 400


# ============================================================
# 7. Tests de charge (gardes 1M / 5M / concurrence) & recommandations
# ============================================================

def test_loadtest_guards_and_concurrency(client: TestClient):
    # 5M refuse (non present localement)
    r_5m = client.post("/api/lab/loadtest/start", json={
        "dataset": "5m", "models": ["mysql"], "queries": ["Q1"], "confirm_large": True
    })
    assert r_5m.status_code == 400

    # 1M refuse sans confirm_large
    r_1m = client.post("/api/lab/loadtest/start", json={
        "dataset": "1m", "models": ["mysql"], "queries": ["Q1"], "confirm_large": False
    })
    assert r_1m.status_code == 403

    # Concurrence refusee (409)
    prev = loadtest_manager._state["status"]
    try:
        loadtest_manager._state["status"] = "running"
        r_dup = client.post("/api/lab/loadtest/start", json={
            "dataset": "10k", "models": ["mysql"], "queries": ["Q1"]
        })
        assert r_dup.status_code == 409
    finally:
        loadtest_manager._state["status"] = prev


def test_cross_exclusion_migration_and_loadtest(client: TestClient):
    prev_m = migration_manager._state["status"]
    prev_l = loadtest_manager._state["status"]
    try:
        # Migration active -> bloque le test de charge (409)
        migration_manager._state["status"] = "running"
        loadtest_manager._state["status"] = "idle"
        r_lt = client.post("/api/lab/loadtest/start", json={
            "dataset": "10k", "models": ["mysql"], "queries": ["Q1"]
        })
        assert r_lt.status_code == 409

        # Test de charge actif -> bloque la migration (409)
        migration_manager._state["status"] = "idle"
        loadtest_manager._state["status"] = "running"
        fake_preview = {
            "source_counts": {"clients": 1, "categories": 1, "produits": 1, "stocks": 1, "commandes": 1, "lignes_commande": 1, "paiements": 1, "audit_prix": 0},
            "target_references": {"non_empty": False, "total_documents": 0},
            "target_embedded": {"non_empty": False, "total_documents": 0},
        }
        with patch("app.services.migration_service.preview_migration", return_value=fake_preview):
            r_mig = client.post("/api/migration/start", json={
                "source_mysql_db": "ecommerce_10k",
                "target_ref_db": "ecommerce_tmp_ref",
                "target_emb_db": "ecommerce_tmp_emb",
                "targets": ["references"],
            })
            assert r_mig.status_code == 409
    finally:
        migration_manager._state["status"] = prev_m
        loadtest_manager._state["status"] = prev_l


def test_recommendations_uses_real_v2_data(client: TestClient):
    r = client.get("/api/lab/recommendations")
    assert r.status_code == 200
    body = r.json()
    assert "v2.0" in body["source"]
    assert len(body["decision_matrix"]) == 4
    assert body["categories"]["disk_usage"]["winner"] == "references"
    assert any("5M" in c for c in body["caveats"])


def test_tidb_explain_parser_and_full_scan_detection():
    from app.services.indexes_service import (
        _is_full_scan_access_list,
        _parse_mysql_or_tidb_explain_rows,
    )

    # Format tabulaire TiDB
    tidb_rows = [
        ("TableReader_7", 10000.0, "root", "", "data:TableFullScan_6"),
        ("└─TableFullScan_6", 10000.0, "cop[tikv]", "table:commandes", "keep order:false"),
    ]
    tidb_cols = ["id", "estRows", "task", "access object", "operator info"]
    plan, access, idxs, est = _parse_mysql_or_tidb_explain_rows(tidb_rows, tidb_cols)
    assert len(plan["rows"]) == 2
    assert _is_full_scan_access_list(access) is True
    assert max(est) == 10000
    assert idxs == []

    # Format index TiDB
    tidb_idx_rows = [
        ("IndexLookUp_10", 50.0, "root", "", ""),
        ("├─IndexRangeScan_8", 50.0, "cop[tikv]", "table:commandes, index:idx_commandes_date(date_commande)", "range:[...]"),
    ]
    _, acc_idx, idxs_found, est_idx = _parse_mysql_or_tidb_explain_rows(tidb_idx_rows, tidb_cols)
    assert _is_full_scan_access_list(acc_idx) is False
    assert len(idxs_found) == 1
    assert max(est_idx) == 50


def test_db_status_survives_missing_innodb_buffer_pool_var():
    from unittest.mock import MagicMock
    from app.services.db_manager import get_live_status

    fake_cur = MagicMock()
    def _exec(sql, *args, **kwargs):
        if "innodb_buffer_pool_size" in sql:
            raise RuntimeError("Unknown system variable 'innodb_buffer_pool_size'")
        if "SELECT VERSION()" in sql:
            fake_cur.fetchone.return_value = ("8.0.11-TiDB-v8.1.0",)
        elif "SHOW DATABASES" in sql:
            fake_cur.fetchall.return_value = [("ecommerce_10k",)]
        elif "SHOW TABLES" in sql:
            fake_cur.fetchall.return_value = [("clients",), ("commandes",)]
    fake_cur.execute.side_effect = _exec
    fake_conn = MagicMock()
    fake_conn.cursor.return_value = fake_cur

    with patch("app.services.db_manager.get_mysql_server_connection", return_value=fake_conn), \
         patch("app.services.db_manager.get_mysql_entity_counts", return_value={"commandes": 10000}), \
         patch("app.services.db_manager.get_mongo_client", side_effect=RuntimeError("skip mongo")):
        st = get_live_status("10k")
        assert st["mysql"]["connected"] is True
        assert st["mysql"]["engine_label"] == "TiDB (MySQL-compatible)"
        assert st["mysql"]["buffer_pool_mib"] is None
        assert st["mysql"]["counts"]["commandes"] == 10000


def test_db_status_propagates_network_error_on_buffer_pool_query():
    import mysql.connector
    from unittest.mock import MagicMock
    from app.services.db_manager import get_live_status

    fake_cur = MagicMock()
    def _exec(sql, *args, **kwargs):
        if "innodb_buffer_pool_size" in sql:
            raise mysql.connector.OperationalError(msg="Lost connection to MySQL server", errno=2013)
        if "SELECT VERSION()" in sql:
            fake_cur.fetchone.return_value = ("8.0.36",)
    fake_cur.execute.side_effect = _exec
    fake_conn = MagicMock()
    fake_conn.cursor.return_value = fake_cur

    with patch("app.services.db_manager.get_mysql_server_connection", return_value=fake_conn), \
         patch("app.services.db_manager.get_mongo_client", side_effect=RuntimeError("skip mongo")):
        st = get_live_status("10k")
        assert st["mysql"]["connected"] is False
        assert "Lost connection" in (st["mysql"]["error"] or "")


def test_explain_propagates_network_error_and_falls_back_on_unsupported_json():
    import mysql.connector
    from unittest.mock import MagicMock
    from app.services.indexes_service import run_explain

    # 1. OperationalError / InterfaceError -> doit etre relancee sans fallback EXPLAIN
    for err in (
        mysql.connector.OperationalError(msg="Lost connection", errno=2013),
        mysql.connector.InterfaceError(msg="Can't connect", errno=2003),
    ):
        cur = MagicMock()
        cur.execute.side_effect = err
        conn = MagicMock()
        conn.cursor.return_value = cur
        with patch("app.services.indexes_service.get_mysql_connection", return_value=conn):
            with pytest.raises(type(err)):
                run_explain("mysql", "Q4", "10k")
            assert cur.execute.call_count == 1

    # 2. Erreur FORMAT=JSON non supporte (errno 1064) -> fallback EXPLAIN tabulaire
    cur2 = MagicMock()
    call_idx = {"n": 0}
    def _exec2(sql, *args, **kwargs):
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            raise mysql.connector.ProgrammingError(msg="You have an error in your SQL syntax near FORMAT=JSON", errno=1064)
        cur2.description = [("id",), ("estRows",), ("task",), ("access object",), ("operator info",)]
        cur2.fetchall.return_value = [("TableFullScan_6", 10000.0, "cop[tikv]", "table:paiements", "")]
    cur2.execute.side_effect = _exec2
    conn2 = MagicMock()
    conn2.cursor.return_value = cur2
    with patch("app.services.indexes_service.get_mysql_connection", return_value=conn2):
        res = run_explain("mysql", "Q4", "10k")
        assert res["explain_type"] == "EXPLAIN"
        assert res["has_full_scan"] is True
        assert cur2.execute.call_count == 2
