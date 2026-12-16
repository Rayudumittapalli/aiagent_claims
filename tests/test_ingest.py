"""Parsing, cleaning and checks on the real P1-P5 files."""

from api import ingest


def test_all_checks_pass(policies):
    assert ingest.validate(policies) == []


def test_eval_lines_and_team_notes_never_reach_a_chunk(policies):
    removed = [rule for p in policies for rule, _ in p.dropped]
    assert removed.count("eval answer line") == 13
    assert removed.count("open team decision") == 2
    for p in policies:
        for c in p.chunks:
            assert "Eval" not in c.text and "team" not in c.text.lower() and "design" not in c.text.lower()
            assert "[ADDED" not in (c.clause_title or "") and "RENUMBERED" not in (c.clause_title or "")


def test_policy_text_is_kept_word_for_word(policies):
    p1 = next(p for p in policies if p.policy_id == "P1")
    clause = next(c for c in p1.chunks if c.level == "child" and c.clause_id == "4.2")
    assert clause.text == "Accidental damage to your car is covered, subject to the $650 excess."
    assert clause.section == "Cover" and clause.type == "cover" and clause.clause_title == "Accidental Damage"


def test_each_file_keeps_its_own_clause_numbers(policies):
    by_id = {p.policy_id: p for p in policies}
    p5 = {c.clause_id: c.clause_title for c in by_id["P5"].chunks if c.level == "child" and c.clause_id}
    assert p5["4.5"] == "Contents: Water (Burst Pipe)"
    assert p5["5.4"] == "Exclusions: Wear and Tear"
    p2 = {c.clause_id: c.section for c in by_id["P2"].chunks if c.level == "child" and c.clause_id}
    assert p2 == {"3.1": "Cover", "3.2": "Exclusions", "6.1": "Excess"}


def test_flags_kept_as_metadata_only(policies):
    p5 = next(p for p in policies if p.policy_id == "P5")
    flags = {c.clause_id: c.flag for c in p5.chunks if c.level == "child" and c.clause_id}
    assert flags["4.3"] == "RENUMBERED" and flags["4.2"] is None


def test_parent_child(policies):
    for p in policies:
        parents = {c.chunk_id: c for c in p.chunks if c.level == "parent"}
        assert {c.section for c in parents.values()} == set(ingest.SECTION_TYPES)
        for child in (c for c in p.chunks if c.level == "child"):
            assert parents[child.parent_id].section == child.section


def test_catalog_excess_from_each_file(policies):
    catalog = {p.policy_id: ingest.catalog_entry(p) for p in policies}
    assert catalog["P1"]["excess_aud"] == {"standard": 650}
    assert catalog["P2"]["excess_aud"] == {"standard": 500}
    assert catalog["P3"]["excess_aud"] == {"standard": 750}
    assert catalog["P4"]["excess_aud"] == {"standard": 500}
    assert catalog["P5"]["excess_aud"] == {"building": 750, "contents": 500}
    assert all(entry["excess_clause"] == "6.1" for entry in catalog.values())


def test_long_clause_is_split_at_sentences_with_overlap():
    sentence = "The insurer pays for damage caused by a sudden and unexpected event at the insured address. "
    text = (sentence * 40).strip()            # about 600 words, more than 500 tokens
    parts = ingest.split_long(text)
    assert len(parts) >= 2
    for part in parts:
        assert len(part.split()) * ingest.APPROX_TOKENS_PER_WORD <= ingest.MAX_CHILD_TOKENS
        assert part.endswith(".")             # never cut mid-sentence
    assert parts[1].startswith(sentence.strip())   # overlap: the next part repeats the last sentence


def test_short_clause_is_not_split():
    assert ingest.split_long("One short clause.") == ["One short clause."]
