import json
import math
from pathlib import Path
from unittest.mock import patch

import pytest

from retrieval.pipeline import build_index, retrieve, content_hash
from retrieval.scoring import cosine_similarity, score_chunks, rank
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

FAKE_EMBEDDING = [0.1] * 384  # nomic-embed-text dimension


@pytest.fixture
def fake_ollama():
    with patch("retrieval.embedding.embed_texts", return_value=[[0.5] * 384]) as mock:
        yield mock


def test_build_index_skips_unchanged(tmp_path, fake_ollama):
    from retrieval import config
    config.INDEX_PATH = str(tmp_path / "index.json")

    # First run: builds
    build_index(ARTICLES)
    assert fake_ollama.call_count == 1

    # Second run: no changes, no embed call
    build_index(ARTICLES)
    assert fake_ollama.call_count == 1  # still 1, not 2

    # Modify one article
    changed = dict(ARTICLES)
    changed["vpn-guide"] = {"title": "VPN", "text": "New text. Different. Now."}
    build_index(changed)
    assert fake_ollama.call_count == 2  # only the changed one re-embedded


def test_retrieve_ranks_vpn_first(tmp_path, fake_ollama):
    from retrieval import config
    config.INDEX_PATH = str(tmp_path / "index.json")

    build_index(ARTICLES)

    with patch("retrieval.embedding.embed_query", return_value=[0.9] * 384):
        with patch("retrieval.scoring.cosine_similarity", side_effect=lambda q, c: 0.95 if c["source_id"] == "vpn-guide" else 0.3):
            results = retrieve("My VPN drops after sleep")

    assert results[0]["source_id"] == "vpn-guide"   