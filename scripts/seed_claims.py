"""Load the synthetic claims + guidelines into MongoDB Atlas (with embeddings).

Usage:
    python scripts/generate_claims_data.py --count 800   # if not already done
    python scripts/seed_claims.py

Without MONGODB_URI it just reports what would be loaded (the API/dashboard read
the local JSON directly, so this is only needed to populate Atlas for the live
Quick Desktop -> MCP -> Atlas path).
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_project_env  # noqa: E402
from src.claims.store import ClaimsStore  # noqa: E402
from src.memory.embeddings import active_provider  # noqa: E402


def main() -> None:
    load_project_env()

    store = ClaimsStore()
    print(f"Embedding provider: {active_provider()}")
    print(f"Local claims loaded: {len(store._claims)}; guidelines: {len(store._guidelines)}")

    if store.db is None:
        print("No MONGODB_URI set — nothing to load into Atlas. "
              "The API and dashboard already work off the local JSON.")
        return

    n = store.load_to_atlas(with_embeddings=True)
    print(f"Loaded {n} claims + {len(store._guidelines)} guidelines into Atlas "
          f"'{store.db_name}'. Now run scripts/create_indexes.py for vector search.")


if __name__ == "__main__":
    main()
