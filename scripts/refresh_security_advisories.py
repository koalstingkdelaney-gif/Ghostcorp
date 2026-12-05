"""Opt-in one-shot GitHub advisory refresh for a provisioned scheduler.

No scan, task execution, provider signup, email, or payment. A scheduler must
provide durable SQLite storage and respect GitHub's rate limits.
"""
import os

from app.ai_intelligence import AIRegistry
from app.config import load_settings
from app.security_intelligence import SecurityIntelligence, SourceError


def main() -> int:
    if os.environ.get('GHOSTCORP_SECURITY_ADVISORIES_ENABLED', '0').lower() not in {'1', 'true', 'yes', 'on'}:
        print('Security advisory refresh disabled.')
        return 0
    settings = load_settings()
    if settings.paused:
        print('Security advisory refresh paused.')
        return 0
    if settings.db_path == ':memory:':
        print('Persistent SQLite path required for scheduled advisory refresh.')
        return 2
    try:
        result = SecurityIntelligence(AIRegistry(settings.db_path)).refresh('scheduled_advisory_refresh')
    except SourceError:
        print('Advisory source unavailable; wait for the next scheduled run.')
        return 1
    print(f"Advisory refresh completed; received={result['received']} source=github-public-advisories")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
