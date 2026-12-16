"""Ingest: read the 5 policy files -> clean -> parent-child chunks -> Qdrant (+ policy_catalog.json).

    python -m api.ingest            build the index (run once, and again only if a policy file changes)
    python -m api.ingest --dry-run  show the chunks and what cleaning removed, write nothing

The policy files stay exactly as approved. Cleaning happens only in memory, here, so the LLM never sees
eval answers or team notes that sit inside the files (see DROP_LINES / DROP_INLINE below and the README).

Chunking (parent-child, by clause):
    parent = one "##" section of a policy (Cover, Exclusions, Excess, Limits, Definitions), whole
    child  = one "### Clause X.Y" inside it; a section with no clauses (Limits, Definitions) is one child
    Children are searched; the parent section is what gets cited. Both are stored.
"""

import json
import re
import sys
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path

from api import config

# ======================================== 1. CLEANING RULES (what never reaches the index)

# Whole lines that are removed
DROP_LINES = {
    "eval answer line": re.compile(r"^\*Eval:.*$"),                       # *Eval: E01 — ... Likely covered, $650 excess.*
    "open team decision": re.compile(r"^\*\*Open team decision.*$"),      # **Open team decision (E07):** ...
}

# Text removed from inside a line
DROP_INLINE = {
    "clause flag": re.compile(r"\s*\*\*\[(?:ADDED|RENUMBERED)[^\]]*\]\*\*"),          # **[ADDED]**, **[RENUMBERED — P4, Clause 4.1]**
    "design note": re.compile(r"\s*This (?:clause number|exclusion) is (?:not in|listed in) the design's.*?the team should confirm the number\."),
    "cross-reference": re.compile(r"\s*\(Same (?:wording )?as [^)]*\)"),             # (Same wording as P3, Clause 4.1.)
    "limit note": re.compile(r"\s*If the team adds a limit.*?depends on it\."),
    "demo-figure note": re.compile(r"\s*\(synthetic demo figure[^)]*\)"),
    "eval reference": re.compile(r" as stated in the evals"),
}

# Nothing that matches this may be left in any chunk after cleaning. Ingest stops if it finds one.
LEAK_CHECK = re.compile(r"\beval|\bE\d{2}\b|\bteam\b|\bdesign\b|\[ADDED|\[RENUMBERED|confirm the number", re.IGNORECASE)

SECTION_TYPES = {"Cover": "cover", "Exclusions": "exclusion", "Excess": "excess", "Limits": "limit", "Definitions": "definition"}

# Every clause an eval case cites must exist (Squad brief Section 25 / policy README).
EVAL_CITATIONS = {
    "P1": ["4.2", "4.3", "4.4", "4.5", "5.1", "5.2", "5.3"],
    "P2": ["3.1", "3.2"],
    "P3": ["5.1", "5.2"],
    "P4": ["4.2", "5.2"],
    "P5": ["4.2"],
}

H1 = re.compile(r"^#\s+(P\d)\s+—\s+(.+?)\s*(?:\(SYNTHETIC\))?\s*$")
H2 = re.compile(r"^##\s+(.+?)\s*$")
H3 = re.compile(r"^###\s+Clause\s+(\d+\.\d+)\s+—\s+(.+?)\s*$")
META = re.compile(r"^\*\*(Policy ID|Type|Standard excess):\*\*\s*(.+?)\s*$")
FLAG = re.compile(r"\[(ADDED|RENUMBERED)")
MONEY = re.compile(r"\$([\d,]+)(?:\s+(building|contents))?")

APPROX_TOKENS_PER_WORD = 4 / 3       # rough count, good enough to decide when to split a clause
MAX_CHILD_TOKENS = 500
OVERLAP_TOKENS = 50


# ======================================== 2. PARSING

@dataclass
class Chunk:
    chunk_id: str
    level: str                 # "child" or "parent"
    policy_id: str
    policy_name: str
    section: str               # Cover / Exclusions / Excess / Limits / Definitions
    type: str                  # cover / exclusion / excess / limit / definition
    clause_id: str | None      # "4.2", or None for a section without clauses
    clause_title: str | None
    text: str                  # what the LLM reads
    parent_id: str | None = None
    part: int = 1              # >1 only if a long clause was split
    flag: str | None = None    # ADDED / RENUMBERED, kept as metadata only
    source_file: str = ""

    def embed_text(self):
        """Text that is embedded: policy, section and clause title help both searches."""
        head = f"{self.policy_id} {self.policy_name}. {self.section}."
        if self.clause_id:
            head += f" Clause {self.clause_id} {self.clause_title}."
        return f"{head}\n{self.text}"


@dataclass
class Policy:
    policy_id: str
    policy_name: str
    type: str
    standard_excess: str
    source_file: str
    chunks: list = field(default_factory=list)
    dropped: list = field(default_factory=list)     # (rule, text) pairs removed by cleaning


