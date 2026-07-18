"""Create the Atlas Vector Search index for claims semantic/hybrid search.

Creates a vector index on `claims.embedding`. If programmatic creation isn't
supported by your tier/driver, the JSON definition is printed for the Atlas UI
(Atlas Search -> Create Index -> JSON editor).
"""
from __future__ import annotations
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_project_env  # noqa: E402


def _env(n, d=""):
    return (os.getenv(n) or d).strip()


def _definition(dim):
    return {"fields": [{"type": "vector", "path": "embedding",
                        "numDimensions": dim, "similarity": "cosine"}]}


def main():
    load_project_env()
    dim = int(_env("EMBED_DIM", "1024"))
    name = _env("CLAIMS_VECTOR_INDEX", "claims_vector_index")
    definition = _definition(dim)
    uri = _env("MONGODB_URI")
    if not uri:
        print(f"No MONGODB_URI. Paste into Atlas (collection 'claims', index '{name}'):\n")
        print(json.dumps(definition, indent=2))
        return
    from pymongo import MongoClient
    from pymongo.operations import SearchIndexModel
    db = MongoClient(uri)[_env("MONGODB_DB", "bfsi-genai")]
    try:
        db["claims"].create_search_index(
            model=SearchIndexModel(definition=definition, name=name, type="vectorSearch"))
        print(f"Requested vector index '{name}' on 'claims' (build may take a minute).")
    except Exception as exc:
        print(f"Could not auto-create '{name}': {exc}\nPaste this into Atlas Search:")
        print(json.dumps(definition, indent=2))


if __name__ == "__main__":
    main()
