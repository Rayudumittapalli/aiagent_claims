# ClaimCheck — insurance claims & coverage agent (Squad 21)

ClaimCheck answers "is my claim likely covered?" for one of 5 **synthetic** policies (P1–P5, car and home, no health).
It finds the clause in the chosen policy, gives the outcome in fixed words (Likely covered / Likely not covered /
Needs human review), quotes the clause, states the excess, gives next steps and, when asked, writes an FNOL
**draft** (never a submitted claim). It follows TrendyTech's returns-agent pattern: LangChain `create_agent`,
4 tools, versioned prompts, Qdrant hybrid search with reranking, and a simple Streamlit agent UI.

General information only, not financial or legal advice. Final decision by the insurer.

## Run it

```bash
pip install -r requirements.txt          # Python 3.12+
cp .env.example .env                     # add your key; choose LLM_PROVIDER=openai or groq
python -m api.ingest                     # build the index once (again only if a policy file changes)
python -m evals.calibrate_threshold      # rerun after changing models or policies (see below)
streamlit run app.py                     # the chat UI
uvicorn api.main:app --reload            # or the API: GET /health, GET /policies, POST /chat
pytest                                   # 37 tests, offline, no key needed
```

The first `ingest` downloads 3 small models from Hugging Face (about 150 MB): `BAAI/bge-small-en-v1.5`,
`Qdrant/bm25`, `Xenova/ms-marco-MiniLM-L-6-v2`.

The local index (`data/qdrant_db/`) can be opened by one process at a time. To run the UI and the API together,
start a Qdrant server (`docker run -p 6333:6333 qdrant/qdrant`), set `QDRANT_URL=http://localhost:6333` in `.env`,
and run ingest again.

## Folder layout

```
app.py                 Streamlit UI (TrendyTech's agent UI, adapted): choose policy -> chat -> FNOL draft
api/config.py          all settings (paths, models, top k, threshold, LLM provider, prices)
api/ingest.py          policy files -> cleaning -> parent-child chunks -> Qdrant + data/policy_catalog.json
api/rag.py             hybrid search + RRF + rerank, always filtered to the selected policy
api/tools.py           search_policy, get_excess, check_documents, draft_fnol
api/prompts.py         system prompts v1 (Week 1 design draft), v2, v3 (current)
api/agent.py           the agent, one turn (run_turn), token and cost logging
api/main.py            FastAPI
data/policies/         P1–P5 + README, exactly as approved on 12 Dec 2026 (unchanged)
evals/                 15 cases + 4 extra (S01-S04), code checks, eval runner, retrieval eval, threshold calibration, motor demo flow
tests/                 pytest
```

## RAG design (Qdrant)

**Ingest** (`python -m api.ingest`, or `--dry-run` to print every chunk and every removal without writing):

1. Reads `data/policies/P1-…md` to `P5-…md`. The files are never edited.
2. **Cleaning, in memory only.** The approved files contain eval answers and team notes. If those were embedded,
   search would hand the LLM the expected eval answers and inflate the eval score. Ingest removes exactly these
   (it prints each removal; on 13 Dec it removed 13 eval lines, 2 open-decision notes, 8 clause flags,
   4 design notes, 5 cross-references, 1 limit note, 1 demo-figure note and 1 eval reference):
   - lines starting `*Eval:` (for example `*Eval: E01 — … Likely covered, $650 excess.*`)
   - lines starting `**Open team decision` (E07 and E14 notes in P1)
   - the `**[ADDED]**` and `**[RENUMBERED — …]**` flags in clause headings (kept as `flag` metadata, not as text)
   - the sentences "This clause number is not in the design's clause list … confirm the number." and
     "This exclusion is listed in the design's table … confirm the number." (P1 4.6, P1 5.4, P3 5.3, P4 5.3)
   - the cross-references "(Same wording as P3, Clause 4.1.)", "(Same as P4, Clause 5.2.)" etc. in P5, so the
     LLM never cites another policy's clause for P5
   - P1 Limits: "If the team adds a limit … depends on it."; P2 Limits: "(synthetic demo figure — …)"
   - P5 Clause 6.1: the words " as stated in the evals" (the rule itself, "$750 building / $500 contents", stays)
   - the preamble above the first `##` heading (title, metadata, source note). Policy ID, name, type and
     standard excess are read from it as metadata.
3. **Checks — ingest stops if one fails:** P1–P5 all present; each has Cover, Exclusions, Excess, Limits and
   Definitions; no clause number used twice in a file; every clause an eval cites exists; nothing that looks like
   eval text or a team note is left in any chunk; the header excess matches the file's own Excess clause.
