"""Tests automatises du backend FastAPI (TestClient + donnees reelles + securite)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402
from app.services.data_loader import (  # noqa: E402
    DataLoadError,
    read_csv_rows,
    read_json_file,
    read_markdown_safe,
    to_optional_bool,
    to_optional_float,
    to_optional_int,
)


@pytest.fixture(scope="module")
def client():
    application = create_app()
    with TestClient(application) as test_client:
        yield test_client


# ----------------------------------------------------------------------
# 1. Health & Overview & Volumes (valeurs de reference reelles)
# ----------------------------------------------------------------------

def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data_loaded"] is True
    assert body["volumes_available"] == [10000, 100000, 1000000]
    assert body["total_benchmark_executions"] == 1500
    assert body["total_errors"] == 0


def test_overview_kpis_and_anomaly(client: TestClient):
    res = client.get("/api/overview")
    assert res.status_code == 200
    body = res.json()
    kpis = body["kpis"]
    assert kpis["total_executions"] == 1500
    assert kpis["total_errors"] == 0
    assert kpis["volumes_tested"] == 3
    assert kpis["equivalence_passed"] == 24
    assert kpis["equivalence_total"] == 24
    assert kpis["validation_all_passed"] is True

    anomalies = [h for h in body["highlights_1m"] if h["kind"] == "anomaly" and h["query_id"] == "Q4"]
    assert len(anomalies) == 1
    assert anomalies[0]["model"] == "embedded"
    assert anomalies[0]["mean_ms"] == pytest.approx(207985.949, rel=1e-4)


def test_volumes_protocol_differences_and_equivalence(client: TestClient):
    res = client.get("/api/volumes")
    assert res.status_code == 200
    vols = {v["volume_orders"]: v for v in res.json()["volumes"]}
    assert set(vols.keys()) == {10000, 100000, 1000000}

    assert vols[10000]["warmups"] == 3 and vols[10000]["repetitions"] == 20
    assert vols[100000]["warmups"] == 3 and vols[100000]["repetitions"] == 20
    assert vols[1000000]["warmups"] == 2 and vols[1000000]["repetitions"] == 10

    for v in vols.values():
        assert v["equivalence_passed"] == 8
        assert v["equivalence_total"] == 8
        assert v["validation"]["all_passed"] is True

    assert vols[10000]["validation"]["scope"] == "full_doc_by_doc"
    assert vols[100000]["validation"]["scope"] == "full_doc_by_doc"
    assert "stratified_1000_order_sample" in vols[1000000]["validation"]["scope"]


# ----------------------------------------------------------------------
# 2. Benchmarks & Queries & Filters
# ----------------------------------------------------------------------

def test_benchmarks_filter_q4_1m(client: TestClient):
    res = client.get("/api/benchmarks", params={"volume": 1000000, "query_id": "Q4"})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 3
    by_model = {r["model"]: r for r in body["data"]}
    assert by_model["embedded"]["mean_ms"] == pytest.approx(207985.949, rel=1e-4)
    assert by_model["embedded"]["anomaly_note"] is not None
    assert isinstance(by_model["mysql"]["params_json"], dict)


def test_benchmarks_filter_model_and_raw(client: TestClient):
    res = client.get(
        "/api/benchmarks",
        params={"volume": 10000, "model": "mysql", "include_raw": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 10
    assert body["raw_count"] == 200
    assert all(r["model"] == "mysql" for r in body["data"])


def test_benchmarks_by_volume_and_404(client: TestClient):
    res = client.get("/api/benchmarks/100000", params={"model": "embedded"})
    assert res.status_code == 200
    body = res.json()
    assert body["volume"]["volume_orders"] == 100000
    assert body["count"] == 10

    assert client.get("/api/benchmarks/999").status_code == 404


def test_benchmarks_invalid_params(client: TestClient):
    assert client.get("/api/benchmarks", params={"volume": 500}).status_code == 400
    assert client.get("/api/benchmarks", params={"model": "postgres"}).status_code == 400
    assert client.get("/api/benchmarks", params={"query_id": "Q99"}).status_code == 400
    assert client.get("/api/benchmarks", params={"metric": "bad"}).status_code == 400


def test_queries_catalog(client: TestClient):
    res = client.get("/api/queries")
    assert res.status_code == 200
    assert res.json()["count"] == 10

    agg = client.get("/api/queries", params={"category": "aggregation"})
    assert agg.status_code == 200
    assert [q["query_id"] for q in agg.json()["data"]] == ["Q4", "Q5", "Q6"]


# ----------------------------------------------------------------------
# 3. Storage
# ----------------------------------------------------------------------

def test_storage_1m_values_and_null_logical_mysql(client: TestClient):
    res = client.get("/api/storage", params={"volume": 1000000, "include_details": True})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 3
    assert "Snappy" in body["caveat"] or "snappy" in body["caveat"].lower() or "compresse" in body["caveat"].lower()
    assert len(body["details"]) == 21

    by_model = {r["model"]: r for r in body["data"]}
    assert by_model["mysql"]["total_mib"] == pytest.approx(539.859375, rel=1e-4)
    assert by_model["mysql"]["logical_bytes"] is None
    assert by_model["mysql"]["logical_mib"] is None
    assert by_model["references"]["total_mib"] == pytest.approx(425.804688, rel=1e-4)
    assert by_model["embedded"]["total_mib"] == pytest.approx(500.476562, rel=1e-4)
    assert by_model["embedded"]["logical_mib"] == pytest.approx(793.686094, rel=1e-4)


# ----------------------------------------------------------------------
# 4. Ingestion (distinction & source de validation 1M)
# ----------------------------------------------------------------------

def test_ingestion_1m_validation_source(client: TestClient):
    res = client.get("/api/ingestion", params={"volume": 1000000})
    assert res.status_code == 200
    body = res.json()
    assert all(r["sgbd"] == "MongoDB" for r in body["data"])
    val_rows = [r for r in body["data"] if r["stage"] == "validation_integrity"]
    assert len(val_rows) == 1
    assert val_rows[0]["source_file"].endswith("mongodb_validation_report.json")
    assert val_rows[0]["duration_seconds"] == pytest.approx(66.644578, rel=1e-4)

    res_inv = client.get("/api/ingestion", params={"model": "oracle"})
    assert res_inv.status_code == 400


# ----------------------------------------------------------------------
# 5. Explain plans
# ----------------------------------------------------------------------

def test_explain_q4_1m_and_null_fields(client: TestClient):
    res = client.get(
        "/api/explain",
        params={"volume": 1000000, "query_id": "Q4", "include_raw_plan": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 3
    by_model = {r["model"]: r for r in body["data"]}
    assert by_model["mysql"]["keys_examined"] is None
    assert by_model["mysql"]["has_full_scan"] is True
    assert by_model["embedded"]["keys_examined"] == 849426
    assert by_model["embedded"]["docs_or_rows_examined"] == 849426
    assert "1000000" in body["raw_plans"]

    # MySQL Q9/Q10 : pas d'execution time reel (EXPLAIN JSON uniquement)
    q9 = client.get("/api/explain", params={"volume": 1000000, "model": "mysql", "query_id": "Q9"})
    assert q9.status_code == 200
    assert q9.json()["data"][0]["actual_exec_time_ms"] is None
    assert q9.json()["data"][0]["metric_kind"] == "explain_json_only"


# ----------------------------------------------------------------------
# 6. Scaling
# ----------------------------------------------------------------------

def test_scaling_series_and_ratios(client: TestClient):
    res = client.get("/api/scaling", params={"model": "embedded", "metric": "mean_ms"})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 10
    q4 = next(s for s in body["data"] if s["query_id"] == "Q4")
    assert len(q4["points"]) == 3
    assert q4["ratio_1M_vs_100k"] > 200


# ----------------------------------------------------------------------
# 7. Reports security & Historical isolation
# ----------------------------------------------------------------------

def test_reports_whitelist_and_traversal_blocked(client: TestClient):
    listing = client.get("/api/reports")
    assert listing.status_code == 200
    slugs = [r["slug"] for r in listing.json()["reports"]]
    assert "bilan_v2" in slugs and "protocol_v2" in slugs

    doc = client.get("/api/reports", params={"slug": "bilan_v2"})
    assert doc.status_code == 200
    assert "22 704 056 302,31" in doc.json()["content_markdown"]

    for evil in ["../../.env", ".env", "../README.md", "C:/Windows/win.ini"]:
        assert client.get("/api/reports", params={"slug": evil}).status_code == 404


def test_historical_v1_isolated(client: TestClient):
    res = client.get("/api/historical", params={"type": "10k_v1"})
    assert res.status_code == 200
    body = res.json()
    assert body["protocol_version"] == "v1_historical_non_harmonized"
    assert body["count"] == 10

    load = client.get("/api/historical", params={"type": "1m_load_v1"})
    assert load.status_code == 200
    assert load.json()["count"] > 0

    assert client.get("/api/historical", params={"type": "unknown"}).status_code == 404


# ----------------------------------------------------------------------
# 8. Unit tests for data_loader (BOM, missing files, conversions)
# ----------------------------------------------------------------------

def test_loader_utf8_bom_and_conversions(tmp_path: Path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("a,b,c\n42.0,,True\n", encoding="utf-8-sig")
    rows = read_csv_rows(csv_file)
    assert len(rows) == 1
    assert to_optional_int(rows[0]["a"]) == 42
    assert to_optional_float(rows[0]["b"]) is None
    assert to_optional_bool(rows[0]["c"]) is True


def test_loader_missing_files_and_traversal(tmp_path: Path):
    with pytest.raises(DataLoadError):
        read_csv_rows(tmp_path / "missing.csv")
    with pytest.raises(DataLoadError):
        read_json_file(tmp_path / "missing.json")
    with pytest.raises(DataLoadError):
        read_markdown_safe(tmp_path, "../secret.txt")
