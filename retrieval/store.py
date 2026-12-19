import json
from pathlib import Path
from retrieval.config import INDEX_PATH


def save_index(chunks: list[dict]) -> None:
    """Write the full index to disk (atomic enough for a demo)."""
    Path(INDEX_PATH).write_text(json.dumps(chunks, indent=2))


def load_index() -> list[dict]:
    """Read the index back. Caller guarantees the file exists."""
    return json.loads(Path(INDEX_PATH).read_text())


def index_exists() -> bool:
    return Path(INDEX_PATH).exists()


def get_source_hashes(index: list[dict]) -> dict[str, str]:
    """Map source_id → content_hash from an existing index."""
    hashes: dict[str, str] = {}
    for c in index:
        hashes[c["source_id"]] = c["content_hash"]
    return hashes   