4. **Parent-child chunking by clause.** Child = one `### Clause X.Y — Title` (Limits and Definitions, which have no
   clause numbers, are one child each). Parent = the whole `##` section. Both are stored; children are searched,
   the parent section is what is cited. A clause over ~500 tokens would be split at sentence ends with ~50 tokens
   of overlap (none of the 5 policies has one that long). Result: 47 child chunks + 25 parent sections.
5. **Metadata on every chunk:** `policy_id`, `policy_name`, `section`, `clause_id`, `clause_title`, `type`
   (cover / exclusion / excess / limit / definition), `level`, `parent_id`, `flag`, `source_file`.
   Each file keeps its own clause numbers (P2 uses 3.1/3.2; P5 has contents at 4.3–4.5 and exclusions 5.1–5.4).
6. Every chunk gets two vectors: "meaning" (`BAAI/bge-small-en-v1.5`, 384-d, cosine) and "words" (`Qdrant/bm25`).
   Collection: `claimcheck_policies`. The embedding models are frozen: change one and re-run ingest.

**Search** (`search_policy`, every call): meaning search (10) + word search (10), **both filtered to the selected
`policy_id`** → RRF merge → rerank with `Xenova/ms-marco-MiniLM-L-6-v2` → **top 5** child chunks with text,
section, clause number and score.

### "Not stated in this policy" threshold

If the best reranked score is below the threshold, `search_policy` returns no chunks and `not_stated: true`, and
the agent says "Not stated in this policy." **Current value: -8.61**, calibrated 14 Dec 2026 on Venkat's laptop
(bge-small + bm25 + ms-marco-MiniLM-L-6-v2): in-scope min -7.372 (E01), out-of-scope max -9.849. The old
provisional -4.0 would have blocked E01, E10, E04 and E13, which the policies do answer.

Two things to know about this value:
- E01 sits only about 1.2 above the threshold, and the calibration scores the customer's own message, while the
  agent searches with a question the LLM writes. Watch E01 in `python -m evals.run_evals`.
- Eight harder car and home questions (hire car, towing, locksmith, earthquake, hotel after a fire, power surge,
  injured pedestrian or visitor) were added to `evals/calibrate_threshold.py` after this run. Rerun it; if the
  suggestion changes, put the new value in `.env` as `NOT_STATED_THRESHOLD=…` (or `api/config.py`) and update this
  paragraph with the value and the date.

## Prompts

`api/prompts.py` keeps every version, so evals can compare them. `CURRENT` is the one the app, the API and the
motor flow use.

| Version | What it is |
|---|---|
| v1 | the Week 1 design draft prompt, word for word, plus today's date |
| v2 | v1's job plus working steps and the fixed answer format (Outcome / Why / Clause cited / Excess / Next steps) |
| v3 (current, 14 Dec 2026) | v2 plus the selected policy's facts and a rule for property the policy does not insure |

**What changed in v3, and why.** On 14 Dec Venkat chose P5 (home building and contents) and asked "My car was drowned,
was it covered?". v2 asked whether it was flood or a burst pipe, then answered Needs human review with "Not stated in
this policy" and the home excess. The right answer is Likely not covered, because a home policy does not insure a car.
v2 had no rule for that, and the agent did not know what kind of policy it was reading. v3 changes two things:
- Before every LLM call, `api/agent.py` fills `{policy}` in the prompt with the selected policy's id, name, type
  (Car (motor) or Home), what it insures, and its Definitions, read from the index by `rag.policy_scope()`. So the
  agent has the exact text to quote even when a search for "car" on P5 returns nothing above the threshold.
  v1 and v2 are unchanged and still get no policy facts.
