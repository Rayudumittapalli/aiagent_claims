"""All ClaimCheck settings in one place. Keys and the LLM choice come from .env (see .env.example)."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# ---------- files
POLICIES_DIR = ROOT / "data" / "policies"          # the 5 approved policy files, unchanged
QDRANT_PATH = ROOT / "data" / "qdrant_db"          # local Qdrant, written by `python -m api.ingest` (gitignored)
CATALOG_PATH = ROOT / "data" / "policy_catalog.json"   # policy list, clauses and excesses, written by ingest
COST_LOG = ROOT / "logs" / "cost_log.csv"          # one row per agent turn (gitignored)

# ---------- vector store
# Local folder by default. Only one process can open a local Qdrant folder at a time,
# so to run the Streamlit app and the API together, start a Qdrant server and set QDRANT_URL.
QDRANT_URL = os.getenv("QDRANT_URL") or None
COLLECTION = "claimcheck_policies"

# ---------- retrieval (same models as TrendyTech's returns agent; frozen: change one -> re-run ingest)
DENSE_MODEL = "BAAI/bge-small-en-v1.5"     # "meaning" vector
DENSE_SIZE = 384
SPARSE_MODEL = "Qdrant/bm25"               # "words" vector
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
PREFETCH_K = 10                            # candidates from each search before the RRF merge
TOP_K = 5                                  # chunks given to the LLM (design: top 5)

# If the best reranked chunk scores below this, search_policy returns "Not stated in this policy".
# Calibrated 14 Dec 2026 with evals/calibrate_threshold.py on Venkat's laptop: in-scope min -7.372 (E01),
# out-of-scope max -9.849. Rerun after changing models, policies or the question lists (see README).
NOT_STATED_THRESHOLD = float(os.getenv("NOT_STATED_THRESHOLD", "-8.61"))

# ---------- LLM: switch in .env, no code change
#   LLM_PROVIDER=openai   gpt-6-luna (the squad's agreed model, OPENAI_API_KEY)
#   LLM_PROVIDER=groq     openai/gpt-oss-120b on Groq (GROQ_API_KEY), as in TrendyTech's sample
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").strip().lower()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# USD per 1M tokens (input, output). gpt-6-luna: squad brief, Section 11.
# A model not listed here is logged with its tokens and cost "unknown".
PRICES_PER_MILLION = {
    "gpt-6-luna": (0.10, 0.50),
}

DISCLAIMER = "General information only, not financial or legal advice. Final decision by the insurer."
OUTCOMES = ("Likely covered", "Likely not covered", "Needs human review")
NOT_STATED = "Not stated in this policy."
