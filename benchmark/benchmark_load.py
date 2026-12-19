
"""Progressive and reproducible MySQL read-only load tests."""

import csv
import math
import statistics
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.benchmark_mysql import (
    QUERIES,
    execute_read_query,
    get_connection,
    get_test_parameters,
)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

RAW_CSV = RESULTS_DIR / "benchmark_load.csv"
SUMMARY_CSV = RESULTS_DIR / "benchmark_load_summary.csv"

CONCURRENCY_LEVELS = [1, 5, 10]
QUERIES_TO_RUN = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"]


def percentile(values, percent):
    """Calculate a nearest-rank percentile."""
    ordered = sorted(values)
    if not ordered:
        return 0.0

    index = max(0, math.ceil(percent / 100 * len(ordered)) - 1)
    return ordered[index]


def get_query_parameters(query_name, params):
    if query_name == "Q1" or query_name == "Q7":
        return (params["id_client"],)

    if query_name == "Q2":
        return (params["id_commande"],)

    if query_name == "Q3":
        return (params["date_debut"], params["date_fin"])

    return None


def run_one_user(user_id, concurrency, params, barrier):
    """One simulated user executes Q1-Q8 using its own connection."""
    connection = None
    cursor = None
    results = []

    try:
        # Each simulated user owns a separate MySQL connection.
        connection = get_connection()
        cursor = connection.cursor()

        # Wait until all users are ready before starting the workload.
        barrier.wait(timeout=60)

        for query_name in QUERIES_TO_RUN:
            query_params = get_query_parameters(query_name, params)

            try:
                elapsed, row_count = execute_read_query(
                    cursor,
                    query_name,
                    QUERIES[query_name],
                    query_params,
                )

                results.append({
                    "concurrency": concurrency,
                    "user_id": user_id,
                    "query": query_name,
                    "execution_time_seconds": round(elapsed, 6),
                    "rows_returned": row_count,
                    "status": "SUCCESS",
                    "error": "",
                })

            except Exception as error:
                results.append({
                    "concurrency": concurrency,
                    "user_id": user_id,
                    "query": query_name,
                    "execution_time_seconds": 0,
                    "rows_returned": 0,
                    "status": "ERROR",
                    "error": str(error),
                })

    except Exception as error:
        # Prevent other workers from waiting forever if setup fails.
        barrier.abort()

        results.append({
            "concurrency": concurrency,
            "user_id": user_id,
            "query": "WORKER",
            "execution_time_seconds": 0,
            "rows_returned": 0,
            "status": "ERROR",
            "error": str(error),
        })

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()

    return results


def save_results(raw_results, summary_results):
    raw_fields = [
        "concurrency",
        "user_id",
        "query",
        "execution_time_seconds",
        "rows_returned",
        "status",
        "error",
    ]

    with open(RAW_CSV, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=raw_fields)
        writer.writeheader()
        writer.writerows(raw_results)

    summary_fields = [
        "concurrency",
        "query",
        "successful_requests",
        "failed_requests",
        "mean_seconds",
        "median_seconds",
        "p95_seconds",
        "min_seconds",
        "max_seconds",
        "throughput_requests_per_second",
        "total_wall_time_seconds",
    ]

    with open(SUMMARY_CSV, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_results)


def main():
    print("=" * 70)
    print("MYSQL PROGRESSIVE LOAD TEST")
    print("=" * 70)

    # Retrieve fixed parameters once, before the load tests.
    setup_connection = get_connection()
    setup_cursor = setup_connection.cursor()

    try:
        params = get_test_parameters(setup_cursor)
    finally:
        setup_cursor.close()
        setup_connection.close()

    print("\nTest parameters:")
    for key, value in params.items():
        print(f"{key}: {value}")

    raw_results = []
    summary_results = []

    for concurrency in CONCURRENCY_LEVELS:
        print("\n" + "-" * 70)
        print(f"TESTING CONCURRENCY: {concurrency} USER(S)")
        print("-" * 70)

        barrier = Barrier(concurrency + 1)

        wall_start = time.perf_counter()

        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [
                executor.submit(
                    run_one_user,
                    user_id,
                    concurrency,
                    params,
                    barrier,
                )
                for user_id in range(1, concurrency + 1)
            ]

            # Release all workers together after their connections are ready.
            try:
                barrier.wait(timeout=60)
            except Exception:
                barrier.abort()

            worker_results = []

            for future in futures:
                worker_results.extend(future.result())

        wall_time = time.perf_counter() - wall_start
        raw_results.extend(worker_results)

        successful = [
            row for row in worker_results
            if row["status"] == "SUCCESS"
        ]

        failed = [
            row for row in worker_results
            if row["status"] == "ERROR"
        ]

        all_times = [
            row["execution_time_seconds"]
            for row in successful
        ]

        throughput = (
            len(successful) / wall_time
            if wall_time > 0 else 0
        )

        print(f"Wall-clock time: {wall_time:.3f} seconds")
        print(f"Successful queries: {len(successful)}")
        print(f"Failed queries: {len(failed)}")
        print(f"Throughput: {throughput:.3f} queries/second")

        # Overall statistics for this concurrency level.
        if all_times:
            summary_results.append({
                "concurrency": concurrency,
                "query": "ALL",
                "successful_requests": len(successful),
                "failed_requests": len(failed),
                "mean_seconds": round(statistics.mean(all_times), 6),
                "median_seconds": round(statistics.median(all_times), 6),
                "p95_seconds": round(percentile(all_times, 95), 6),
                "min_seconds": round(min(all_times), 6),
                "max_seconds": round(max(all_times), 6),
                "throughput_requests_per_second": round(throughput, 6),
                "total_wall_time_seconds": round(wall_time, 6),
            })

        # Statistics for each individual query.
        grouped = defaultdict(list)

        for row in successful:
            grouped[row["query"]].append(
                row["execution_time_seconds"]
            )

        for query_name in QUERIES_TO_RUN:
            times = grouped[query_name]

            query_errors = sum(
                1 for row in failed
                if row["query"] == query_name
            )

            if not times:
                continue

            summary_results.append({
                "concurrency": concurrency,
                "query": query_name,
                "successful_requests": len(times),
                "failed_requests": query_errors,
                "mean_seconds": round(statistics.mean(times), 6),
                "median_seconds": round(statistics.median(times), 6),
                "p95_seconds": round(percentile(times, 95), 6),
                "min_seconds": round(min(times), 6),
                "max_seconds": round(max(times), 6),
                "throughput_requests_per_second": "",
                "total_wall_time_seconds": round(wall_time, 6),
            })

    save_results(raw_results, summary_results)

    print("\n" + "=" * 70)
    print("LOAD TEST COMPLETED")
    print("=" * 70)
    print(f"Raw results: {RAW_CSV}")
    print(f"Summary: {SUMMARY_CSV}")


if __name__ == "__main__":
    main()

