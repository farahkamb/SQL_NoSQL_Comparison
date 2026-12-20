"""Tests de validation technique (Phase 2) sans modification des bases."""

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from bson.decimal128 import Decimal128


ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common import mysql_config
from migration import mysql_to_mongodb, validate_data
from mongodb import config as mongo_config
from mongodb import queries_embedded, queries_references


class FakeCollection:
    """Collection factice qui capture le pipeline d'agregation."""

    def __init__(self):
        self.last_pipeline = None

    def aggregate(self, pipeline):
        self.last_pipeline = pipeline
        return []


class FakeDB:
    """Base factice retournant une FakeCollection pour chaque nom."""

    def __init__(self):
        self.collections = {}

    def __getattr__(self, name):
        if name not in self.collections:
            self.collections[name] = FakeCollection()
        return self.collections[name]


class TestMongoConfig(unittest.TestCase):
    def _run_with_env(self, env_vars, fn):
        with patch.dict(os.environ, env_vars, clear=True):
            with patch.object(mongo_config, "load_project_env"):
                return fn()

    def test_missing_uri_raises_without_silent_default(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run_with_env({}, mongo_config.get_mongo_uri)
        self.assertIn("MONGO_URI", str(ctx.exception))

    def test_conflicting_uris_raise_without_leaking_secret(self):
        secret_a = "mongodb://alice:SUPER_SECRET_1@host-a:27017/"
        secret_b = "mongodb://bob:SUPER_SECRET_2@host-b:27017/"
        with self.assertRaises(RuntimeError) as ctx:
            self._run_with_env(
                {"MONGO_URI": secret_a, "MONGODB_URI": secret_b},
                mongo_config.get_mongo_uri,
            )
        msg = str(ctx.exception)
        self.assertNotIn("SUPER_SECRET_1", msg)
        self.assertNotIn("SUPER_SECRET_2", msg)
        self.assertNotIn("alice", msg)

    def test_invalid_scheme_rejected_without_leaking_uri(self):
        bad_uri = "http://user:TOP_SECRET@example.com:27017/"
        with self.assertRaises(RuntimeError) as ctx:
            self._run_with_env({"MONGO_URI": bad_uri}, mongo_config.get_mongo_uri)
        self.assertNotIn("TOP_SECRET", str(ctx.exception))

    def test_whitespace_in_uri_rejected(self):
        with self.assertRaises(RuntimeError):
            self._run_with_env(
                {"MONGO_URI": "mongodb://localhost:27017/ bad"},
                mongo_config.get_mongo_uri,
            )

    def test_missing_host_rejected(self):
        with self.assertRaises(RuntimeError):
            self._run_with_env({"MONGO_URI": "mongodb://"}, mongo_config.get_mongo_uri)

    def test_valid_mongodb_and_srv_uris_accepted(self):
        for uri in [
            "mongodb://localhost:27017/?replicaSet=rs0",
            "mongodb+srv://cluster0.example.mongodb.net/",
        ]:
            self.assertEqual(
                self._run_with_env({"MONGO_URI": uri}, mongo_config.get_mongo_uri),
                uri,
            )

    def test_legacy_mongodb_uri_fallback_supported(self):
        uri = "mongodb://localhost:27017/"
        self.assertEqual(
            self._run_with_env({"MONGODB_URI": uri}, mongo_config.get_mongo_uri),
            uri,
        )

    def test_distinct_databases_required(self):
        env = {
            "MONGO_URI": "mongodb://localhost:27017/",
            "MONGO_DB_REFERENCES": "same_db",
            "MONGO_DB_EMBEDDED": "same_db",
        }
        with self.assertRaises(RuntimeError) as ctx:
            self._run_with_env(env, mongo_config.get_mongo_config)
        self.assertIn("distinctes", str(ctx.exception))

    def test_invalid_db_name_rejected(self):
        for bad_name in ["bad/name", "bad.name", "bad name", "a" * 64]:
            env = {
                "MONGO_URI": "mongodb://localhost:27017/",
                "MONGO_DB_REFERENCES": bad_name,
                "MONGO_DB_EMBEDDED": "valid_emb",
            }
            with self.assertRaises(RuntimeError):
                self._run_with_env(env, mongo_config.get_mongo_config)

    def test_valid_full_config(self):
        env = {
            "MONGO_URI": "mongodb://localhost:27017/",
            "MONGO_DB_REFERENCES": "ecommerce_references",
            "MONGO_DB_EMBEDDED": "ecommerce_embedded",
        }
        cfg = self._run_with_env(env, mongo_config.get_mongo_config)
        self.assertEqual(cfg.db_references, "ecommerce_references")
        self.assertEqual(cfg.db_embedded, "ecommerce_embedded")


class TestMySQLConfig(unittest.TestCase):
    def _run_with_env(self, env_vars, fn):
        with patch.dict(os.environ, env_vars, clear=True):
            with patch.object(mysql_config, "load_project_env"):
                return fn()

    def test_mysql_port_default_when_missing_or_empty(self):
        self.assertEqual(self._run_with_env({}, mysql_config.get_mysql_port), 3306)
        self.assertEqual(
            self._run_with_env({"MYSQL_PORT": "   "}, mysql_config.get_mysql_port),
            3306,
        )

    def test_mysql_port_valid_value(self):
        self.assertEqual(
            self._run_with_env({"MYSQL_PORT": "3307"}, mysql_config.get_mysql_port),
            3307,
        )

    def test_mysql_port_invalid_values(self):
        for bad in ["abc", "0", "-1", "70000"]:
            with self.assertRaises(ValueError):
                self._run_with_env({"MYSQL_PORT": bad}, mysql_config.get_mysql_port)

    def test_mysql_config_database_override(self):
        cfg = self._run_with_env(
            {"MYSQL_DATABASE": "ecommerce", "MYSQL_PORT": "3306"},
            lambda: mysql_config.get_mysql_config(database="ecommerce_10k", autocommit=True),
        )
        self.assertEqual(cfg["database"], "ecommerce_10k")
        self.assertTrue(cfg["autocommit"])
        self.assertEqual(cfg["port"], 3306)
        self.assertNotIn("ssl_ca", cfg)
        self.assertNotIn("ssl_verify_cert", cfg)
        self.assertNotIn("ssl_verify_identity", cfg)

    def test_mysql_ssl_optional_and_validation(self):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".pem", delete=False) as tf:
            ca_file = tf.name
        try:
            cfg_default_verify = self._run_with_env(
                {"MYSQL_SSL_CA": ca_file},
                lambda: mysql_config.get_mysql_config(database="ecommerce_10k"),
            )
            self.assertEqual(cfg_default_verify["ssl_ca"], ca_file)
            self.assertTrue(cfg_default_verify["ssl_verify_cert"])
            self.assertTrue(cfg_default_verify["ssl_verify_identity"])

            cfg_no_verify = self._run_with_env(
                {"MYSQL_SSL_CA": ca_file, "MYSQL_SSL_VERIFY": "false"},
                lambda: mysql_config.get_mysql_config(database="ecommerce_10k"),
            )
            self.assertEqual(cfg_no_verify["ssl_ca"], ca_file)
            self.assertFalse(cfg_no_verify["ssl_verify_cert"])
            self.assertFalse(cfg_no_verify["ssl_verify_identity"])

            with self.assertRaises(ValueError):
                self._run_with_env(
                    {"MYSQL_SSL_CA": ca_file, "MYSQL_SSL_VERIFY": "maybe"},
                    mysql_config.get_mysql_ssl_config,
                )

            with self.assertRaises(ValueError):
                self._run_with_env(
                    {"MYSQL_SSL_CA": str(Path(ca_file).with_name("missing_ca_bundle.pem"))},
                    mysql_config.get_mysql_ssl_config,
                )
        finally:
            Path(ca_file).unlink(missing_ok=True)


