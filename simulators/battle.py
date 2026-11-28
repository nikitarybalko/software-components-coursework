"""Runs one battle between the Blue and Red Mesa simulators against the Wargame Broker.

Used by the command-line orchestrator (run_simulation.py) and by the control service the
Commander Dashboard talks to (control_server.py).
"""
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

import requests

from blue_simulator import create_blue_model
from red_simulator import create_red_model
from unit_profiles import UnitType

INIT_ATTEMPTS = 15
RETRY_DELAY_SEC = 1.0
WAIT_DELAY_SEC = 0.5
REQUEST_TIMEOUT_SEC = 5
STALEMATE_TICKS = 50
NON_COMBAT_TYPES = {UnitType.RECON}

IDLE, RUNNING, FINISHED, STOPPED, FAILED = "IDLE", "RUNNING", "FINISHED", "STOPPED", "FAILED"


class BattleAlreadyRunning(Exception):
    pass


@dataclass(frozen=True)
class BattleSettings:
    ticks: int
    seed: Optional[int] = None
    delay: float = 0.4
    reset_history: bool = True
    init_session: bool = True


@dataclass(frozen=True)
class ApiKeys:
    admin: str
    blue: str
    red: str


@dataclass
class BattleReport:
    state: str = IDLE
    ticks: Optional[int] = None
    seed: Optional[int] = None
    delay: Optional[float] = None
    tick: Optional[int] = None
    message: str = "Бій ще не запускався"
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_json(self) -> dict:
        return {
            "state": self.state, "ticks": self.ticks, "seed": self.seed, "delay": self.delay,
            "tick": self.tick, "message": self.message,
            "startedAt": self.started_at, "finishedAt": self.finished_at,
        }


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BattleRunner:
    """Starts a battle in a background thread and reports its progress; one battle at a time."""

    def __init__(self, broker_url: str, keys: ApiKeys, log: Callable[[str], None] = print):
        self.broker_url = broker_url.rstrip("/")
        self.keys = keys
        self.log = log
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._report = BattleReport()
        self._models = []
        self._losses = None
        self._last_loss_tick: Optional[int] = None

    def report(self) -> dict:
        with self._lock:
            if self._report.state == RUNNING and self._models:
                self._report.tick = max(model.current_tick for model in self._models)
            return self._report.to_json()

    def start(self, settings: BattleSettings) -> dict:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise BattleAlreadyRunning()
            self._stop.clear()
            self._models = []
            self._losses = None
            self._last_loss_tick = None
            self._report = BattleReport(state=RUNNING, ticks=settings.ticks, seed=settings.seed,
                                        delay=settings.delay, tick=1, message="Підготовка бою",
                                        started_at=now_iso())
            self._thread = threading.Thread(target=self.run, args=(settings,), name="Battle", daemon=True)
            self._thread.start()
        return self.report()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
        return self.report()

    def run(self, settings: BattleSettings) -> dict:
        """Plays the battle in the calling thread and returns the final report."""
        try:
            self._prepare_session(settings)
            blue, red = self._create_models(settings)
            self._update(message=f"Іде бій: {settings.ticks} тіків")
            outcome = self._play(blue, red, settings)
            self._finish(outcome)
        except BattleError as error:
            self._update(state=FAILED, message=str(error), finished_at=now_iso())
        except Exception as error:
            self._update(state=FAILED, message=f"Помилка симуляторів: {error}", finished_at=now_iso())
        report = self.report()
        self.log(f"[ORCHESTRATOR] {report['message']}")
        return report

    def _prepare_session(self, settings: BattleSettings):
        if settings.reset_history:
            self._admin_command("reset")
        if settings.init_session:
            self._with_retries(lambda: self._admin_command("init"), "Брокер недоступний або не ініціалізував сесію")

    def _create_models(self, settings: BattleSettings):
        red_seed = None if settings.seed is None else settings.seed + 1
        blue = create_blue_model(self.broker_url, self.keys.blue, settings.seed)
        red = create_red_model(self.broker_url, self.keys.red, red_seed)
        if not (blue.register() and red.register()):
            raise BattleError("Брокер не зареєстрував симулятори")
        with self._lock:
            self._models = [blue, red]
        return blue, red

    def _play(self, blue, red, settings: BattleSettings) -> "Outcome":
        outcome = Outcome()
        threads = [threading.Thread(target=self._side_loop, args=(model, settings, outcome), name=f"{model.side}MesaThread")
                   for model in (blue, red)]
        self.log(f"[ORCHESTRATOR] Starting Blue and Red Mesa simulators for {settings.ticks} ticks...")
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if outcome.reason is None:
            outcome.decide(self._defeated_side(blue, red), max(blue.current_tick, red.current_tick) - 1)
        return outcome

    def _side_loop(self, model, settings: BattleSettings, outcome: "Outcome"):
        # Without our own init the session may still be waiting for one; INITIALIZING means a reset only once it was active.
        started = settings.init_session
        while model.current_tick <= settings.ticks and not self._stop.is_set() and outcome.reason is None:
            status = model.sync_simulation_lifecycle()
            started = started or status == "ACTIVE"
            if status == "INITIALIZING" and started:
                outcome.interrupt("Бій перервано: сесію скинуто")
                return
            if status == "STOPPED":
                outcome.interrupt("Бій перервано: сесію зупинено")
                return
            if status != "ACTIVE" or model.current_tick > settings.ticks:
                time.sleep(WAIT_DELAY_SEC)
                continue
            model.step()
            side = self._defeated_side(*self._models)
            if side is not None:
                outcome.decide(side, model.current_tick)
                return
            if self._stalemate(model.current_tick):
                outcome.stalemate(model.current_tick)
                return
            time.sleep(settings.delay)

    @staticmethod
    def _defeated_side(*models) -> Optional[str]:
        """A side is defeated once it has no combat units left; reconnaissance alone cannot hold ground."""
        for model in models:
            combat_units = [unit for unit in model.tactical_units() if unit.unit_type not in NON_COMBAT_TYPES]
            if all(unit.status == "DESTROYED" for unit in combat_units):
                return model.side
        return None

    def _stalemate(self, tick: int) -> bool:
        """True after STALEMATE_TICKS ticks without a single loss, counted from the first loss of the battle."""
        with self._lock:
            losses = tuple(unit.status for model in self._models for unit in model.tactical_units())
            if losses != self._losses:
                if self._losses is not None and any(status != "HEALTHY" for status in losses):
                    self._last_loss_tick = tick
                self._losses = losses
            return self._last_loss_tick is not None and tick - self._last_loss_tick >= STALEMATE_TICKS

    def _finish(self, outcome: "Outcome"):
        self._update(tick=max(0, max(model.current_tick for model in self._models) - 1))
        if self._stop.is_set():
            self._pause_session("Бій зупинено з Дашборду Командира")
            self._update(state=STOPPED, message="Бій зупинено командиром", finished_at=now_iso())
            return
        if outcome.interrupted:
            self._update(state=STOPPED, message=outcome.reason, finished_at=now_iso())
            return
        self._pause_session(outcome.reason)
        self._update(state=FINISHED, message=outcome.reason, finished_at=now_iso())

    def _pause_session(self, reason: str):
        try:
            self._admin_command("pause", {"reason": reason})
        except BattleError:
            pass  # the session is already paused or reset; the battle result stays in the report

    def _admin_command(self, action: str, payload: Optional[dict] = None):
        try:
            response = requests.post(f"{self.broker_url}/api/v1/simulation/{action}", json=payload,
                                     headers={"X-API-KEY": self.keys.admin}, timeout=REQUEST_TIMEOUT_SEC)
        except requests.RequestException as error:
            raise BattleError(f"Брокер недоступний: {error}") from error
        if response.status_code != 200:
            raise BattleError(f"Брокер відхилив {action} ({response.status_code})")

    def _with_retries(self, action: Callable[[], None], failure: str):
        for _ in range(INIT_ATTEMPTS):
            try:
                action()
                return
            except BattleError:
                if self._stop.wait(RETRY_DELAY_SEC):
                    break
        raise BattleError(failure)

    def _update(self, **fields):
        with self._lock:
            for key, value in fields.items():
                setattr(self._report, key, value)


class BattleError(Exception):
    pass


@dataclass
class Outcome:
    reason: Optional[str] = None
    interrupted: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def decide(self, annihilated_side: Optional[str], last_tick: int):
        with self._lock:
            if self.reason is not None:
                return
            if annihilated_side is None:
                self.reason = f"Бій завершено: зіграно {last_tick} тіків"
            else:
                winner = "Red" if annihilated_side == "BLUE" else "Blue"
                loser = "Blue" if annihilated_side == "BLUE" else "Red"
                self.reason = f"Бій завершено на тіку {last_tick}: перемога {winner}, бойові сили {loser} знищено"

    def stalemate(self, last_tick: int):
        with self._lock:
            if self.reason is None:
                self.reason = f"Бій завершено на тіку {last_tick}: позиційна нічия, {STALEMATE_TICKS} тіків без втрат"

    def interrupt(self, reason: str):
        with self._lock:
            if self.reason is None:
                self.reason = reason
                self.interrupted = True
