#!/usr/bin/env python3
"""Control service that lets the Commander Dashboard start and stop battles.

GET  /health        liveness probe, no key
GET  /battle        progress of the current or last battle
POST /battle        start a battle: {"ticks": 60, "seed": 42, "delay": 0.4}
POST /battle/stop   stop the running battle
Every /battle request needs the administrator key in X-API-KEY.
"""
import hmac
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from battle import ApiKeys, BattleAlreadyRunning, BattleRunner, BattleSettings

MAX_TICKS = 1000
MAX_DELAY_SEC = 5.0
DEFAULT_TICKS = 60
DEFAULT_DELAY_SEC = 0.4

KEYS = ApiKeys(
    admin=os.environ.get("WARGAME_ADMIN_API_KEY", "admin-secret-token"),
    blue=os.environ.get("WARGAME_BLUE_API_KEY", "blue-secret-token"),
    red=os.environ.get("WARGAME_RED_API_KEY", "red-secret-token"),
)
RUNNER = BattleRunner(os.environ.get("BROKER_URL", "http://localhost:8080"), KEYS,
                      log=lambda message: print(message, flush=True))


class InvalidSettings(ValueError):
    pass


def parse_settings(body: dict) -> BattleSettings:
    ticks = body.get("ticks", DEFAULT_TICKS)
    seed = body.get("seed")
    delay = body.get("delay", DEFAULT_DELAY_SEC)
    if not isinstance(ticks, int) or isinstance(ticks, bool) or not 1 <= ticks <= MAX_TICKS:
        raise InvalidSettings(f"Кількість тіків має бути цілим числом від 1 до {MAX_TICKS}")
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
        raise InvalidSettings("Seed має бути цілим числом")
    if not isinstance(delay, (int, float)) or isinstance(delay, bool) or not 0 <= delay <= MAX_DELAY_SEC:
        raise InvalidSettings(f"Пауза між тіками має бути від 0 до {MAX_DELAY_SEC:g} с")
    return BattleSettings(ticks=ticks, seed=seed, delay=float(delay))


class ControlHandler(BaseHTTPRequestHandler):
    server_version = "WargameSimulatorControl/1.0"

    def do_GET(self):
        if self.path == "/health":
            self._send(HTTPStatus.OK, {"status": "UP"})
        elif self.path != "/battle":
            self._send(HTTPStatus.NOT_FOUND, {"message": "Невідомий шлях"})
        elif self._authorized():
            self._send(HTTPStatus.OK, RUNNER.report())

    def do_POST(self):
        if self.path not in ("/battle", "/battle/stop"):
            self._send(HTTPStatus.NOT_FOUND, {"message": "Невідомий шлях"})
            return
        if not self._authorized():
            return
        if self.path == "/battle/stop":
            self._send(HTTPStatus.OK, RUNNER.stop())
            return
        try:
            settings = parse_settings(self._read_json())
            self._send(HTTPStatus.ACCEPTED, RUNNER.start(settings))
        except InvalidSettings as error:
            self._send(HTTPStatus.BAD_REQUEST, {"message": str(error)})
        except BattleAlreadyRunning:
            self._send(HTTPStatus.CONFLICT, {"message": "Бій уже триває"})

    def _authorized(self) -> bool:
        key = self.headers.get("X-API-KEY", "")
        if hmac.compare_digest(key.encode(), KEYS.admin.encode()):
            return True
        self._send(HTTPStatus.UNAUTHORIZED, {"message": "Потрібен ключ адміністратора"})
        return False

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        try:
            body = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as error:
            raise InvalidSettings("Тіло запиту має бути JSON") from error
        if not isinstance(body, dict):
            raise InvalidSettings("Тіло запиту має бути JSON-об'єктом")
        return body

    def _send(self, status: HTTPStatus, payload: Optional[dict]):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        if self.path != "/health":
            print(f"[CONTROL] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)


def main():
    port = int(os.environ.get("CONTROL_PORT", "8000"))
    print(f"[CONTROL] Simulator control service listening on port {port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), ControlHandler).serve_forever()


if __name__ == "__main__":
    main()
