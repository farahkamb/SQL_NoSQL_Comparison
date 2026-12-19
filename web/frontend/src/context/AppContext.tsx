import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/api/client";
import type { LiveStatusResponse } from "@/api/types";
import type { DatasetKey } from "@/constants/theme";

export interface ToastItem {
  id: number;
  kind: "success" | "error" | "info" | "warn";
  message: string;
}

interface AppContextValue {
  dataset: DatasetKey;
  setDataset: (ds: DatasetKey) => void;
  status: LiveStatusResponse | null;
  statusLoading: boolean;
  statusError: string | null;
  refreshStatus: () => Promise<void>;
  toasts: ToastItem[];
  pushToast: (kind: ToastItem["kind"], message: string) => void;
  dismissToast: (id: number) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

let toastSeq = 1;

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [dataset, setDataset] = useState<DatasetKey>("10k");
  const [status, setStatus] = useState<LiveStatusResponse | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((kind: ToastItem["kind"], message: string) => {
    const id = toastSeq++;
    setToasts((prev) => [...prev.slice(-4), { id, kind, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5200);
  }, []);

  const refreshStatus = useCallback(async () => {
    setStatusLoading(true);
    setStatusError(null);
    try {
      const data = await api.getStatus(dataset);
      setStatus(data);
    } catch (err) {
      setStatusError(err instanceof Error ? err.message : "Backend inaccessible");
    } finally {
      setStatusLoading(false);
    }
  }, [dataset]);

  useEffect(() => {
    void refreshStatus();
  }, [refreshStatus]);

  return (
    <AppContext.Provider
      value={{
        dataset,
        setDataset,
        status,
        statusLoading,
        statusError,
        refreshStatus,
        toasts,
        pushToast,
        dismissToast,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp doit etre utilise dans AppProvider");
  return ctx;
}