class TestMigrationAndValidationHelpers(unittest.TestCase):
    def test_convert_value_types(self):
        self.assertIsInstance(mysql_to_mongodb.convert_value(Decimal("12.34")), Decimal128)
        d = date(2026, 1, 15)
        self.assertEqual(
            mysql_to_mongodb.convert_value(d),
            datetime(2026, 1, 15, 0, 0),
        )
        dt = datetime(2026, 1, 15, 10, 30)
        self.assertEqual(mysql_to_mongodb.convert_value(dt), dt)

    def test_convert_row_primary_key_and_bool(self):
        doc = mysql_to_mongodb.convert_row(
            {"id_produit": 7, "prix": Decimal("99.90"), "actif": 1},
            primary_key="id_produit",
        )
        self.assertEqual(doc["_id"], 7)
        self.assertNotIn("id_produit", doc)
        self.assertIs(doc["actif"], True)
        self.assertIsInstance(doc["prix"], Decimal128)

    def test_normalize_and_compare_decimal128(self):
        expected = {"prix": Decimal("45.50"), "items": [{"total": Decimal("91.00")}]}
        actual = {"prix": Decimal128("45.50"), "items": [{"total": Decimal128("91.00")}]}
        self.assertTrue(validate_data.compare(expected, actual))

    def test_migration_cli_yes_requires_replace(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "migration" / "mysql_to_mongodb.py"), "--yes"],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--replace", proc.stderr)

    def test_migration_cli_invalid_batch_size(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "migration" / "mysql_to_mongodb.py"),
                "--batch-size",
                "0",
            ],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        self.assertNotEqual(proc.returncode, 0)

    def test_validate_cli_invalid_batch_size(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "migration" / "validate_data.py"),
                "--batch-size",
                "-5",
            ],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        self.assertNotEqual(proc.returncode, 0)


