"""Tests unitaires pour les modules du protocole harmonise v2.0 (Phase 3)."""

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark import protocol


class TestProtocolHelpers(unittest.TestCase):
    def test_percentile_nearest_rank(self):
        vals = [10.0, 20.0, 30.0, 40.0, 50.0]
        self.assertEqual(protocol.percentile(vals, 50), 30.0)
        self.assertEqual(protocol.percentile(vals, 95), 50.0)
        self.assertEqual(protocol.percentile(vals, 100), 50.0)

    def test_percentile_rejects_empty_and_invalid(self):
        with self.assertRaises(ValueError):
            protocol.percentile([], 95)
        with self.assertRaises(ValueError):
            protocol.percentile([1.0], 0)
        with self.assertRaises(ValueError):
            protocol.percentile([1.0], 101)

    def test_summarize_durations(self):
        stats = protocol.summarize_durations([1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(stats["mean_ms"], 3.0)
        self.assertEqual(stats["median_ms"], 3.0)
        self.assertEqual(stats["min_ms"], 1.0)
        self.assertEqual(stats["max_ms"], 5.0)
        self.assertEqual(stats["p95_ms"], 5.0)
        self.assertGreater(stats["std_dev_ms"], 0)

    def test_sanitize_error_redacts_mongo_uri(self):
        msg = "Failed connecting to mongodb+srv://admin:SECRET@cluster.example.net/db"
        sanitized = protocol.sanitize_error(msg)
        self.assertNotIn("SECRET", sanitized)
        self.assertNotIn("admin", sanitized)
        self.assertIn("[REDACTED]", sanitized)

    def test_ensure_safe_output_dir_blocks_historical_dirs(self):
        for forbidden in [
            protocol.RESULTS_ROOT,
            protocol.RESULTS_ROOT / "10000_orders",
            protocol.RESULTS_ROOT / "1000000_orders",
        ]:
            with self.assertRaises(ValueError):
                protocol.ensure_safe_output_dir(forbidden)

    def test_ensure_safe_output_dir_allows_new_subdir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "10000_orders" / "v2_harmonized"
            resolved = protocol.ensure_safe_output_dir(target)
            self.assertTrue(resolved.exists())

    def test_serialize_params_handles_datetime_and_decimal(self):
        raw = {
            "id_client": 5,
            "date_debut": datetime(2025, 1, 1, 12, 0),
            "nouveau_prix": Decimal("19.99"),
        }
        out = protocol.serialize_params(raw)
        self.assertIn("2025-01-01 12:00:00", out)
        self.assertIn("19.99", out)

    def test_phase3_scripts_help_cli(self):
        for script in [
            "benchmark/run_protocol.py",
            "benchmark/benchmark_ingestion.py",
            "benchmark/benchmark_storage_v2.py",
            "benchmark/benchmark_explain.py",
        ]:
            proc = subprocess.run(
                [sys.executable, str(ROOT_DIR / script), "--help"],
                capture_output=True,
                text=True,
                cwd=str(ROOT_DIR),
            )
            self.assertEqual(proc.returncode, 0, msg=f"{script}: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