def clean_line(line, dropped):
    for rule, pattern in DROP_LINES.items():
        if pattern.match(line.strip()):
            dropped.append((rule, line.strip()))
            return None
    for rule, pattern in DROP_INLINE.items():
        for match in pattern.finditer(line):
            dropped.append((rule, match.group(0).strip()))
        line = pattern.sub("", line)
    return line.rstrip()


def split_long(text):
    """Splits a clause longer than MAX_CHILD_TOKENS at sentence ends, with about OVERLAP_TOKENS of overlap."""
    if len(text.split()) * APPROX_TOKENS_PER_WORD <= MAX_CHILD_TOKENS:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    parts, current = [], []
    for sentence in sentences:
        candidate = current + [sentence]
        if current and len(" ".join(candidate).split()) * APPROX_TOKENS_PER_WORD > MAX_CHILD_TOKENS:
            parts.append(" ".join(current))
            overlap = []                       # carry the last sentences forward, up to the overlap size
            for prev in reversed(current):
                if len(" ".join([prev] + overlap).split()) * APPROX_TOKENS_PER_WORD > OVERLAP_TOKENS:
                    break
                overlap.insert(0, prev)
            current = overlap + [sentence]
        else:
            current = candidate
    if current:
        parts.append(" ".join(current))
    return parts


def chunk_id(policy_id, key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"claimcheck/{policy_id}/{key}"))


def parse_policy(path: Path) -> Policy:
    lines = path.read_text(encoding="utf-8").splitlines()
    first = H1.match(lines[0])
    if not first:
        raise ValueError(f"{path.name}: first line is not '# P<n> — <name>'")
    meta = {}
    for line in lines:
        found = META.match(line)
        if found:
            meta[found.group(1)] = found.group(2)
    policy = Policy(first.group(1), first.group(2).strip(), meta.get("Type", ""), meta.get("Standard excess", ""), path.name)
    if meta.get("Policy ID") != policy.policy_id:
        raise ValueError(f"{path.name}: Policy ID line does not match the title")

    # Walk the file: sections (##) hold clauses (###). Everything before the first ## is the preamble.
    sections = []            # [(section_name, [(clause_id, title, flag, [body lines])])]
    for line in lines:
        h2, h3 = H2.match(line), H3.match(line)
        if h2:
            sections.append((h2.group(1), []))
        elif not sections:
            continue                                         # preamble: title, metadata, source note
        elif h3:
            title_raw = h3.group(2)
            flag = FLAG.search(title_raw)
            title = clean_line(title_raw, policy.dropped).strip()
            sections[-1][1].append((h3.group(1), title, flag.group(1) if flag else None, []))
        else:
            if not sections[-1][1]:
                sections[-1][1].append((None, None, None, []))  # body of a section without clauses
            sections[-1][1][-1][3].append(line)

    for section, clauses in sections:
        if section not in SECTION_TYPES:
            raise ValueError(f"{path.name}: unexpected section '{section}'")
        ctype = SECTION_TYPES[section]
        parent = chunk_id(policy.policy_id, f"section/{section}")
        parent_lines = []
        for clause_id, title, flag, body in clauses:
            cleaned = [c for c in (clean_line(b, policy.dropped) for b in body) if c is not None]
            text = "\n".join(c for c in cleaned if c.strip()).strip()
            if not text:
                continue
            if clause_id:
                parent_lines.append(f"Clause {clause_id} — {title}\n{text}")
            else:
                parent_lines.append(text)
            for number, piece in enumerate(split_long(text), start=1):
                key = f"clause/{clause_id or section}/{number}"
                policy.chunks.append(Chunk(chunk_id(policy.policy_id, key), "child", policy.policy_id, policy.policy_name,
                                           section, ctype, clause_id, title, piece, parent, number, flag, path.name))
        policy.chunks.append(Chunk(parent, "parent", policy.policy_id, policy.policy_name, section, ctype,
                                   None, None, "\n\n".join(parent_lines), None, 1, None, path.name))
    return policy


def excess_from_header(policy):
    """'$750 building / $500 contents — see Clause 6.1' -> ({'building': 750, 'contents': 500}, '6.1')."""
    amounts = {}
    for amount, label in MONEY.findall(policy.standard_excess):
        amounts[label or "standard"] = int(amount.replace(",", ""))
    clause = re.search(r"Clause\s+(\d+\.\d+)", policy.standard_excess)
    return amounts, clause.group(1) if clause else None


# ======================================== 3. CHECKS (ingest stops if one fails)

