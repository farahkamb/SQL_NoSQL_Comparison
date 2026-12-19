import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Database,
  Play,
  RefreshCw,
  ShieldCheck,
  Terminal,
  XCircle,
} from "lucide-react";
import { api } from "@/api/client";
import type {
  MigrationPreviewResponse,
  MigrationStatusResponse,
  ValidationResponse,
} from "@/api/types";
import { ConfirmModal } from "@/components/ConfirmModal";
import { CircularGauge } from "@/components/CircularGauge";
import { formatNumber } from "@/constants/theme";
import { useApp } from "@/context/AppContext";

export function MigrationPanel() {
  const { dataset, status, pushToast, refreshStatus } = useApp();
  const [sourceDb, setSourceDb] = useState("ecommerce_10k");
  const [targetRefDb, setTargetRefDb] = useState("ecommerce_mig_ref_demo");
  const [targetEmbDb, setTargetEmbDb] = useState("ecommerce_mig_emb_demo");
  const [targets, setTargets] = useState<("references" | "embedded")[]>(["references", "embedded"]);
  const [batchSize, setBatchSize] = useState(1000);
  const [replaceExisting, setReplaceExisting] = useState(false);

  const [preview, setPreview] = useState<MigrationPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [migStatus, setMigStatus] = useState<MigrationStatusResponse | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  // Validation state
  const [valSourceDb, setValSourceDb] = useState("ecommerce_10k");
  const [valRefDb, setValRefDb] = useState("ecommerce_ref_10k");
  const [valEmbDb, setValEmbDb] = useState("ecommerce_emb_10k");
  const [valSample, setValSample] = useState(200);
  const [valLoading, setValLoading] = useState(false);
  const [valResult, setValResult] = useState<ValidationResponse | null>(null);

  useEffect(() => {
    const info = status?.datasets.find((d) => d.key === dataset);
    if (info) {
      setValSourceDb(info.mysql_db);
      setValRefDb(info.references_db);
      setValEmbDb(info.embedded_db);
      setSourceDb(info.mysql_db);
    }
  }, [dataset, status]);

  const loadPreview = useCallback(async () => {
    setPreviewLoading(true);
    try {
      const data = await api.previewMigration(sourceDb, targetRefDb, targetEmbDb);
      setPreview(data);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur de prévisualisation");
    } finally {
      setPreviewLoading(false);
    }
  }, [sourceDb, targetRefDb, targetEmbDb, pushToast]);

  const pollStatus = useCallback(async () => {
    try {
      const s = await api.getMigrationStatus();
      setMigStatus(s);
      return s;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    void pollStatus();
  }, [pollStatus]);

  useEffect(() => {
    if (migStatus?.status !== "running") return;
    const id = window.setInterval(() => {
      void pollStatus().then((s) => {
        if (s && s.status !== "running") {
          void refreshStatus();
          if (s.status === "completed") {
            pushToast("success", `Migration terminée en ${s.elapsed_seconds} s (source MySQL intacte).`);
          } else if (s.status === "failed") {
            pushToast("error", `Échec de la migration : ${s.errors[0] ?? "erreur inconnue"}`);
          }
        }
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, [migStatus?.status, pollStatus, refreshStatus, pushToast]);

  const toggleTarget = (t: "references" | "embedded") => {
    setTargets((prev) => (prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t]));
  };

  const launchMigration = async (confirmReplace: boolean) => {
    setConfirmOpen(false);
    try {
      const s = await api.startMigration({
        source_mysql_db: sourceDb,
        target_ref_db: targetRefDb,
        target_emb_db: targetEmbDb,
        targets,
        batch_size: batchSize,
        replace_existing: replaceExisting,
        confirm_replace: confirmReplace,
      });
      setMigStatus(s);
      pushToast("info", "Migration lancée en tâche de fond (source MySQL en lecture seule).");
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Impossible de lancer la migration");
    }
  };

  const runValidation = async () => {
    setValLoading(true);
    try {
      const res = await api.validateMigration({
        source_mysql_db: valSourceDb,
        target_ref_db: valRefDb,
        target_emb_db: valEmbDb,
        sample_size: valSample,
      });
      setValResult(res);
      pushToast(
        res.summary.all_passed ? "success" : "warn",
        `Validation terminée : taux de conformité ${res.summary.conformity_rate_pct} %`
      );
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur lors de la validation");
    } finally {
      setValLoading(false);
    }
  };

  const isRunning = migStatus?.status === "running";

  return (
    <div className="space-y-5">
      {/* C. Panneau Migration */}
      <div className="cyber-panel-static p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
              <Database className="h-4 w-4 text-[#00D9FF]" />
              Migration MySQL → MongoDB (Références &amp; Imbriqué)
            </h3>
            <p className="mt-0.5 text-xs text-[#8FA3B8]">
              La base source MySQL est strictement lue en lecture seule et n&apos;est jamais modifiée ni supprimée.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadPreview()}
            disabled={previewLoading}
            className="cyber-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#00D9FF] ${previewLoading ? "animate-spin" : ""}`} />
            Inspecter source &amp; cibles
          </button>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-[#8FA3B8]">Source MySQL (lecture seule)</span>
            <select
              value={sourceDb}
              onChange={(e) => setSourceDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 text-xs"
            >
              {(status?.mysql.available_databases ?? ["ecommerce_10k", "ecommerce_100k", "ecommerce"]).map((db) => (
                <option key={db} value={db}>
                  {db}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-[#86EFAC]">Cible MongoDB Références</span>
            <input
              type="text"
              value={targetRefDb}
              onChange={(e) => setTargetRefDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-[#C4B5FD]">Cible MongoDB Imbriqué</span>
            <input
              type="text"
              value={targetEmbDb}
              onChange={(e) => setTargetEmbDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-[#8FA3B8]">Taille des lots (batch)</span>
            <input
              type="number"
              min={100}
              max={5000}
              step={100}
              value={batchSize}
              onChange={(e) => setBatchSize(Number(e.target.value) || 1000)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <label className="inline-flex cursor-pointer items-center gap-2 text-[#EAF2FA]">
              <input
                type="checkbox"
                checked={targets.includes("references")}
                onChange={() => toggleTarget("references")}
                className="accent-[#22C55E]"
              />
              <span>Migrer vers Références</span>
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 text-[#EAF2FA]">
              <input
                type="checkbox"
                checked={targets.includes("embedded")}
                onChange={() => toggleTarget("embedded")}
                className="accent-[#A78BFA]"
              />
              <span>Migrer vers Imbriqué</span>
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 text-[#FF9D42]">
              <input
                type="checkbox"
                checked={replaceExisting}
                onChange={(e) => setReplaceExisting(e.target.checked)}
                className="accent-[#FF9D42]"
              />
              <span>Remplacer si cible non vide</span>
            </label>
          </div>
          <button
            type="button"
            disabled={isRunning || targets.length === 0}
            onClick={() => (replaceExisting ? setConfirmOpen(true) : void launchMigration(false))}
            className="cyber-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
          >
            <Play className="h-3.5 w-3.5" />
            {isRunning ? "Migration en cours..." : "Lancer la migration"}
          </button>
        </div>

        {/* Apercu reel */}
        {preview && (
          <div className="mt-4 grid gap-3 border-t border-[#263849] pt-4 md:grid-cols-3">
            <div className="rounded-lg border border-[#3B82F6]/35 bg-[#0D1420] p-3 text-xs">
              <div className="font-semibold text-[#93C5FD]">Source : {preview.source_mysql_db}</div>
              <div className="mt-1 font-mono text-lg text-[#EAF2FA]">
                {formatNumber(preview.source_total_rows)} <span className="text-[11px] text-[#8FA3B8]">lignes</span>
              </div>
              <div className="mt-1 text-[11px] text-[#8FA3B8]">
                {formatNumber(preview.source_counts.commandes)} cmd · {formatNumber(preview.source_counts.clients)} clients
              </div>
            </div>
            <div className="rounded-lg border border-[#22C55E]/35 bg-[#0D1420] p-3 text-xs">
              <div className="font-semibold text-[#86EFAC]">Cible Ref : {preview.target_references.database}</div>
              <div className="mt-1 font-mono text-lg text-[#EAF2FA]">
                {formatNumber(preview.target_references.total_documents)} <span className="text-[11px] text-[#8FA3B8]">docs</span>
              </div>
              <div className="mt-1 text-[11px] text-[#8FA3B8]">
                {preview.target_references.is_protected_reference
                  ? "Base protégée (remplacement bloqué)"
                  : preview.target_references.non_empty
                  ? "Non vide"
                  : "Prête (vide)"}
              </div>
            </div>
            <div className="rounded-lg border border-[#A78BFA]/35 bg-[#0D1420] p-3 text-xs">
              <div className="font-semibold text-[#C4B5FD]">Cible Emb : {preview.target_embedded.database}</div>
              <div className="mt-1 font-mono text-lg text-[#EAF2FA]">
                {formatNumber(preview.target_embedded.total_documents)} <span className="text-[11px] text-[#8FA3B8]">docs</span>
              </div>
              <div className="mt-1 text-[11px] text-[#8FA3B8]">
                {preview.target_embedded.is_protected_reference
                  ? "Base protégée (remplacement bloqué)"
                  : preview.target_embedded.non_empty
                  ? "Non vide"
                  : "Prête (vide)"}
              </div>
            </div>
          </div>
        )}

        {/* Progression reelle + journaux */}
        {migStatus && migStatus.status !== "idle" && (
          <div className="mt-4 grid gap-4 border-t border-[#263849] pt-4 lg:grid-cols-3">
            <div className="flex flex-col items-center justify-center rounded-xl border border-[#263849] bg-[#0D1420] p-4">
              <CircularGauge
                value={migStatus.progress_percent}
                displayValue={`${migStatus.progress_percent.toFixed(1)}%`}
                label={`Statut : ${migStatus.status}`}
                sublabel={
                  migStatus.current_entity
                    ? `${migStatus.current_phase ?? ""} · ${migStatus.current_entity}`
                    : `${migStatus.elapsed_seconds} s`
                }
                color={
                  migStatus.status === "failed"
                    ? "#EF4444"
                    : migStatus.status === "completed"
                    ? "#22C55E"
                    : "#00D9FF"
                }
                size={124}
              />
              <div className="mt-2 font-mono text-[11px] text-[#8FA3B8]">
                {formatNumber(migStatus.processed_units)} / {formatNumber(migStatus.total_units)} unités ·{" "}
                {migStatus.elapsed_seconds.toFixed(1)} s
              </div>
            </div>

            <div className="lg:col-span-2 rounded-xl border border-[#263849] bg-[#080B12] p-3">
              <div className="mb-2 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-[#8FA3B8]">
                <Terminal className="h-3.5 w-3.5 text-[#00D9FF]" />
                Journaux d&apos;exécution en temps réel
              </div>
              <div className="max-h-44 space-y-1 overflow-y-auto font-mono text-[11px]">
                {migStatus.logs.map((log, i) => (
                  <div key={i} className="flex gap-2">
                    <span className="shrink-0 text-[#5F7891]">[{log.ts}]</span>
                    <span
                      className={
                        log.level === "error"
                          ? "text-red-400"
                          : log.level === "warn"
                          ? "text-[#FF9D42]"
                          : "text-[#C7DAEC]"
                      }
                    >
                      {log.message}
                    </span>
                  </div>
                ))}
              </div>
              {migStatus.summary && (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-[#263849] pt-2.5 text-[11px]">
                  {Object.entries(migStatus.summary.targets).map(([k, info]) => (
                    <span
                      key={k}
                      className="rounded-md border border-[#22C55E]/40 bg-[#22C55E]/10 px-2 py-1 font-mono text-[#86EFAC]"
                    >
                      {k} ({info.database}) : {formatNumber(info.total_documents)} docs en {info.duration_seconds} s
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* D. Validation d'integrite reelle */}
      <div className="cyber-panel-static p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
              <ShieldCheck className="h-4 w-4 text-[#22C55E]" />
              Validation d&apos;intégrité source ↔ destinations
            </h3>
            <p className="mt-0.5 text-xs text-[#8FA3B8]">
              Contrôle réel des comptages, relations, doublons, totaux financiers et échantillon documentaire.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void runValidation()}
            disabled={valLoading}
            className="cyber-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            {valLoading ? "Validation en cours..." : "Exécuter le contrôle"}
          </button>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <label className="space-y-1">
            <span className="text-[11px] text-[#8FA3B8]">Source MySQL</span>
            <input
              type="text"
              value={valSourceDb}
              onChange={(e) => setValSourceDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-[#86EFAC]">MongoDB Références</span>
            <input
              type="text"
              value={valRefDb}
              onChange={(e) => setValRefDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-[#C4B5FD]">MongoDB Imbriqué</span>
            <input
              type="text"
              value={valEmbDb}
              onChange={(e) => setValEmbDb(e.target.value)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-[#8FA3B8]">Échantillon doc/doc</span>
            <input
              type="number"
              min={20}
              max={1000}
              value={valSample}
              onChange={(e) => setValSample(Number(e.target.value) || 200)}
              className="cyber-input w-full px-3 py-2 font-mono text-xs"
            />
          </label>
        </div>

        {valResult && (
          <div className="mt-5 space-y-4 border-t border-[#263849] pt-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <div className="flex items-center justify-center rounded-xl border border-[#263849] bg-[#0D1420] p-3">
                <CircularGauge
                  value={valResult.summary.conformity_rate_pct}
                  displayValue={`${valResult.summary.conformity_rate_pct}%`}
                  label="Conformité"
                  color={valResult.summary.all_passed ? "#22C55E" : "#FF9D42"}
                  size={88}
                />
              </div>
              <div className="rounded-xl border border-[#263849] bg-[#0D1420] p-3">
                <div className="text-[11px] text-[#8FA3B8]">Docs conformes</div>
                <div className="mt-1 font-mono text-xl font-bold text-[#22C55E]">
                  {formatNumber(valResult.summary.conforming)}
                </div>
                <div className="text-[10px] text-[#5F7891]">sur {formatNumber(valResult.summary.sample_checked)}</div>
              </div>
              <div className="rounded-xl border border-[#263849] bg-[#0D1420] p-3">
                <div className="text-[11px] text-[#8FA3B8]">Manquants</div>
                <div className="mt-1 font-mono text-xl font-bold text-[#FF9D42]">
                  {formatNumber(valResult.summary.missing)}
                </div>
              </div>
              <div className="rounded-xl border border-[#263849] bg-[#0D1420] p-3">
                <div className="text-[11px] text-[#8FA3B8]">Différents</div>
                <div className="mt-1 font-mono text-xl font-bold text-[#EAF2FA]">
                  {formatNumber(valResult.summary.different)}
                </div>
              </div>
              <div className="rounded-xl border border-[#263849] bg-[#0D1420] p-3">
                <div className="text-[11px] text-[#8FA3B8]">Erreurs / Durée</div>
                <div className="mt-1 font-mono text-xl font-bold text-[#00D9FF]">
                  {valResult.summary.errors_detected}{" "}
                  <span className="text-xs font-normal text-[#8FA3B8]">({valResult.duration_seconds}s)</span>
                </div>
              </div>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#263849] text-[11px] uppercase text-[#8FA3B8]">
                    <tr>
                      <th className="px-3 py-2">Entité</th>
                      <th className="px-3 py-2 text-right text-[#93C5FD]">MySQL</th>
                      <th className="px-3 py-2 text-right text-[#86EFAC]">Réf.</th>
                      <th className="px-3 py-2 text-right text-[#C4B5FD]">Imbriqué</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1C2A3B] font-mono">
                    {valResult.count_checks.map((c) => (
                      <tr key={c.entity}>
                        <td className="px-3 py-1.5 font-sans text-[#EAF2FA]">{c.entity}</td>
                        <td className="px-3 py-1.5 text-right">{formatNumber(c.mysql)}</td>
                        <td className="px-3 py-1.5 text-right">
                          <span className="inline-flex items-center gap-1">
                            {formatNumber(c.references)}
                            {c.references_match === true && <CheckCircle2 className="h-3 w-3 text-[#22C55E]" />}
                            {c.references_match === false && <XCircle className="h-3 w-3 text-red-400" />}
                          </span>
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <span className="inline-flex items-center gap-1">
                            {formatNumber(c.embedded)}
                            {c.embedded_match === true && <CheckCircle2 className="h-3 w-3 text-[#22C55E]" />}
                            {c.embedded_match === false && <XCircle className="h-3 w-3 text-red-400" />}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="space-y-3">
                <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#263849] text-[11px] uppercase text-[#8FA3B8]">
                      <tr>
                        <th className="px-3 py-2">Total financier</th>
                        <th className="px-3 py-2 text-right text-[#93C5FD]">MySQL</th>
                        <th className="px-3 py-2 text-right text-[#86EFAC]">Réf.</th>
                        <th className="px-3 py-2 text-right text-[#C4B5FD]">Imbriqué</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1C2A3B] font-mono text-[11px]">
                      {valResult.financial_checks.map((f) => (
                        <tr key={f.metric}>
                          <td className="px-3 py-2 font-sans text-[#EAF2FA]">{f.metric}</td>
                          <td className="px-3 py-2 text-right">{f.mysql.toLocaleString("fr-FR")}</td>
                          <td className="px-3 py-2 text-right">
                            {f.references !== null ? f.references.toLocaleString("fr-FR") : "—"}{" "}
                            {f.references_match === true && <CheckCircle2 className="inline h-3 w-3 text-[#22C55E]" />}
                            {f.references_match === false && <XCircle className="inline h-3 w-3 text-red-400" />}
                          </td>
                          <td className="px-3 py-2 text-right">
                            {f.embedded !== null ? f.embedded.toLocaleString("fr-FR") : "—"}{" "}
                            {f.embedded_match === true && <CheckCircle2 className="inline h-3 w-3 text-[#22C55E]" />}
                            {f.embedded_match === false && <XCircle className="inline h-3 w-3 text-red-400" />}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="rounded-xl border border-[#263849] bg-[#0D1420] p-3 text-xs">
                  <div className="flex flex-wrap gap-3">
                    <span>
                      Doublons email (Réf.) :{" "}
                      <strong className="font-mono text-[#00D9FF]">
                        {valResult.duplicates.references_email_duplicates ?? "—"}
                      </strong>
                    </span>
                    <span>
                      Doublons email (Emb.) :{" "}
                      <strong className="font-mono text-[#00D9FF]">
                        {valResult.duplicates.embedded_email_duplicates ?? "—"}
                      </strong>
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#8FA3B8]">{valResult.validation_scope}</div>
                  {valResult.errors.length > 0 && (
                    <div className="mt-2 max-h-28 space-y-1 overflow-y-auto rounded border border-red-500/30 bg-red-500/10 p-2 font-mono text-[11px] text-red-300">
                      {valResult.errors.map((e, idx) => (
                        <div key={idx}>
                          <ArrowRight className="mr-1 inline h-3 w-3" />[{e.model}/{e.entity}] {e.detail}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      <ConfirmModal
        open={confirmOpen}
        title="Confirmer le remplacement de la base cible"
        description={`Les destinations sélectionnées (${targets.join(", ")}) seront réinitialisées avant la migration depuis '${sourceDb}'. La base MySQL source restera totalement intacte.`}
        confirmLabel="Réinitialiser et migrer"
        danger
        onConfirm={() => void launchMigration(true)}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
