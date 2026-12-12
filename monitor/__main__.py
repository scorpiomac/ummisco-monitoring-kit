from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .alerts import AlertDispatcher
from .check import run_checks
from .state import StateStore


def _load_dotenv(path: Path | str | None = None) -> None:
    env_path = Path(path or ".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _setup_logging(log_file: str) -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="UMMISCO monitor — uptime + défacement + alertes mail/SMS"
    )
    parser.add_argument(
        "-c",
        "--config",
        default="config.yaml",
        help="Chemin config YAML (défaut: config.yaml)",
    )
    parser.add_argument(
        "--env",
        default=".env",
        help="Fichier d'environnement (défaut: .env)",
    )
    parser.add_argument(
        "--reset-baseline",
        action="store_true",
        help="Efface les baselines et les réenregistre au prochain check OK",
    )
    parser.add_argument(
        "--test-alert",
        action="store_true",
        help="Envoie une alerte de test puis quitte",
    )
    parser.add_argument(
        "--force-digest",
        action="store_true",
        help="Envoie le digest quotidien immédiatement",
    )
    args = parser.parse_args(argv)

    root = Path.cwd()
    _load_dotenv(root / args.env)

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        example = Path("config.example.yaml")
        print(
            f"Config introuvable: {cfg_path}\n"
            f"Copier {example} vers config.yaml et renseigner .env",
            file=sys.stderr,
        )
        return 2

    cfg = load_config(cfg_path)
    _setup_logging(cfg.get("log_file", "./logs/monitor.log"))
    log = logging.getLogger("ummisco")

    state = StateStore(cfg.get("state_dir", "./state"))
    site_name = cfg.get("site", {}).get("name", "site")
    dispatcher = AlertDispatcher(cfg)

    if args.reset_baseline:
        state._baseline = {}
        state.save_baseline()
        log.info("Baselines effacées")

    if args.test_alert:
        from .alerts import Alert

        dispatcher.dispatch(
            [
                Alert(
                    level="warning",
                    kind="test",
                    title="Alerte de test",
                    body="Le canal d'alerte UMMISCO-Monitor fonctionne.",
                    url=cfg.get("site", {}).get("url", ""),
                )
            ],
            site_name,
        )
        return 0

    result = run_checks(cfg, state)
    cooldown = int(cfg.get("alerts", {}).get("cooldown_minutes", 30))
    to_send = []
    for alert in result.alerts:
        if state.in_cooldown(alert.key, cooldown):
            log.info("Cooldown actif pour %s", alert.key)
            continue
        to_send.append(alert)
        state.mark_alert(alert.key)

    if to_send:
        dispatcher.dispatch(to_send, site_name)
        log.warning("%d alerte(s) envoyée(s)", len(to_send))
    else:
        log.info("Aucune alerte à envoyer (%d détectée(s))", len(result.alerts))

    # Digest quotidien
    hour = int(cfg.get("alerts", {}).get("daily_digest_hour_utc", 7))
    now = datetime.now(timezone.utc)
    last_digest = state.get("last_digest_date")
    today = now.date().isoformat()
    if args.force_digest or (
        cfg.get("alerts", {}).get("daily_digest")
        and now.hour == hour
        and last_digest != today
        and result.ok
        and not to_send
    ):
        summary = "\n".join(result.summary_lines) + f"\n\nUTC: {now.isoformat()}"
        dispatcher.send_digest(site_name, summary)
        state.set("last_digest_date", today)
        state.save()
        log.info("Digest quotidien envoyé")

    for line in result.summary_lines:
        log.info(line)

    return 1 if not result.ok else 0


if __name__ == "__main__":
    raise SystemExit(main())
