"""RAG search over the policies, in TrendyTech's returns-agent style, always inside ONE policy.

    meaning search + word search (both filtered to the selected policy) -> RRF merge -> rerank -> top 5
    If the best reranked score is below NOT_STATED_THRESHOLD -> "Not stated in this policy."

The index is built once by `python -m api.ingest`; this file only reads it.
"""

import atexit
import json
import re
import threading

from qdrant_client import QdrantClient, models

from api import config

_client = None
_reranker = None
_lock = threading.Lock()     # the embedding models are not safe to use from two threads at once


# Turns text into a "meaning" vector: "bumper cracked" matches "accidental damage"
def by_meaning(text):
    return models.Document(text=text, model=config.DENSE_MODEL)


# Turns text into a "words" vector (BM25): "windscreen" matches "windscreen"
def by_words(text):
    return models.Document(text=text, model=config.SPARSE_MODEL)


def get_client():
    global _client
    if _client is None:
        if config.QDRANT_URL:
            _client = QdrantClient(url=config.QDRANT_URL)
        else:
            config.QDRANT_PATH.parent.mkdir(parents=True, exist_ok=True)
            _client = QdrantClient(path=str(config.QDRANT_PATH))
        atexit.register(close_client)    # close while Python is still running, so exit prints no warning
    return _client


def close_client():
    """Closes Qdrant and frees the local folder's lock. Called automatically at exit."""
    global _client
    if _client is not None:
        _client.close()
        _client = None


def set_client(client):
    """Lets tests use their own Qdrant (for example ':memory:')."""
    global _client
    _client = client


def get_reranker():
    global _reranker
    if _reranker is None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        _reranker = TextCrossEncoder(config.RERANK_MODEL)
    return _reranker


def load_catalog():
    """The policy list written by ingest: names, excesses, clause numbers."""
    if not config.CATALOG_PATH.exists():
        raise FileNotFoundError("No policy index yet. Run: python -m api.ingest")
    return {p["policy_id"]: p for p in json.loads(config.CATALOG_PATH.read_text(encoding="utf-8"))}


def _only(policy_id):
    """Filter: children of the selected policy only. Every search uses it."""
    return models.Filter(must=[
        models.FieldCondition(key="policy_id", match=models.MatchValue(value=policy_id)),
        models.FieldCondition(key="level", match=models.MatchValue(value="child")),
    ])


def _search(policy_id, question, top_k):
    client = get_client()
    if not client.collection_exists(config.COLLECTION):
        raise FileNotFoundError("No policy index yet. Run: python -m api.ingest")
    only_this_policy = _only(policy_id)

    # Steps 1-3: meaning search + word search, each inside the policy, merged with RRF
    result = client.query_points(
        config.COLLECTION,
        prefetch=[
            models.Prefetch(query=by_meaning(question), using="meaning", filter=only_this_policy, limit=config.PREFETCH_K),
            models.Prefetch(query=by_words(question), using="words", filter=only_this_policy, limit=config.PREFETCH_K),
        ],
        query=models.RrfQuery(rrf=models.Rrf(k=60)),
        query_filter=only_this_policy,
        limit=config.PREFETCH_K,
        with_payload=True,
    )
    candidates = [point.payload for point in result.points]
    if not candidates:
        return []

    # Step 4: rerank on the same text that was embedded (policy, section, clause title, clause text)
    texts = []
    for c in candidates:
        head = f"{c['policy_id']} {c['policy_name']}. {c['section']}."
        if c["clause_id"]:
            head += f" Clause {c['clause_id']} {c['clause_title']}."
        texts.append(f"{head}\n{c['text']}")
    scores = list(get_reranker().rerank(question, texts))

    # Step 5: best first, keep top_k
    ranked = sorted(zip(scores, candidates), key=lambda pair: pair[0], reverse=True)[:top_k]
    return [{
        "policy_id": c["policy_id"],
        "policy_name": c["policy_name"],
        "section": c["section"],
        "clause_id": c["clause_id"],
        "clause_title": c["clause_title"],
        "type": c["type"],
        "text": c["text"],
        "score": round(float(score), 3),
    } for score, c in ranked]


def search_policy(policy_id, question, top_k=config.TOP_K, threshold=None):
    """Top chunks for the question inside one policy, or not_stated=True when nothing matches well enough."""
    threshold = config.NOT_STATED_THRESHOLD if threshold is None else threshold
    with _lock:
        chunks = _search(policy_id, question, top_k)
    best = chunks[0]["score"] if chunks else None
    if best is None or best < threshold:
        return {"policy_id": policy_id, "not_stated": True, "message": config.NOT_STATED,
                "best_score": best, "threshold": threshold, "chunks": []}
    return {"policy_id": policy_id, "not_stated": False, "best_score": best, "threshold": threshold, "chunks": chunks}


def get_parent_section(policy_id, section):
    """The whole parent section (for showing the panel, or for a fuller citation)."""
    points, _ = get_client().scroll(config.COLLECTION, scroll_filter=models.Filter(must=[
        models.FieldCondition(key="policy_id", match=models.MatchValue(value=policy_id)),
        models.FieldCondition(key="level", match=models.MatchValue(value="parent")),
        models.FieldCondition(key="section", match=models.MatchValue(value=section)),
    ]), limit=1, with_payload=True)
    return points[0].payload["text"] if points else None


def policy_scope(policy_id):
    """What the selected policy insures, for prompt v3: name, type, cover titles and the Definitions lines
    (read from the index, so the agent can quote them even when a search returns nothing above the threshold)."""
    entry = load_catalog()[policy_id]
    with _lock:
        text = get_parent_section(policy_id, "Definitions") or ""
    definitions = [re.sub(r"\*\*", "", line).lstrip("- ").strip() for line in text.splitlines() if line.strip()]
    return {
        "policy_id": policy_id,
        "policy_name": entry["policy_name"],
        "type": entry["type"],
        "cover_summary": entry["cover_summary"],
        "definitions": definitions,     # e.g. "Building: the home building listed on the policy schedule, ..."
    }
