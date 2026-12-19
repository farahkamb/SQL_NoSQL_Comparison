"""Tests unitaires pour les extensions MongoDB v2.0 (explain, ingestion, CLI)."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark import benchmark_explain


class TestMongoExplainParser(unittest.TestCase):
    def test_extract_stats_from_root_execution_stats(self):
        sample = {
            "queryPlanner": {
                "winningPlan": {
                    "stage": "FETCH",
                    "inputStage": {
                        "stage": "IXSCAN",
                        "indexName": "idx_emb_client_date",
                    },
                }
            },
            "executionStats": {
                "nReturned": 23,
                "executionTimeMillis": 2,
                "totalKeysExamined": 23,
                "totalDocsExamined": 23,
            },
        }
        stages, indexes, k_ex, d_ex, n_ret, ms = benchmark_explain._extract_mongo_stats(sample)
        self.assertIn("FETCH", stages)
        self.assertIn("IXSCAN", stages)
        self.assertEqual(indexes, ["idx_emb_client_date"])
        self.assertEqual((k_ex, d_ex, n_ret, ms), (23, 23, 23, 2.0))

    def test_extract_stats_from_cursor_stages_aggregate(self):
        sample = {
            "stages": [
                {
                    "$cursor": {
                        "queryPlanner": {
                            "winningPlan": {
                                "stage": "COLLSCAN",
                            }
                        },
                        "executionStats": {
                            "nReturned": 10000,
                            "executionTimeMillis": 41,
                            "totalKeysExamined": 0,
                            "totalDocsExamined": 10000,
                        },
                    }
                },
                {
                    "$group": {
                        "executionTimeMillisEstimate": 12,
                    }
                },
                {
                    "$sort": {
                        "executionTimeMillisEstimate": 13,
                    }
                },
            ]
        }
        stages, indexes, k_ex, d_ex, n_ret, ms = benchmark_explain._extract_mongo_stats(sample)
        self.assertIn("COLLSCAN", stages)
        self.assertIn("$group", stages)
        self.assertIn("$sort", stages)
        self.assertEqual(indexes, [])
        self.assertEqual((k_ex, d_ex, n_ret), (0, 10000, 10000))
        self.assertEqual(ms, 41.0)


class TestMongoV2CLIs(unittest.TestCase):
    def test_scripts_support_database_override_flags(self):
        checks = [
            (["mongodb/schema_references.py", "--help"], "--database"),
            (["mongodb/schema_embedded.py", "--help"], "--database"),
            (["mongodb/indexes.py", "--help"], "--db-references"),
            (["migration/mysql_to_mongodb.py", "--help"], "--metrics-json"),
            (["migration/validate_data.py", "--help"], "--output-json"),
            (["benchmark/run_protocol.py", "--help"], "--db-embedded"),
            (["benchmark/benchmark_storage_v2.py", "--help"], "--db-references"),
            (["benchmark/benchmark_explain.py", "--help"], "--db-embedded"),
            (["benchmark/benchmark_mongo_ingestion.py", "--help"], "--skip-full-validation"),
        ]
        for args, expected_flag in checks:
            proc = subprocess.run(
                [sys.executable, str(ROOT_DIR / args[0]), *args[1:]],
                capture_output=True,
                text=True,
                cwd=str(ROOT_DIR),
            )
            self.assertEqual(proc.returncode, 0, msg=f"{args[0]}: {proc.stderr}")
            self.assertIn(expected_flag, proc.stdout, msg=f"Missing {expected_flag} in {args[0]}")


if __name__ == "__main__":
    unittest.main()