def validate(policies):
    problems = []
    ids = sorted(p.policy_id for p in policies)
    if ids != ["P1", "P2", "P3", "P4", "P5"]:
        problems.append(f"expected policies P1-P5, found {ids}")
    for p in policies:
        children = [c for c in p.chunks if c.level == "child"]
        sections = {c.section for c in children}
        missing = set(SECTION_TYPES) - sections
        if missing:
            problems.append(f"{p.policy_id}: missing sections {sorted(missing)}")
        clause_ids = [c.clause_id for c in children if c.clause_id and c.part == 1]
        if len(clause_ids) != len(set(clause_ids)):
            problems.append(f"{p.policy_id}: a clause number is used twice: {clause_ids}")
        for needed in EVAL_CITATIONS.get(p.policy_id, []):
            if needed not in clause_ids:
                problems.append(f"{p.policy_id}: eval citation Clause {needed} not found")
        for c in p.chunks:
            leak = LEAK_CHECK.search(c.text) or (c.clause_title and LEAK_CHECK.search(c.clause_title))
            if leak:
                problems.append(f"{p.policy_id} {c.section} {c.clause_id}: left in after cleaning: '{leak.group(0)}'")
        amounts, excess_clause = excess_from_header(p)
        excess_chunks = [c for c in children if c.clause_id == excess_clause]
        if not amounts or not excess_chunks:
            problems.append(f"{p.policy_id}: could not read the standard excess or its clause")
        else:
            for value in amounts.values():
                if f"${value:,}" not in excess_chunks[0].text and f"${value}" not in excess_chunks[0].text:
                    problems.append(f"{p.policy_id}: header excess ${value} is not in Clause {excess_clause}")
    return problems


def catalog_entry(p):
    amounts, excess_clause = excess_from_header(p)
    children = [c for c in p.chunks if c.level == "child" and c.part == 1]
    return {
        "policy_id": p.policy_id,
        "policy_name": p.policy_name,
        "type": p.type,
        "standard_excess": p.standard_excess.split(" — ")[0],
        "excess_aud": amounts,
        "excess_clause": excess_clause,
        "cover_summary": [c.clause_title for c in children if c.type == "cover" and c.clause_title
                          and "summary" not in c.clause_title.lower()],
        "clauses": [{"clause_id": c.clause_id, "title": c.clause_title, "section": c.section, "type": c.type,
                     "flag": c.flag} for c in children if c.clause_id],
        "source_file": p.source_file,
    }


# ======================================== 4. INDEXING

def load_policies(folder=None):
    folder = Path(folder or config.POLICIES_DIR)
    files = sorted(folder.glob("P[0-9]-*.md"))
    return [parse_policy(f) for f in files]


def build_index(policies, client):
    """Drops and rebuilds the collection, so a changed policy never leaves old chunks behind."""
    from qdrant_client import models
    from api.rag import by_meaning, by_words

    if client.collection_exists(config.COLLECTION):
        client.delete_collection(config.COLLECTION)
    client.create_collection(
        config.COLLECTION,
        vectors_config={"meaning": models.VectorParams(size=config.DENSE_SIZE, distance=models.Distance.COSINE)},
        sparse_vectors_config={"words": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    points = []
    for p in policies:
        for c in p.chunks:
            text = c.embed_text()
            points.append(models.PointStruct(
                id=c.chunk_id,
                vector={"meaning": by_meaning(text), "words": by_words(text)},
                payload=asdict(c),
            ))
    client.upsert(config.COLLECTION, points)
    return len(points)


def main():
    dry_run = "--dry-run" in sys.argv
    policies = load_policies()
    for p in policies:
        children = [c for c in p.chunks if c.level == "child"]
        parents = [c for c in p.chunks if c.level == "parent"]
        print(f"\n{p.policy_id} {p.policy_name}: {len(children)} child chunks, {len(parents)} parent sections")
        for rule, text in p.dropped:
            print(f"   removed [{rule}]: {text[:110]}")
        if dry_run:
            for c in children:
                print(f"   - {c.section} | Clause {c.clause_id} {c.clause_title or ''} | {c.type} | {c.text[:90]}")

    problems = validate(policies)
    if problems:
        print("\nINGEST STOPPED. Fix these first:")
        for problem in problems:
            print("  -", problem)
        sys.exit(1)
    print("\nChecks passed: P1-P5 found, all 5 sections in each, every eval citation exists, "
          "no eval text or team notes left, header excess matches the excess clause.")
    if dry_run:
        return

    from api.rag import get_client
    count = build_index(policies, get_client())
    config.CATALOG_PATH.write_text(json.dumps([catalog_entry(p) for p in policies], indent=2), encoding="utf-8")
    children = sum(1 for p in policies for c in p.chunks if c.level == "child")
    print(f"Indexed {count} points ({children} child chunks + {count - children} parent sections) "
          f"in collection '{config.COLLECTION}'. Catalog written to {config.CATALOG_PATH.name}.")


if __name__ == "__main__":
    main()
