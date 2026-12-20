from unittest.mock import patch

import pytest

from retrieval.pipeline import build_index, retrieve, content_hash
from retrieval.scoring import cosine_similarity, rank
from retrieval.chunking import chunk_text
from retrieval.articles import ARTICLES


# --- scoring (pure math, no I/O) ---


def test_cosine_identical_vectors_is_one():
    v = [1.0, 2.0, 3.0]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_orthogonal_vectors_is_zero():
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_rank_returns_top_k():
    chunks = [
        {"text": "a", "embedding": [1, 0], "score": 0.2},
        {"text": "b", "embedding": [0, 1], "score": 0.9},
        {"text": "c", "embedding": [1, 1], "score": 0.5},
    ]
    top = rank(chunks, top_k=2)
    assert [c["text"] for c in top] == ["b", "c"]


# --- chunking ---


def test_chunk_text_respects_size():
    text = "One. Two. Three. Four."
    chunks = chunk_text(text, chunk_size=2)
    assert chunks == ["One. Two.", "Three. Four."]


# --- hash check ---


def test_content_hash_changes_with_text():
    assert content_hash("hello") != content_hash("hello!")


# --- pipeline (mock Ollama) ---


@pytest.fixture
def fake_ollama(tmp_path, monkeypatch):
    monkeypatch.setattr("retrieval.config.INDEX_PATH", str(tmp_path / "index.json"))

    def vectors(texts):
        return [[1, 0] if "VPN" in text else [0, 1] for text in texts]

    with patch("retrieval.pipeline.embed_texts", side_effect=vectors) as mock:
        yield mock


def test_build_index_skips_unchanged(fake_ollama):
    build_index(ARTICLES)
    build_index(ARTICLES)
    assert fake_ollama.call_count == 1
    build_index({**ARTICLES, "vpn-guide": {"text": "New text. Different. Now."}})
    assert fake_ollama.call_count == 2
    fake_ollama.assert_called_with(["New text. Different.", "Now."])


def test_retrieve_ranks_vpn_first(fake_ollama):
    build_index(ARTICLES)
    with patch("retrieval.pipeline.embed_query", return_value=[1, 0]):
        results = retrieve("My VPN drops after sleep")
    assert results[0]["source_id"] == "vpn-guide"


def test_sync_removes_deleted_sources_even_when_nothing_changed(fake_ollama):
    from retrieval.store import load_index

    build_index(ARTICLES)
    build_index({"vpn-guide": ARTICLES["vpn-guide"]})
    assert {c["source_id"] for c in load_index()} == {"vpn-guide"}
    build_index({})
    assert load_index() == []
    assert retrieve("Question") == []
    assert fake_ollama.call_count == 1


def test_partial_embedding_batch_preserves_index(fake_ollama):
    from retrieval.store import load_index

    build_index(ARTICLES)
    before = load_index()
    fake_ollama.side_effect = lambda texts: []
    with pytest.raises(ValueError):
        build_index({"new": {"text": "New."}})
    assert load_index() == before
