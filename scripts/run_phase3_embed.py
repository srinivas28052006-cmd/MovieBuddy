"""CLI entrypoint for Phase 3: Embed all 3,000 chunks and store in data/chroma."""

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.vector_store import (
    DEFAULT_CHROMA_DIR,
    embed_and_store_chunks,
    get_chroma_collection,
    query_collection,
)


def main() -> None:
    stats = embed_and_store_chunks()
    print("=== Phase 3 Embedding & ChromaDB Summary ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    # Verify persistence by querying from disk
    t0 = time.perf_counter()
    collection = get_chroma_collection(DEFAULT_CHROMA_DIR)
    res = query_collection(
        "light heartwarming movie about college friendship",
        n_results=3,
        where={"language": "Hindi"},
    )
    q_ms = (time.perf_counter() - t0) * 1000
    print(f"\nVerified persisted count: {collection.count()} (query took {q_ms:.1f} ms)")
    print("Sample top 3 Hindi matches:")
    for tid, meta, dist in zip(
        res["ids"][0], res["metadatas"][0], res["distances"][0]
    ):
        print(
            f"  - {tid}: {meta['title']} ({meta.get('release_year')}) "
            f"| rating={meta.get('rating')} | dist={dist:.4f}"
        )


if __name__ == "__main__":
    main()
