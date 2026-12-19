"""Analyse et generation des tableaux et graphiques comparatifs (donnees reelles uniquement).

Distingue strictement :
- Les resultats harmonises du protocole v2.0 (<volume>_orders/v2_harmonized/).
- Les resultats historiques v1 (10000_orders/ et 1000000_orders/).
Ne melange jamais deux protocoles et ne fabrique jamais de point manquant.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT_DIR / "benchmark" / "results"
TABLES_DIR = ROOT_DIR / "reports" / "tables"
FIGURES_DIR = ROOT_DIR / "reports" / "figures"

QUERY_ORDER = [f"Q{i}" for i in range(1, 11)]


def _ensure_dirs() -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def analyze_v2_queries() -> pd.DataFrame | None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/queries_summary.csv"))
    if not files:
        print("[INFO] Aucun fichier v2_harmonized/queries_summary.csv trouve.")
        return None
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df = df.sort_values(["volume_orders", "model", "query_id"], key=lambda s: s.map(
        {q: i for i, q in enumerate(QUERY_ORDER)}
    ) if s.name == "query_id" else s)
    df.to_csv(TABLES_DIR / "v2_queries_summary_all_volumes.csv", index=False, encoding="utf-8-sig")

    # Graphique MySQL v2 par volume (echelle log)
    mysql_df = df[df["model"] == "mysql"].copy()
    volumes = sorted(mysql_df["volume_orders"].unique())
    if volumes:
        fig, ax = plt.subplots(figsize=(12, 6))
        x = np.arange(len(QUERY_ORDER))
        width = 0.8 / len(volumes)
        palette = ["#2b6cb0", "#dd6b20", "#c53030", "#2f855a"]
        for i, vol in enumerate(volumes):
            sub = mysql_df[mysql_df["volume_orders"] == vol].set_index("query_id")
            means = [float(sub.loc[q, "mean_ms"]) if q in sub.index else np.nan for q in QUERY_ORDER]
            label = f"{vol:,} commandes".replace(",", " ")
            bars = ax.bar(
                x + (i - (len(volumes) - 1) / 2) * width,
                means,
                width,
                label=label,
                color=palette[i % len(palette)],
                alpha=0.92,
            )
            for bar, val in zip(bars, means):
                if not np.isnan(val) and val > 0:
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        val * 1.08,
                        f"{val:.1f}" if val >= 1 else f"{val:.2f}",
                        ha="center",
                        va="bottom",
                        fontsize=6.5,
                        rotation=90,
                    )
        ax.set_yscale("log")
        ax.set_xticks(x)
        ax.set_xticklabels(QUERY_ORDER, fontsize=10, fontweight="bold")
        ax.set_ylabel("Temps moyen d'execution (ms, echelle logarithmique)")
        ax.set_title(
            "MySQL (InnoDB) — Latence moyenne Q1–Q10 selon le volume (Protocole harmonise v2.0)",
            fontsize=12,
            fontweight="bold",
            pad=14,
        )
        ax.grid(axis="y", which="both", linestyle="--", alpha=0.35)
        ax.legend(title="Volume")
        plt.tight_layout()
        fig.savefig(FIGURES_DIR / "v2_mysql_query_latency_by_volume.png", dpi=150)
        plt.close(fig)
        print("[OK] Graphique v2_mysql_query_latency_by_volume.png")
    return df


def analyze_v2_storage() -> pd.DataFrame | None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/storage_summary.csv"))
    if not files:
        print("[INFO] Aucun fichier v2_harmonized/storage_summary.csv trouve.")
        return None
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df = df.sort_values(["volume_orders", "model"])
    df.to_csv(TABLES_DIR / "v2_storage_summary_all_volumes.csv", index=False, encoding="utf-8-sig")

    mysql_df = df[df["model"] == "mysql"].sort_values("volume_orders")
    if not mysql_df.empty:
        labels = [f"{int(v):,}\ncmd".replace(",", " ") for v in mysql_df["volume_orders"]]
        data_mib = mysql_df["data_mib"].astype(float).values
        idx_mib = mysql_df["index_mib"].astype(float).values
        bpo = mysql_df["bytes_per_order"].astype(float).values

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        x = np.arange(len(labels))
        ax1.bar(x, data_mib, label="Donnees (InnoDB)", color="#2b6cb0")
        ax1.bar(x, idx_mib, bottom=data_mib, label="Index (InnoDB)", color="#ed8936")
        for xi, d, idx in zip(x, data_mib, idx_mib):
            ax1.text(xi, d + idx + max(data_mib + idx) * 0.02, f"{d + idx:.1f} MiB", ha="center", fontsize=8.5, fontweight="bold")
        ax1.set_xticks(x)
        ax1.set_xticklabels(labels)
        ax1.set_ylabel("Espace alloue non compresse (MiB)")
        ax1.set_title("Stockage total MySQL (Donnees + Index)")
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        ax1.legend()

        ax2.bar(x, bpo, color="#319795", width=0.55)
        for xi, val in zip(x, bpo):
            ax2.text(xi, val + max(bpo) * 0.02, f"{val:.1f} B", ha="center", fontsize=8.5, fontweight="bold")
        ax2.set_xticks(x)
        ax2.set_xticklabels(labels)
        ax2.set_ylabel("Octets par commande")
        ax2.set_title("Cout moyen de stockage par commande")
        ax2.grid(axis="y", linestyle="--", alpha=0.35)

        fig.suptitle(
            "MySQL (InnoDB, non compresse) — Evolution du stockage (Protocole v2.0)",
            fontsize=12,
            fontweight="bold",
        )
        plt.tight_layout()
        fig.savefig(FIGURES_DIR / "v2_mysql_storage_by_volume.png", dpi=150)
        plt.close(fig)
        print("[OK] Graphique v2_mysql_storage_by_volume.png")
    return df


def analyze_v2_ingestion() -> pd.DataFrame | None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/ingestion_mysql.csv"))
    if not files:
        print("[INFO] Aucun fichier v2_harmonized/ingestion_mysql.csv trouve.")
        return None
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df = df.sort_values(["volume_orders", "stage"])
    df.to_csv(TABLES_DIR / "v2_ingestion_summary.csv", index=False, encoding="utf-8-sig")

    volumes = sorted(df["volume_orders"].unique())
    stage_order = [
        ("schema_preparation", "Schema"),
        ("data_generation_and_load", "Gen. + Chargement"),
        ("index_creation", "Indexation"),
        ("analyze_tables", "ANALYZE TABLE"),
        ("validation_integrity", "Validation"),
    ]
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(stage_order))
    width = 0.8 / len(volumes)
    palette = ["#2b6cb0", "#dd6b20", "#c53030"]
    for i, vol in enumerate(volumes):
        sub = df[df["volume_orders"] == vol].set_index("stage")
        vals = [float(sub.loc[s, "duration_seconds"]) if s in sub.index else 0.0 for s, _ in stage_order]
        bars = ax.bar(
            x + (i - (len(volumes) - 1) / 2) * width,
            vals,
            width,
            label=f"{int(vol):,} commandes".replace(",", " "),
            color=palette[i % len(palette)],
        )
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val * 1.03 + 0.01,
                f"{val:.2f}s",
                ha="center",
                va="bottom",
                fontsize=8,
            )
    ax.set_xticks(x)
    ax.set_xticklabels([label for _, label in stage_order], fontsize=10)
    ax.set_ylabel("Duree (secondes)")
    ax.set_title("MySQL — Duree des etapes d'ingestion separees (Protocole v2.0)", fontsize=12, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(title="Volume")
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / "v2_mysql_ingestion_breakdown.png", dpi=150)
    plt.close(fig)
    print("[OK] Graphique v2_mysql_ingestion_breakdown.png")
    return df


def analyze_v2_explain() -> None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/explain_summary.csv"))
    if not files:
        print("[INFO] Aucun fichier v2_harmonized/explain_summary.csv trouve.")
        return
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df.to_csv(TABLES_DIR / "v2_explain_summary_all_volumes.csv", index=False, encoding="utf-8-sig")
    print("[OK] Tableau v2_explain_summary_all_volumes.csv")


def analyze_historical_v1() -> None:
    # 10k historique : MySQL vs MongoDB references vs MongoDB embedded (protocole v1)
    mysql_10k_path = RESULTS_DIR / "10000_orders" / "benchmark_mysql_summary.csv"
    mongo_10k_path = RESULTS_DIR / "10000_orders" / "mongodb_summary.csv"
    if mysql_10k_path.exists() and mongo_10k_path.exists():
        my_df = pd.read_csv(mysql_10k_path)
        mo_df = pd.read_csv(mongo_10k_path)
        mo_idx = mo_df[mo_df["scenario"] == "avec_index"].copy()

        rows = []
        for q in QUERY_ORDER:
            m_row = my_df[my_df["query"] == q]
            r_row = mo_idx[(mo_idx["model"] == "references") & (mo_idx["query"] == q)]
            e_row = mo_idx[(mo_idx["model"] == "embedded") & (mo_idx["query"] == q)]
            rows.append({
                "protocol": "v1_historical_non_harmonized",
                "volume_orders": 10000,
                "query_id": q,
                "mysql_mean_ms": round(float(m_row["mean_seconds"].iloc[0]) * 1000, 3) if not m_row.empty else np.nan,
                "mongo_ref_with_idx_mean_ms": round(float(r_row["mean_ms"].iloc[0]), 3) if not r_row.empty else np.nan,
                "mongo_emb_with_idx_mean_ms": round(float(e_row["mean_ms"].iloc[0]), 3) if not e_row.empty else np.nan,
            })
        comp_df = pd.DataFrame(rows)
        comp_df.to_csv(TABLES_DIR / "historical_v1_10k_three_models.csv", index=False, encoding="utf-8-sig")

        fig, ax = plt.subplots(figsize=(12, 6))
        x = np.arange(len(QUERY_ORDER))
        w = 0.26
        ax.bar(x - w, comp_df["mysql_mean_ms"], w, label="MySQL (v1, apres index)", color="#2b6cb0")
        ax.bar(x, comp_df["mongo_ref_with_idx_mean_ms"], w, label="MongoDB references (v1, avec index)", color="#2f855a")
        ax.bar(x + w, comp_df["mongo_emb_with_idx_mean_ms"], w, label="MongoDB embedded (v1, avec index)", color="#805ad5")
        ax.set_yscale("log")
        ax.set_xticks(x)
        ax.set_xticklabels(QUERY_ORDER, fontsize=10, fontweight="bold")
        ax.set_ylabel("Temps moyen (ms, echelle logarithmique)")
        ax.set_title(
            "Comparaison HISTORIQUE v1 (10 000 cmd) — 3 modeles\n"
            "(Protocole v1 non harmonise : parametres Q1/Q3/Q7 et perimetre Q9/Q10 differents)",
            fontsize=11,
            fontweight="bold",
        )
        ax.grid(axis="y", which="both", linestyle="--", alpha=0.35)
        ax.legend()
        plt.tight_layout()
        fig.savefig(FIGURES_DIR / "historical_v1_10k_three_models_comparison.png", dpi=150)
        plt.close(fig)
        print("[OK] Graphique historical_v1_10k_three_models_comparison.png")

    # 1M historique : test de charge MySQL (1/5/10 utilisateurs)
    load_path = RESULTS_DIR / "1000000_orders" / "benchmark_load_summary.csv"
    if load_path.exists():
        ld = pd.read_csv(load_path)
        all_rows = ld[ld["query"] == "ALL"].sort_values("concurrency")
        if not all_rows.empty:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8))
            conc = [str(int(c)) for c in all_rows["concurrency"]]
            ax1.bar(conc, all_rows["throughput_requests_per_second"], color="#2b6cb0", width=0.5)
            ax1.set_xlabel("Utilisateurs simultanes")
            ax1.set_ylabel("Debit (requetes/s)")
            ax1.set_title("Debit global (Q1–Q8)")
            ax1.grid(axis="y", linestyle="--", alpha=0.35)

            ax2.bar(conc, all_rows["p95_seconds"], color="#c53030", width=0.5)
            ax2.set_xlabel("Utilisateurs simultanes")
            ax2.set_ylabel("Latence P95 (secondes)")
            ax2.set_title("Latence P95 (Q1–Q8)")
            ax2.grid(axis="y", linestyle="--", alpha=0.35)

            fig.suptitle(
                "HISTORIQUE v1 — Test de charge MySQL a 1 000 000 commandes (lecture Q1–Q8)",
                fontsize=11,
                fontweight="bold",
            )
            plt.tight_layout()
            fig.savefig(FIGURES_DIR / "historical_v1_1m_mysql_load_concurrency.png", dpi=150)
            plt.close(fig)
            print("[OK] Graphique historical_v1_1m_mysql_load_concurrency.png")


def main() -> int:
    _ensure_dirs()
    analyze_v2_queries()
    analyze_v2_storage()
    analyze_v2_ingestion()
    analyze_v2_explain()
    analyze_historical_v1()
    print(f"\nAnalyse terminee. Tableaux : {TABLES_DIR} | Figures : {FIGURES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
