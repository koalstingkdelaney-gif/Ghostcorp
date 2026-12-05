"""Default-off background loop for the fixed GitHub advisory source."""
import logging
import os
import signal
import threading

from app.ai_intelligence import AIRegistry
from app.collection_scheduler import AdvisoryScheduler
from app.config import load_settings
from app.security_intelligence import SecurityIntelligence

LOG = logging.getLogger('ghostcorp.collection')
_STOP = threading.Event()


def _stop(_signum, _frame):
    _STOP.set()


def main():
    if os.environ.get('GHOSTCORP_COLLECTION_WORKER_ENABLED', '0').lower() not in {'1', 'true', 'yes', 'on'}:
        print('Collection worker disabled.')
        return 0
    settings = load_settings()
    if settings.paused:
        print('Collection worker paused.')
        return 0
    if settings.db_path == ':memory:' or settings.db_path.startswith('file:'):
        print('Persistent SQLite file path required for collection worker.')
        return 2
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    scheduler = AdvisoryScheduler(SecurityIntelligence(AIRegistry(settings.db_path)))
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    while not _STOP.is_set():
        try:
            outcome = scheduler.run_once()
            if outcome != 'idle':
                LOG.info('collection iteration: %s', outcome)
        except Exception as exc:
            # Do not log source data, URLs or secrets; an expired lease is reclaimed.
            LOG.error('collection iteration failed: %s', type(exc).__name__)
        _STOP.wait(30)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
