"""CLI entrypoint for Phase 2: Build atomic chunks and save to data/processed/chunks.json."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.chunker import build_chunks


def main() -> None:
    chunks = build_chunks()
    word_counts = [len(c["document"].split()) for c in chunks]
    print(f"Total chunks created: {len(chunks)}")
    print(
        f"Document words: min={min(word_counts)}, "
        f"max={max(word_counts)}, avg={sum(word_counts)/len(word_counts):.1f}"
    )

    print("\n=== Sample Chunk 1 (Movie) ===")
    print(json.dumps(chunks[0], ensure_ascii=False, indent=2))

    series_chunk = next((c for c in chunks if c["metadata"]["type"] == "Series"), chunks[1])
    print("\n=== Sample Chunk 2 (Series) ===")
    print(json.dumps(series_chunk, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
