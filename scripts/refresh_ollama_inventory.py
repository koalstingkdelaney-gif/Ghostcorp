"""Opt-in one-shot local inventory for a separately provisioned scheduler."""
import os

from app.ai_intelligence import AIRegistry
from app.config import load_settings
from app.ollama_inventory import InventoryError, OllamaInventory


def main():
    if os.environ.get('GHOSTCORP_OLLAMA_INVENTORY_ENABLED', '0').strip().lower() not in {'1', 'true', 'yes', 'on'}:
        print('Local model inventory disabled.')
        return 0
    settings = load_settings()
    if settings.paused:
        print('Local model inventory paused.')
        return 0
    if settings.db_path == ':memory:' or settings.db_path.startswith('file:'):
        print('Persistent SQLite file path required.')
        return 2
    origin = os.environ.get('GHOSTCORP_OLLAMA_INVENTORY_ORIGIN', 'http://127.0.0.1:11434')
    try:
        result = OllamaInventory(AIRegistry(settings.db_path)).refresh(origin, 'scheduled_ollama_inventory')
    except InventoryError:
        print('Local inventory unavailable; wait for the next scheduled run.')
        return 1
    print(f"Local inventory complete; received={result['received']}; execution remains unapproved.")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
