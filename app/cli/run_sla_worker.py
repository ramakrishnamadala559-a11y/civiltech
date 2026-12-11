"""Scheduled background worker for SLA escalations and evidence retention purge."""

from __future__ import annotations

import argparse
import json
import logging
import time

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.evidence_service import purge_expired_evidence
from app.services.sla_service import process_sla_escalations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("civicpulse.sla_worker")


def run_once() -> dict[str, int]:
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        sla_stats = process_sla_escalations(db)
        purged = purge_expired_evidence(db)
        return {**sla_stats, "evidence_purged": purged}


def main() -> None:
    parser = argparse.ArgumentParser(description="CivicPulse AI SLA & Retention Worker")
    parser.add_argument("--once", action="store_true", help="Run one sweep and exit")
    args = parser.parse_args()

    settings = get_settings()
    if args.once:
        print(json.dumps(run_once(), indent=2))
        return

    logger.info(
        "Starting SLA escalation worker (interval=%ss)", settings.sla_worker_interval_seconds
    )
    while True:
        try:
            result = run_once()
            logger.info("SLA sweep completed: %s", json.dumps(result))
        except Exception as exc:
            logger.exception("SLA worker sweep error: %s", exc)
        time.sleep(settings.sla_worker_interval_seconds)


if __name__ == "__main__":
    main()