class TestQueryDefinitionsAndOrder(unittest.TestCase):
    def test_q5_deterministic_sort_in_mongodb_models(self):
        db_ref = FakeDB()
        queries_references.q5(db_ref)
        ref_sorts = [
            stage["$sort"]
            for stage in db_ref.lignes_commande.last_pipeline
            if "$sort" in stage
        ]
        self.assertEqual(ref_sorts, [{"quantite_vendue": -1, "_id": 1}])

        db_emb = FakeDB()
        queries_embedded.q5(db_emb)
        emb_sorts = [
            stage["$sort"]
            for stage in db_emb.commandes.last_pipeline
            if "$sort" in stage
        ]
        self.assertEqual(emb_sorts, [{"quantite_vendue": -1, "_id": 1}])

    def test_q5_deterministic_sort_in_mysql_queries(self):
        sql_file = (ROOT_DIR / "mysql" / "queries.sql").read_text(encoding="utf-8")
        self.assertIn("ORDER BY quantite_vendue DESC, p.id_produit ASC", sql_file)

    def test_all_ten_queries_exposed_in_both_mongo_models(self):
        for i in range(1, 11):
            self.assertTrue(callable(getattr(queries_references, f"q{i}")))
            self.assertTrue(callable(getattr(queries_embedded, f"q{i}")))


class TestImportsFromDifferentCwd(unittest.TestCase):
    def test_imports_and_cli_help_from_temp_dir(self):
        modules = [
            "common.mysql_config",
            "mongodb.config",
            "mongodb.indexes",
            "mongodb.queries_common",
            "mongodb.queries_references",
            "mongodb.queries_embedded",
            "mongodb.schema_references",
            "mongodb.schema_embedded",
            "mongodb.test_models",
            "migration.mysql_to_mongodb",
            "migration.validate_data",
            "benchmark.benchmark_mysql",
            "benchmark.benchmark_load",
            "benchmark.benchmark_mongodb",
            "benchmark.benchmark_storage",
            "benchmark.test_equivalence",
            "benchmark.test_updates",
        ]
        code = (
            f"import sys; sys.path.insert(0, {str(ROOT_DIR)!r}); "
            + "; ".join(f"__import__({m!r})" for m in modules)
            + "; print('IMPORTS_OK')"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = subprocess.run(
                [sys.executable, "-c", code],
                capture_output=True,
                text=True,
                cwd=tmpdir,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            self.assertIn("IMPORTS_OK", proc.stdout)

    def test_direct_script_execution_help_from_temp_dir(self):
        scripts = [
            ROOT_DIR / "migration" / "mysql_to_mongodb.py",
            ROOT_DIR / "migration" / "validate_data.py",
            ROOT_DIR / "benchmark" / "benchmark_mysql.py",
            ROOT_DIR / "benchmark" / "benchmark_mongodb.py",
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            for script in scripts:
                proc = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    capture_output=True,
                    text=True,
                    cwd=tmpdir,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    msg=f"{script.name} failed: {proc.stderr}",
                )


if __name__ == "__main__":
    unittest.main()
