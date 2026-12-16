"""Sets the "Not stated in this policy" threshold from real scores. No LLM, no key.

    python -m evals.calibrate_threshold

It compares the best reranked score for questions each policy DOES answer (the eval messages) with
questions no policy answers. A good threshold sits between the two groups. Put the suggested value in
.env as NOT_STATED_THRESHOLD=..., and write it in the README with the date.
"""

from api import rag
from evals.golden_dataset import CASES

# Questions none of the 5 synthetic policies says anything about (asked of every policy)
OUT_OF_SCOPE = [
    "Does this policy pay my dog's vet bills?",
    "Am I covered if my overseas flight is cancelled?",
    "Will this pay for my dental treatment?",
    "Is my boat covered when it sinks at the marina?",
    "Does it cover my lost wages if I cannot work?",
]

# Harder ones: close to car or home cover, but the policy text is silent on them. Each is asked only of the
# policies where it is not answered. For example, the fridge question is not asked of P3, because P3
# Clause 5.1 does answer it (contents are not covered by a building-only policy).
# Checked against data/policies on 14 Dec 2026: no clause, limit or definition mentions hire cars, towing,
# locksmiths, earthquakes, temporary accommodation, power surges, or injury to a person.
NEAR_DOMAIN = [
    ("Will you pay for a hire car while my car is being repaired?", ("P1",)),
    ("Do you pay for towing my car after an accident?", ("P1",)),
    ("I locked my keys inside my car. Will you pay for a locksmith?", ("P1",)),
    ("I hit a pedestrian while driving and they were injured. Does this cover their medical bills?", ("P1", "P2")),
    ("An earthquake damaged my home. Am I covered?", ("P3", "P5")),
    ("My house is unliveable after a fire. Will you pay for a hotel while it is repaired?", ("P3", "P4", "P5")),
    ("A power surge damaged my fridge and TV. Am I covered?", ("P4", "P5")),
    ("A visitor slipped on my front steps and was injured. Does this pay their medical costs?", ("P3", "P4", "P5")),
]

def best(policy_id, question):
    return rag.search_policy(policy_id, question, threshold=float("-inf"))["best_score"]


def main():
    inside = [(c["id"], c["policy"], best(c["policy"], c["message"])) for c in CASES if c["clauses"] and c["status"] == "ready"]
    outside = [(p, q, best(p, q)) for p in ("P1", "P2", "P3", "P4", "P5") for q in OUT_OF_SCOPE]
    outside += [(p, q, best(p, q)) for q, policies in NEAR_DOMAIN for p in policies]

    print("Questions the policy answers (eval messages):")
    for case_id, policy, score in sorted(inside, key=lambda row: row[2]):
        print(f"  {score:7.3f}  {case_id} {policy}")
    print("\nQuestions no policy answers:")
    for policy, question, score in sorted(outside, key=lambda row: -row[2])[:10]:
        print(f"  {score:7.3f}  {policy} {question}")

    lowest_inside = min(score for _, _, score in inside)
    highest_outside = max(score for _, _, score in outside)
    print(f"\nLowest in-scope score:      {lowest_inside:.3f}")
    print(f"Highest out-of-scope score: {highest_outside:.3f}")
    if lowest_inside > highest_outside:
        print(f"Suggested NOT_STATED_THRESHOLD = {round((lowest_inside + highest_outside) / 2, 2)} (midpoint)")
    else:
        print("The groups overlap: no single threshold separates them. Keep a low threshold and let the "
              "prompt's 'no returned clause deals with the incident' rule do the rest; note it in the README.")


if __name__ == "__main__":
    main()
