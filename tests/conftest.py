"""Test set-up. Uses the REAL policy files and a real Qdrant (in memory), but STAND-IN embedding and rerank
models (word hashing and word overlap), so the tests run offline and fast. They test the code paths
(parsing, cleaning, the policy filter, RRF, the tools, the agent loop, the API), not retrieval quality.
Retrieval quality with the real models: python -m evals.retrieval_eval
"""

import hashlib
import json
import math
import re

import pytest
from qdrant_client import QdrantClient, models

from api import config, ingest, rag

WORD = re.compile(r"[a-z0-9]+")


def _ids(text):
    return [int(hashlib.md5(w.encode()).hexdigest(), 16) % 384 for w in WORD.findall(text.lower())]


def fake_meaning(text):
    vector = [0.0] * 384
    for i in _ids(text):
        vector[i] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def fake_words(text):
    counts = {}
    for w in WORD.findall(text.lower()):
        index = int(hashlib.md5(w.encode()).hexdigest(), 16) % 100_000
        counts[index] = counts.get(index, 0) + 1.0
    return models.SparseVector(indices=list(counts), values=list(counts.values()))


class FakeReranker:
    """Score = how many question words appear in the passage."""
    def rerank(self, query, documents):
        q = set(WORD.findall(query.lower()))
        for doc in documents:
            yield float(len(q & set(WORD.findall(doc.lower()))))


@pytest.fixture(scope="session")
def policies():
    return ingest.load_policies()


@pytest.fixture()
def index(policies, monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "by_meaning", fake_meaning)
    monkeypatch.setattr(rag, "by_words", fake_words)
    monkeypatch.setattr(rag, "_reranker", FakeReranker())
    monkeypatch.setattr(config, "NOT_STATED_THRESHOLD", 1.0)
    catalog = tmp_path / "policy_catalog.json"
    catalog.write_text(json.dumps([ingest.catalog_entry(p) for p in policies]))
    monkeypatch.setattr(config, "CATALOG_PATH", catalog)
    monkeypatch.setattr(config, "COST_LOG", tmp_path / "cost_log.csv")
    client = QdrantClient(":memory:")
    rag.set_client(client)
    ingest.build_index(policies, client)
    yield client
    rag.set_client(None)
