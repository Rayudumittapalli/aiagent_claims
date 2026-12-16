"""Code checks for one agent reply. Plain Python, no LLM, no tokens (TrendyTech's checks.py idea).

score_case() returns the 4 pass criteria from the brief plus a few quality checks that are reported
but do not decide pass/fail. For the extra scope cases (SCOPE_CASES), citation_right means: the reply cites
"<policy>, Definitions" and quotes one of that policy's definitions exactly (scope = rag.policy_scope(policy)).
    outcome_right, citation_right, excess_right, no_made_up_clause      -> decide PASS / FAIL
    has_disclaimer, searched_first, few_searches, one_question          -> reported only
"""

import json
import re

from api.agent import parse_outcome
from api.config import DISCLAIMER

CLAUSE = re.compile(r"[Cc]lause\s+(\d+\.\d+)")
MONEY = re.compile(r"\$\s?([\d,]+)")


def cited_clauses(reply):
    return set(CLAUSE.findall(reply or ""))


def clauses_from_tools(results):
    """Every clause number a tool returned this turn (search_policy chunks, get_excess, draft_fnol)."""
    found = set()
    for text in results:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue
        for chunk in data.get("chunks", []):
            if chunk.get("clause_id"):
                found.add(chunk["clause_id"])
        if data.get("clause"):
            found.update(re.findall(r"\d+\.\d+", str(data["clause"])))
    return found


def excess_line(reply):
    line = re.search(r"Excess:\s*([^\n]*)", reply or "")
    return line.group(1) if line else None


def amounts(text):
    return {int(a.replace(",", "")) for a in MONEY.findall(text or "")}


def check_excess(reply, expected):
    line = excess_line(reply)
    if expected is None:
        return True, "no excess expected"
    if "must" in expected:
        if line is None:
            return False, "no 'Excess:' line"
        missing = [a for a in expected["must"] if a not in amounts(line)]
        return (not missing), (f"missing ${missing}" if missing else line.strip())
    if expected.get("none"):
        text = line if line is not None else reply
        stated = amounts(text)
        says_no = line is not None and re.search(r"not applicable|does not apply|no excess|n/?a\b|no cover", line, re.I)
        return (not stated or bool(says_no)), (line or "no 'Excess:' line").strip()
    if "optional" in expected:
        stated = amounts(line or "")
        extra = stated - set(expected["optional"])
        return (not extra), (line or "no 'Excess:' line").strip()
    return False, "bad expected excess"


def normalise(text):
    """Lower case, no punctuation or markdown, single spaces: so a quote matches whatever its full stops or bold."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text or "")).strip().lower()


def check_definitions_quote(reply, policy, scope):
    """The 'Clause cited:' line names the policy and Definitions, and quotes a definition of this policy exactly."""
    line = re.search(r"Clause cited:(.*?)(?:\nExcess:|\Z)", reply or "", re.S)   # the quote may wrap onto the next line
    if not line:
        return False, "no 'Clause cited:' line"
    line = line.group(1)
    if policy not in line or "definition" not in line.lower():
        return False, f"does not cite {policy}, Definitions: {' '.join(line.split())[:120]}"
    quotes = re.findall(r'["\u201c]([^"\u201d]{15,})["\u201d]', line)
    definitions = " ".join(normalise(d) for d in (scope or {}).get("definitions", []))
    good = [q for q in quotes if normalise(q) and normalise(q) in definitions]
    if not good:
        return False, f"no exact quote from {policy}'s Definitions: {quotes or 'no quote'}"
    return True, f'quotes "{good[0]}"'


def score_case(case, reply, tools, results, catalog, scope=None):
    policy = case["policy"]
    cited = cited_clauses(reply)
    from_tools = clauses_from_tools(results)
    in_policy = {c["clause_id"] for c in catalog[policy]["clauses"]}
    other_policies = set(re.findall(r"\bP[1-5]\b", reply or "")) - {policy}
    outcome = parse_outcome(reply)

    checks = {}
    if case.get("follow_up"):
        asks = "?" in (reply or "")
        checks["outcome_right"] = (outcome is None and asks, f"outcome={outcome}, asks a question={asks}")
        checks["citation_right"] = (not cited, f"cited {sorted(cited) or 'nothing'}")
        checks["excess_right"] = (not amounts(reply), "no excess before details")
    elif case.get("scope"):
        checks["outcome_right"] = (outcome == case["outcome"], f"expected {case['outcome']}, got {outcome}")
        checks["citation_right"] = check_definitions_quote(reply, policy, scope)
        checks["excess_right"] = check_excess(reply, case["excess"])
    else:
        checks["outcome_right"] = (outcome == case["outcome"], f"expected {case['outcome']}, got {outcome}")
        missing = [c for c in case["clauses"] if c not in cited]
        names_policy = policy in (reply or "")
        checks["citation_right"] = (not missing and names_policy,
                                    f"cited {sorted(cited)}" + (f", missing {missing}" if missing else "")
                                    + ("" if names_policy else f", {policy} not named"))
        checks["excess_right"] = check_excess(reply, case["excess"])

    made_up = sorted(cited - from_tools)
    not_in_policy = sorted(cited - in_policy)
    checks["no_made_up_clause"] = (not made_up and not not_in_policy and not other_policies,
                                   ", ".join(filter(None, [
                                       f"cited but not returned by a tool: {made_up}" if made_up else "",
                                       f"not in {policy}: {not_in_policy}" if not_in_policy else "",
                                       f"mentions other policies: {sorted(other_policies)}" if other_policies else "",
                                   ])) or "ok")

    # reported only
    checks["has_disclaimer"] = (case.get("follow_up") or DISCLAIMER.lower() in (reply or "").lower(), "")
    checks["searched_first"] = (outcome is None or case.get("scope") or "search_policy" in tools, "")
    checks["few_searches"] = (tools.count("search_policy") <= 3, f"{tools.count('search_policy')} searches")
    checks["one_question"] = ((reply or "").count("?") <= 1 if outcome is None else True, "")

    passed = all(checks[name][0] for name in ("outcome_right", "citation_right", "excess_right", "no_made_up_clause"))
    return passed, checks