- A new rule: if the customer's own item is a vehicle on a Home policy, or their own home or household contents on a
  Car (motor) policy, the answer is Likely not covered at once, with no question first and no search. It cites
  `<policy>, Definitions - "<exact definition>"` (no clause number), says it is a home or motor policy, suggests
  checking their other insurance, and gives Excess: Not applicable (likely no cover). Everything else (a phone
  stolen from a car, someone else's fence, contents on a building-only policy) follows the v2 steps.

**Compare v2 and v3** (needs a key; each command writes its own report in `evals/results/`):

```
python -m evals.run_evals v2 1 --with-scope
python -m evals.run_evals v3 1 --with-scope
```

Read the two `run_v2_*.md` and `run_v3_*.md` reports side by side: the 13-case pass rate should not drop, and the
"Extra cases S01-S04" line should go up for v3. Use 3 runs per case (`v3 3 --with-scope`) before trusting a
difference, because the LLM's answers vary from run to run.

## Tools

| Tool | LLM gives | Returns | Notes |
|---|---|---|---|
| `search_policy` | `question` | top 5 chunks (text, policy, section, clause, score) or `not_stated` | policy filter always on |
| `get_excess` | `event_type` | `excess_aud`, `excess_text`, `clause` | read from each file's own header and Excess clause (P5: $750 building / $500 contents) |
| `check_documents` | `event_type` | `documents_needed` | a fixed demo checklist in `api/tools.py`, not policy wording |
| `draft_fnol` | `incident_date`, `description`, `damage`, `outcome`, `clause`, `event_type` | FNOL JSON (pydantic): status DRAFT, policy, date, description, damage, outcome, clause, excess, documents_needed, contact_name (blank), declaration | refuses a clause that is not in the policy; `clause="Definitions"` is accepted only with Likely not covered (v3); calls the excess and document lookups itself |

Two changes from the Week 1 tool spec, on purpose:
- `policy_id` is **not** an LLM argument. The app passes the chosen policy as `runtime.context["policy_id"]`
  (like `customer_id` in TrendyTech's sample), so the LLM cannot search or cite another policy.
- `draft_fnol` also takes `event_type`, which it needs to look up the excess and the documents.

## LLM, cost

Switch in `.env`, no code change: `LLM_PROVIDER=openai` (`gpt-6-luna`, the squad's agreed model) or
`LLM_PROVIDER=groq` (`openai/gpt-oss-120b`, as in TrendyTech's sample). Every agent turn adds a row to
`logs/cost_log.csv` (provider, model, policy, input/output tokens, cost). Cost uses $0.10 / $0.50 per 1M
input / output tokens for gpt-6-luna (brief Section 11); for other models it logs tokens and "unknown" cost.
The UI sidebar shows the session's tokens and cost.

## Evals

| Command | Needs a key | What it does |
|---|---|---|
| `python -m evals.retrieval_eval` | no | is the expected clause in the top 5 for each case? -> `evals/results/retrieval_eval.md` |
| `python -m evals.calibrate_threshold` | no | in-scope vs out-of-scope scores -> suggested threshold |
| `python -m evals.motor_flow` | yes | the demo flow: E01 on P1, then the FNOL draft, with checks |
| `python -m evals.run_evals [v1\|v2\|v3] [runs] [E01,E05] [--scope\|--with-scope]` | yes | the eval cases with code checks -> CSV + report in `evals/results/` |

Cases and pass rules: `evals/eval_cases.md`. **E07 and E14 are built in but never run** until the team writes
their expected answers down.

**Extra cases S01-S04** (`SCOPE_CASES` in `evals/golden_dataset.py`, added 14 Dec 2026) are separate from E01-E15 and
never count in the 13-case pass rate or the Agent Quality points: S01 car drowned in a lake on P5, S02 hail-dented
car on P3, S03 storm-damaged house roof on P1, S04 laptop and TV stolen from a locked house on P1. Each expects
Likely not covered, no question first, `<policy>, Definitions` with an exact quote of one of that policy's
definitions, and no excess amount. `--scope` runs only these, `--with-scope` runs the 13 and then these.

## What has and has not been run

**13 Dec 2026, build environment:** `python -m api.ingest --dry-run` on the real P1–P5 (all checks pass) and
`pytest` (37 passed). The tests use the real policy files and a real in-memory Qdrant, but stand-in
embedding/rerank models and a scripted LLM, so they prove the code paths, not retrieval quality or answer quality.

**14 Dec 2026, Venkat's laptop (real models, no LLM):**
- `python -m api.ingest`: 72 points indexed (47 clause chunks, 25 sections), all checks passed.
- `python -m evals.calibrate_threshold`: threshold set to -8.61 (see "Not stated" threshold above).
- `python -m evals.retrieval_eval`: expected clause in the top 5 for **12/12** ready cases, mean reciprocal rank
  **0.96**. Every case had its clause at rank 1 except E03 (P5), where Clause 4.5 Contents: Water (Burst Pipe)
  came first and the expected Clause 4.2 Building: Water (Burst Pipe) second. Both are about the same burst pipe
  (the message mentions the floor and contents). The scoring still expects 4.2 only, because E03's expected
  citation is P5, 4.2; change that only if the team changes the eval.

**14 Dec 2026, build environment:** prompt v3 and S01-S04 added; `pytest` 47 passed (scripted LLM, so this proves
the wiring and the scoring, not what a real LLM answers). v3 has not been run with a real LLM yet.

**14 Dec 2026, Venkat's laptop, Streamlit app with gpt-6-luna and prompt v2:** a few chats on P5 (a burst pipe
question, then "my car was drowned", which led to v3). No scores were recorded from these.

**Not run yet:** the motor flow with a real LLM (`python -m evals.motor_flow`), the eval cases
(`python -m evals.run_evals`), prompt v3 with a real LLM, and the calibration rerun with the 8 harder questions.

## Not built yet (Week 2 list)

Conversation memory beyond the in-session checkpointer, MCP, live guardrail middleware, human-in-the-loop
escalation, deployment. `POST /claim/draft` from the Week 1 design is covered by `POST /chat` (the FNOL draft
comes back in its `fnol_draft` field).
