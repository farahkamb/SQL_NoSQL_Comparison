"""Analyse et generation des tableaux et graphiques comparatifs (donnees reelles uniquement).

Distingue strictement :
- Les campagnes harmonisees 3 modeles v2.0 (<volume>_orders/v2_harmonized/three_models/).
- Les campagnes MySQL-only v2.0 (<volume>_orders/v2_harmonized/).
- Les resultats historiques v1 (10000_orders/ et 1000000_orders/).
Ne melange jamais deux protocoles et ne fabrique jamais de point manquant.
"""

from __future__ import annotations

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
MODEL_ORDER = ["mysql", "references", "embedded"]
MODEL_LABELS = {
    "mysql": "MySQL (InnoDB)",
    "references": "MongoDB references",
    "embedded": "MongoDB embedded",
}
MODEL_COLORS = {
    "mysql": "#2b6cb0",
    "references": "#2f855a",
    "embedded": "#805ad5",
}


def _ensure_dirs() -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def _format_vol(v: int) -> str:
    if v >= 1_000_000:
        return f"{v // 1_000_000}M"
    if v >= 1_000:
        return f"{v // 1_000}k"
    return str(v)


def analyze_three_models_queries() -> pd.DataFrame | None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/three_models/queries_summary.csv"))
    if not files:
        print("[INFO] Aucun fichier three_models/queries_summary.csv trouve.")
        return None

    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    q_rank = {q: i for i, q in enumerate(QUERY_ORDER)}
    m_rank = {m: i for i, m in enumerate(MODEL_ORDER)}
    df["_qr"] = df["query_id"].map(q_rank)
    df["_mr"] = df["model"].map(m_rank)
    df = df.sort_values(["volume_orders", "_qr", "_mr"]).drop(columns=["_qr", "_mr"])
    df.to_csv(TABLES_DIR / "v2_three_models_queries_all_volumes.csv", index=False, encoding="utf-8-sig")
    print(f"[OK] Tableau v2_three_models_queries_all_volumes.csv ({len(df)} lignes)")

    volumes = sorted(df["volume_orders"].unique())
    for vol in volumes:
        sub = df[df["volume_orders"] == vol]
        fig, ax = plt.subplots(figsize=(13, 6))
        x = np.arange(len(QUERY_ORDER))
        w = 0.26
        for idx, model in enumerate(MODEL_ORDER):
            msub = sub[sub["model"] == model].set_index("query_id")
            means = [float(msub.loc[q, "mean_ms"]) if q in msub.index and pd.notna(msub.loc[q, "mean_ms"]) else np.nan for q in QUERY_ORDER]
            bars = ax.bar(
                x + (idx - 1) * w,
                means,
                w,
                label=MODEL_LABELS[model],
                color=MODEL_COLORS[model],
                alpha=0.92,
            )
            for bar, val in zip(bars, means):
                if not np.isnan(val) and val > 0:
                    label_txt = f"{val:.0f}" if val >= 100 else (f"{val:.1f}" if val >= 1 else f"{val:.2f}")
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        val * 1.07,
                        label_txt,
                        ha="center",
                        va="bottom",
                        fontsize=6.5,
                        rotation=90,
                    )
        ax.set_yscale("log")
        ax.set_xticks(x)
        ax.set_xticklabels(QUERY_ORDER, fontsize=10, fontweight="bold")
        ax.set_ylabel("Temps moyen (ms, echelle logarithmique)")
        ax.set_title(
            f"Comparaison v2.0 harmonisee — {int(vol):,} commandes : MySQL vs MongoDB references vs embedded".replace(",", " "),
            fontsize=12,
            fontweight="bold",
            pad=14,
        )
        ax.grid(axis="y", which="both", linestyle="--", alpha=0.35)
        ax.legend(framealpha=0.95)
        plt.tight_layout()
        fname = f"v2_three_models_{_format_vol(int(vol))}_queries.png"
        fig.savefig(FIGURES_DIR / fname, dpi=150)
        plt.close(fig)
        print(f"[OK] Graphique {fname}")

    # Graphique de montee en charge (scaling) si >= 2 volumes disponibles
    if len(volumes) >= 2:
        focus_queries = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q10"]
        fig, axes = plt.subplots(2, 4, figsize=(15, 7.5))
        vol_labels = [_format_vol(int(v)) for v in volumes]
        x = np.arange(len(volumes))
        for ax, q in zip(axes.flat, focus_queries):
            for model in MODEL_ORDER:
                vals = []
                for vol in volumes:
                    row = df[(df["volume_orders"] == vol) & (df["model"] == model) & (df["query_id"] == q)]
                    vals.append(float(row["mean_ms"].iloc[0]) if not row.empty and pd.notna(row["mean_ms"].iloc[0]) else np.nan)
                ax.plot(x, vals, marker="o", linewidth=2, label=MODEL_LABELS[model], color=MODEL_COLORS[model])
            ax.set_title(q, fontsize=11, fontweight="bold")
            ax.set_xticks(x)
            ax.set_xticklabels(vol_labels)
            ax.set_ylabel("ms (log)")
            ax.set_yscale("log")
            ax.grid(True, which="both", linestyle="--", alpha=0.35)
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.99), fontsize=10)
        fig.suptitle(
            f"Montee en charge v2.0 ({' / '.join(vol_labels)} commandes) — Temps moyen par requete",
            fontsize=13,
            fontweight="bold",
            y=1.03,
        )
        plt.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(FIGURES_DIR / "v2_three_models_scaling.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print("[OK] Graphique v2_three_models_scaling.png")

    return df


def analyze_three_models_storage() -> pd.DataFrame | None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/three_models/storage_summary.csv"))
    if not files:
        print("[INFO] Aucun fichier three_models/storage_summary.csv trouve.")
        return None
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    m_rank = {m: i for i, m in enumerate(MODEL_ORDER)}
    df["_mr"] = df["model"].map(m_rank)
    df = df.sort_values(["volume_orders", "_mr"]).drop(columns=["_mr"])
    df.to_csv(TABLES_DIR / "v2_three_models_storage_all_volumes.csv", index=False, encoding="utf-8-sig")
    print(f"[OK] Tableau v2_three_models_storage_all_volumes.csv ({len(df)} lignes)")

    volumes = sorted(df["volume_orders"].unique())
    fig, axes = plt.subplots(1, len(volumes), figsize=(5.2 * len(volumes), 5.2), squeeze=False)
    for ax, vol in zip(axes[0], volumes):
        sub = df[df["volume_orders"] == vol].set_index("model")
        labels = [MODEL_LABELS[m].replace(" ", "\n") for m in MODEL_ORDER if m in sub.index]
        present = [m for m in MODEL_ORDER if m in sub.index]
        data_mib = np.array([float(sub.loc[m, "data_mib"]) for m in present])
        idx_mib = np.array([float(sub.loc[m, "index_mib"]) for m in present])
        log_mib = np.array([float(sub.loc[m, "logical_mib"]) if pd.notna(sub.loc[m, "logical_mib"]) else np.nan for m in present])
        x = np.arange(len(present))
        ax.bar(x, data_mib, label="Donnees disque", color="#2b6cb0")
        ax.bar(x, idx_mib, bottom=data_mib, label="Index disque", color="#ed8936")
        for xi, d, idx_v, lv in zip(x, data_mib, idx_mib, log_mib):
            tot = d + idx_v
            txt = f"{tot:.1f} MiB"
            if not np.isnan(lv):
                txt += f"\n(BSON: {lv:.1f})"
            ax.text(xi, tot + max(data_mib + idx_mib) * 0.03, txt, ha="center", va="bottom", fontsize=7.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=8.5)
        ax.set_ylabel("Taille (MiB)")
        ax.set_title(f"{int(vol):,} commandes".replace(",", " "), fontsize=11, fontweight="bold")
        ax.set_ylim(0, max(data_mib + idx_mib) * 1.25)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
    axes[0][0].legend(loc="upper right", fontsize=8)
    fig.suptitle(
        "Stockage v2.0 : InnoDB (non compresse) vs WiredTiger (compresse + taille logique BSON)",
        fontsize=12,
        fontweight="bold",
    )
    plt.tight_layout()
    fig.savefig(FIGURES_DIR / "v2_three_models_storage.png", dpi=150)
    plt.close(fig)
    print("[OK] Graphique v2_three_models_storage.png")
    return df


def analyze_three_models_ingestion() -> None:
    mysql_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/ingestion_mysql.csv"))
    mongo_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/three_models/ingestion_mongodb.csv"))
    dfs = []
    if mysql_files:
        dfs.append(pd.concat([pd.read_csv(f) for f in mysql_files], ignore_index=True))
    if mongo_files:
        dfs.append(pd.concat([pd.read_csv(f) for f in mongo_files], ignore_index=True))
    if not dfs:
        return
    df = pd.concat(dfs, ignore_index=True)
    df = df.sort_values(["volume_orders", "sgbd", "model", "stage"])
    df.to_csv(TABLES_DIR / "v2_three_models_ingestion_all_volumes.csv", index=False, encoding="utf-8-sig")
    print(f"[OK] Tableau v2_three_models_ingestion_all_volumes.csv ({len(df)} lignes)")

    # Graphique des temps de chargement / migration par modele et volume
    mig_df = df[df["stage"].isin(["data_generation_and_load", "migration_from_mysql"])].copy()
    if not mig_df.empty:
        volumes = sorted(mig_df["volume_orders"].unique())
        fig, ax = plt.subplots(figsize=(10, 5))
        x = np.arange(len(volumes))
        w = 0.26
        for i, model in enumerate(MODEL_ORDER):
            vals = []
            for vol in volumes:
                row = mig_df[(mig_df["volume_orders"] == vol) & (mig_df["model"] == model)]
                vals.append(float(row["duration_seconds"].iloc[0]) if not row.empty else np.nan)
            bars = ax.bar(x + (i - 1) * w, vals, w, label=MODEL_LABELS[model], color=MODEL_COLORS[model])
            for bar, v in zip(bars, vals):
                if not np.isnan(v):
                    ax.text(bar.get_x() + bar.get_width() / 2, v * 1.03, f"{v:.1f}s", ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels([f"{int(v):,} cmd".replace(",", " ") for v in volumes])
        ax.set_ylabel("Duree (secondes)")
        ax.set_title("Duree de chargement MySQL (gen+insert) vs migration MongoDB (v2.0)", fontsize=11, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.legend()
        plt.tight_layout()
        fig.savefig(FIGURES_DIR / "v2_three_models_ingestion.png", dpi=150)
        plt.close(fig)
        print("[OK] Graphique v2_three_models_ingestion.png")


def analyze_three_models_scaling(df: pd.DataFrame) -> None:
    """Genere un tableau d'evolution des latences (ratios 10k->100k, 100k->1M, 10k->1M)."""
    volumes = sorted(int(v) for v in df["volume_orders"].unique())
    if len(volumes) < 2:
        return

    rows = []
    for q in QUERY_ORDER:
        for model in MODEL_ORDER:
            rec: dict[str, object] = {"query_id": q, "model": model}
            vals: dict[int, float | None] = {}
            for vol in volumes:
                sub = df[(df["volume_orders"] == vol) & (df["model"] == model) & (df["query_id"] == q)]
                if not sub.empty and pd.notna(sub["mean_ms"].iloc[0]):
                    v = float(sub["mean_ms"].iloc[0])
                    vals[vol] = v
                    rec[f"mean_ms_{_format_vol(vol)}"] = round(v, 3)
                    rec[f"median_ms_{_format_vol(vol)}"] = round(float(sub["median_ms"].iloc[0]), 3)
                    rec[f"p95_ms_{_format_vol(vol)}"] = round(float(sub["p95_ms"].iloc[0]), 3)
                else:
                    vals[vol] = None
                    rec[f"mean_ms_{_format_vol(vol)}"] = ""
                    rec[f"median_ms_{_format_vol(vol)}"] = ""
                    rec[f"p95_ms_{_format_vol(vol)}"] = ""

            if 10000 in vals and 100000 in vals and vals[10000] and vals[100000]:
                rec["ratio_100k_vs_10k"] = round(vals[100000] / vals[10000], 2)
            else:
                rec["ratio_100k_vs_10k"] = ""
            if 100000 in vals and 1000000 in vals and vals[100000] and vals[1000000]:
                rec["ratio_1M_vs_100k"] = round(vals[1000000] / vals[100000], 2)
            else:
                rec["ratio_1M_vs_100k"] = ""
            if 10000 in vals and 1000000 in vals and vals[10000] and vals[1000000]:
                rec["ratio_1M_vs_10k"] = round(vals[1000000] / vals[10000], 2)
            else:
                rec["ratio_1M_vs_10k"] = ""
            rows.append(rec)

    scale_df = pd.DataFrame(rows)
    scale_df.to_csv(TABLES_DIR / "v2_three_models_scaling_ratios.csv", index=False, encoding="utf-8-sig")
    print(f"[OK] Tableau v2_three_models_scaling_ratios.csv ({len(scale_df)} lignes)")


def analyze_three_models_explain() -> None:
    files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/three_models/explain_summary.csv"))
    if not files:
        return
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df.to_csv(TABLES_DIR / "v2_three_models_explain_all_volumes.csv", index=False, encoding="utf-8-sig")
    print(f"[OK] Tableau v2_three_models_explain_all_volumes.csv ({len(df)} lignes)")


def analyze_mysql_only_v2() -> None:
    """Conserve egalement la synthese MySQL-only v2.0 (10k, 100k, 1M)."""
    q_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/queries_summary.csv"))
    if q_files:
        df = pd.concat([pd.read_csv(f) for f in q_files], ignore_index=True)
        q_rank = {q: i for i, q in enumerate(QUERY_ORDER)}
        df["_qr"] = df["query_id"].map(q_rank)
        df = df.sort_values(["volume_orders", "model", "_qr"]).drop(columns=["_qr"])
        df.to_csv(TABLES_DIR / "v2_queries_summary_all_volumes.csv", index=False, encoding="utf-8-sig")

    s_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/storage_summary.csv"))
    if s_files:
        df = pd.concat([pd.read_csv(f) for f in s_files], ignore_index=True).sort_values(["volume_orders", "model"])
        df.to_csv(TABLES_DIR / "v2_storage_summary_all_volumes.csv", index=False, encoding="utf-8-sig")

    i_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/ingestion_mysql.csv"))
    if i_files:
        df = pd.concat([pd.read_csv(f) for f in i_files], ignore_index=True).sort_values(["volume_orders", "stage"])
        df.to_csv(TABLES_DIR / "v2_ingestion_summary.csv", index=False, encoding="utf-8-sig")

    e_files = sorted(RESULTS_DIR.glob("*_orders/v2_harmonized/explain_summary.csv"))
    if e_files:
        df = pd.concat([pd.read_csv(f) for f in e_files], ignore_index=True)
        df.to_csv(TABLES_DIR / "v2_explain_summary_all_volumes.csv", index=False, encoding="utf-8-sig")


def main() -> int:
    _ensure_dirs()
    q_df = analyze_three_models_queries()
    if q_df is not None:
        analyze_three_models_scaling(q_df)
    analyze_three_models_storage()
    analyze_three_models_ingestion()
    analyze_three_models_explain()
    analyze_mysql_only_v2()
    print(f"\nAnalyse terminee. Tableaux : {TABLES_DIR} | Figures : {FIGURES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
