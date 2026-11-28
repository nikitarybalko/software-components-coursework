import { useCallback, useState } from "react";
import { battleApi } from "@/lib/api";
import type { BattleRun } from "@/lib/types";
import { usePolling } from "./usePolling";

const BATTLE_INTERVAL_MS = 1000;

export interface BattleRunState {
  battle: BattleRun | null;
  unavailable: string | null;
  refresh: () => Promise<void>;
}

/** Polls the simulator control service for the progress of the current or last battle. */
export function useBattleRun(): BattleRunState {
  const [battle, setBattle] = useState<BattleRun | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setBattle(await battleApi.status());
      setUnavailable(null);
    } catch (error) {
      setUnavailable(error instanceof Error ? error.message : "Сервіс симуляторів недоступний");
    }
  }, []);

  usePolling(refresh, BATTLE_INTERVAL_MS);
  return { battle, unavailable, refresh };
}
