"use client";

import { useState } from "react";
import type { BattleRun, BattleSettings } from "@/lib/types";
import type { RunAction } from "./ControlPanel";
import { Button, ConfirmButton } from "./ui";

const MAX_TICKS = 1000;
const MAX_DELAY_SEC = 5;

const FIELD_CLASS =
  "mt-1 w-full border border-rule bg-paper px-2 py-1.5 font-mono text-sm text-ink placeholder:text-ink-faint focus:border-ink focus:outline-none";
const LABEL_CLASS = "block font-heading text-[11px] font-medium uppercase text-ink-faint";

/** Validates the form; returns the settings or a message for the first invalid field. */
function parseSettings(ticks: string, seed: string, delay: string): BattleSettings | string {
  const tickCount = Number(ticks);
  if (!Number.isInteger(tickCount) || tickCount < 1 || tickCount > MAX_TICKS) {
    return `Тіків: ціле число від 1 до ${MAX_TICKS}`;
  }
  const seedValue = seed.trim() === "" ? null : Number(seed);
  if (seedValue !== null && !Number.isInteger(seedValue)) {
    return "Seed: ціле число або порожньо для випадкового бою";
  }
  const delaySec = Number(delay.replace(",", "."));
  if (delay.trim() === "" || !Number.isFinite(delaySec) || delaySec < 0 || delaySec > MAX_DELAY_SEC) {
    return `Пауза: від 0 до ${MAX_DELAY_SEC} с`;
  }
  return { ticks: tickCount, seed: seedValue, delay: delaySec };
}

function progress(battle: BattleRun | null, unavailable: string | null): string {
  if (unavailable) {
    return unavailable;
  }
  if (!battle) {
    return "Підключення до симуляторів…";
  }
  if (battle.state === "RUNNING" && battle.ticks) {
    return `Іде бій: тік ${Math.min(battle.tick ?? 1, battle.ticks)} з ${battle.ticks}`;
  }
  return battle.message;
}

export function BattleLauncher({ battle, unavailable, sessionInProgress, busyAction, onAction, actions }: {
  battle: BattleRun | null;
  unavailable: string | null;
  sessionInProgress: boolean;
  busyAction: string | null;
  onAction: RunAction;
  actions: {
    start: (settings: BattleSettings) => Promise<unknown>;
    stop: () => Promise<unknown>;
  };
}) {
  const [ticks, setTicks] = useState("60");
  const [seed, setSeed] = useState("");
  const [delay, setDelay] = useState("0.4");
  const [formError, setFormError] = useState<string | null>(null);
  const running = battle?.state === "RUNNING";

  const start = () => {
    const settings = parseSettings(ticks, seed, delay);
    if (typeof settings === "string") {
      setFormError(settings);
      return;
    }
    setFormError(null);
    onAction("battle", () => actions.start(settings));
  };

  const editing = (setter: (value: string) => void) => (value: string) => {
    setter(value);
    setFormError(null);
  };

  return (
    <div>
      <p className={LABEL_CLASS}>Новий бій</p>
      <div className="mt-1 grid grid-cols-3 gap-2">
        <label className={LABEL_CLASS} htmlFor="battle-ticks">
          Тіків
          <input id="battle-ticks" inputMode="numeric" value={ticks} disabled={running}
                 onChange={(event) => editing(setTicks)(event.target.value)} className={FIELD_CLASS} />
        </label>
        <label className={LABEL_CLASS} htmlFor="battle-seed">
          Seed
          <input id="battle-seed" inputMode="numeric" value={seed} placeholder="випадк." disabled={running}
                 onChange={(event) => editing(setSeed)(event.target.value)} className={FIELD_CLASS} />
        </label>
        <label className={LABEL_CLASS} htmlFor="battle-delay">
          Пауза, с
          <input id="battle-delay" inputMode="decimal" value={delay} disabled={running}
                 onChange={(event) => editing(setDelay)(event.target.value)} className={FIELD_CLASS} />
        </label>
      </div>

      <div className="mt-2">
        {running ? (
          <Button className="w-full" busy={busyAction === "battle-stop"}
                  onClick={() => onAction("battle-stop", actions.stop)}>
            Зупинити бій
          </Button>
        ) : sessionInProgress ? (
          <ConfirmButton variant="primary" className="w-full" busy={busyAction === "battle"}
                         confirmLabel="Почати заново?" onConfirm={start}>
            Почати бій
          </ConfirmButton>
        ) : (
          <Button variant="primary" className="w-full" busy={busyAction === "battle"} onClick={start}>
            Почати бій
          </Button>
        )}
      </div>

      {formError ? (
        <p role="alert" className="mt-1.5 text-xs text-alert">{formError}</p>
      ) : (
        <p aria-live="polite" data-testid="battle-progress" className="mt-1.5 text-xs text-ink-soft">
          {progress(battle, unavailable)}
        </p>
      )}
    </div>
  );
}
