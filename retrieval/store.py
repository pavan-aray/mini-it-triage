import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from retrieval import config
from retrieval.embedding import valid_vector


class IndexUnavailable(ValueError):
    """The stored knowledge snapshot could not be read safely."""


def valid_index(chunks: list[dict]) -> bool:
    return isinstance(chunks, list) and all(
        isinstance(c, dict)
        and isinstance(c.get("text"), str)
        and c["text"].strip()
        and isinstance(c.get("source_id"), str)
        and c["source_id"].strip()
        and type(c.get("chunk_index")) is int
        and c["chunk_index"] >= 0
        and valid_vector(c.get("embedding"))
        and len(c["embedding"]) == len(chunks[0]["embedding"])
        for c in chunks
    )


def save_index(chunks: list[dict]) -> None:
    """Publish a complete file so concurrent readers never see a partial write."""
    path = Path(config.INDEX_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        temp_path.write_text(json.dumps(chunks, indent=2), encoding="utf-8")
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def load_index() -> list[dict]:
    try:
        chunks = json.loads(Path(config.INDEX_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IndexUnavailable("Unreadable index") from exc
    if not valid_index(chunks):
        raise IndexUnavailable("Invalid knowledge chunks")
    return chunks


def index_exists() -> bool:
    return Path(config.INDEX_PATH).exists()


def get_source_hashes(index: list[dict]) -> dict[str, str]:
    return {c["source_id"]: c["content_hash"] for c in index}
