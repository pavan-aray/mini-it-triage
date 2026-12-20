import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from retrieval import config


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
    return json.loads(Path(config.INDEX_PATH).read_text(encoding="utf-8"))


def index_exists() -> bool:
    return Path(config.INDEX_PATH).exists()


def get_source_hashes(index: list[dict]) -> dict[str, str]:
    return {c["source_id"]: c["content_hash"] for c in index}
