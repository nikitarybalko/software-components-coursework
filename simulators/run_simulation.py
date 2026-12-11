#!/usr/bin/env python3
"""Command-line orchestrator: plays one battle between the Blue and Red Mesa simulators."""
import argparse
import os

from battle import ApiKeys, BattleRunner, BattleSettings


def main():
    parser = argparse.ArgumentParser(description="Wargame Mesa Simulators Orchestrator")
    parser.add_argument("--url", default=os.environ.get("BROKER_URL", "http://localhost:8080"), help="Wargame Broker base URL")
    parser.add_argument("--admin-key", default=os.environ.get("WARGAME_ADMIN_API_KEY", "admin-secret-token"), help="Admin API key")
    parser.add_argument("--blue-key", default=os.environ.get("WARGAME_BLUE_API_KEY", "blue-secret-token"), help="Blue API key")
    parser.add_argument("--red-key", default=os.environ.get("WARGAME_RED_API_KEY", "red-secret-token"), help="Red API key")
    parser.add_argument("--delay", type=float, default=0.4, help="Delay between ticks")
    parser.add_argument("--ticks", type=int, default=30, help="Number of ticks to run")
    parser.add_argument("--no-init", action="store_true", help="Do not auto-init simulation")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for a reproducible battle (Red uses seed + 1)")
    args = parser.parse_args()

    runner = BattleRunner(args.url, ApiKeys(admin=args.admin_key, blue=args.blue_key, red=args.red_key))
    settings = BattleSettings(ticks=args.ticks, seed=args.seed, delay=args.delay,
                              reset_history=False, init_session=not args.no_init)
    report = runner.run(settings)
    print(f"[ORCHESTRATOR] Battle state: {report['state']}")


if __name__ == "__main__":
    main()
