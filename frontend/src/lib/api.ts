import type { BattleRun, BattleSettings, Battlefield, EventLogEntry, SimulationStatusInfo, SnapshotInfo } from "./types";

const BASE_PATH = "/api/simulation";
const BATTLE_PATH = "/api/battle";

export class BrokerError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, basePath = BASE_PATH): Promise<T> {
  const response = await fetch(path ? `${basePath}/${path}` : basePath, { cache: "no-store", ...init });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new BrokerError(body?.message ?? `HTTP ${response.status}`, response.status);
  }
  return body as T;
}

function command(path: string, payload?: unknown): Promise<SimulationStatusInfo> {
  return request<SimulationStatusInfo>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}

export const brokerApi = {
  status: () => request<SimulationStatusInfo>("status"),
  battlefield: () => request<Battlefield>("state/full"),
  snapshots: () => request<SnapshotInfo[]>("state/snapshots"),
  events: () => request<EventLogEntry[]>("state/events"),
  init: () => command("init"),
  pause: (reason: string) => command("pause", { reason }),
  resume: () => command("resume"),
  reset: () => command("reset"),
  restore: (snapshotId: string) => command(`restore/${snapshotId}`),
};

const JSON_HEADERS = { "Content-Type": "application/json" };

/** Battles are played by the simulator control service, reached through the dashboard's /api/battle proxy. */
export const battleApi = {
  status: () => request<BattleRun>("", undefined, BATTLE_PATH),
  start: (settings: BattleSettings) =>
    request<BattleRun>("", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(settings) }, BATTLE_PATH),
  stop: () => request<BattleRun>("stop", { method: "POST" }, BATTLE_PATH),
};
