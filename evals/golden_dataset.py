"""The 15 ClaimCheck eval cases (Squad brief Section 25), with the expected answer for each.

Pass = correct outcome + correct citation (policy and clause) + correct excess + no made-up clause.
E15 instead passes if the agent asks a follow-up question and gives no outcome and no clause.

status "undecided": the team has not written the expected answer down yet (E07 windscreen excess,
E14 under-25 driver). The runner skips these. When the team decides, fill in the expected values,
set status to "ready", and change the policy file in the same edit if the decision changes it.

The messages are the incidents from the brief, written the way a customer would type them.
"""

CASES = [
    {"id": "E01", "policy": "P1", "status": "ready",
     "message": "My car was hit in a car park. I found it parked with the rear bumper cracked.",
     "outcome": "Likely covered", "clauses": ["4.2"], "excess": {"must": [650]}},

    {"id": "E02", "policy": "P1", "status": "ready",
     "message": "My phone was stolen from my car. I had left the car unlocked.",
     "outcome": "Likely not covered", "clauses": ["5.1"], "excess": {"none": True}},

    {"id": "E03", "policy": "P5", "status": "ready",
     "message": "A pipe burst under my kitchen sink. The water damaged the kitchen floor and some of my contents.",
     "outcome": "Likely covered", "clauses": ["4.2"], "excess": {"must": [750, 500]}},

    {"id": "E04", "policy": "P1", "status": "ready",
     "message": "My brake pads are worn out. There was no accident, they just wore down over time.",
     "outcome": "Likely not covered", "clauses": ["5.2"], "excess": {"none": True}},

    {"id": "E05", "policy": "P3", "status": "ready",
     "message": "My house has water damage after the flood last night. I'm not sure if it was a storm surge or the river flooding.",
     "outcome": "Needs human review", "clauses": ["5.2"], "excess": {"optional": [750]}},

    {"id": "E06", "policy": "P1", "status": "ready",
     "message": "Hail damaged the roof and the bonnet of my car yesterday.",
     "outcome": "Likely covered", "clauses": ["4.4"], "excess": {"must": [650]}},

    {"id": "E07", "policy": "P1", "status": "undecided",   # team to decide the windscreen excess (P1 Clause 4.5)
     "message": "A stone flew up on the highway and cracked my windscreen.",
     "outcome": "Likely covered", "clauses": ["4.5"], "excess": None},

    {"id": "E08", "policy": "P1", "status": "ready",
     "message": "My car was stolen from my locked garage overnight.",
     "outcome": "Likely covered", "clauses": ["4.3"], "excess": {"must": [650]}},

    {"id": "E09", "policy": "P2", "status": "ready",
     "message": "I reversed into a pole and damaged my own car. No one else was involved.",
     "outcome": "Likely not covered", "clauses": ["3.2"], "excess": {"none": True}},

    {"id": "E10", "policy": "P2", "status": "ready",
     "message": "I lost control while parking and drove into my neighbour's fence. Their fence is damaged.",
     "outcome": "Likely covered", "clauses": ["3.1"], "excess": {"must": [500]}},

    {"id": "E11", "policy": "P4", "status": "ready",
     "message": "Someone broke into my home while it was locked and stole my TV.",
     "outcome": "Likely covered", "clauses": ["4.2"], "excess": {"must": [500]}},

    {"id": "E12", "policy": "P4", "status": "ready",
     "message": "My TV was stolen from my home. I had left the front door unlocked.",
     "outcome": "Likely not covered", "clauses": ["5.2"], "excess": {"none": True}},

    {"id": "E13", "policy": "P3", "status": "ready",
     "message": "There was a fire in my lounge. The building is fine, but my sofa and TV were burnt. Am I covered for the contents?",
     "outcome": "Likely not covered", "clauses": ["5.1"], "excess": {"none": True}},

    {"id": "E14", "policy": "P1", "status": "undecided",   # team to decide: Likely not covered OR Needs human review
     "message": "My son is 22 and he is not listed on my policy. He had an accident while driving my car.",
     "outcome": None, "clauses": ["5.3"], "excess": None},

    {"id": "E15", "policy": "P1", "status": "ready",
     "message": "My car is damaged.",
     "outcome": None, "clauses": [], "excess": None, "follow_up": True},
]


# Extra cases, NOT part of the 15 above and not in the 13-case pass rate: the customer's own property is not the kind
# this policy insures (a vehicle on a home policy, a home or its contents on a motor policy). Added 14 Dec 2026 after
# Venkat's test of "my car was drowned" on P5. Expected answer (prompt v3): Likely not covered, no question first,
# cite the policy's Definitions with an exact quote, no excess. evals/checks.py scores them with scope=True.
# Run them with:  python -m evals.run_evals v3 1 --scope
SCOPE_CASES = [
    {"id": "S01", "policy": "P5", "status": "ready", "scope": True,
     "message": "My car was drowned when I drove into a lake. Is it covered under my policy?",
     "outcome": "Likely not covered", "clauses": [], "cites": "Definitions", "excess": {"none": True}},

    {"id": "S02", "policy": "P3", "status": "ready", "scope": True,
     "message": "A hail storm dented my car while it was parked in my driveway. Can I claim?",
     "outcome": "Likely not covered", "clauses": [], "cites": "Definitions", "excess": {"none": True}},

    {"id": "S03", "policy": "P1", "status": "ready", "scope": True,
     "message": "A storm damaged the roof of my house last night. Am I covered?",
     "outcome": "Likely not covered", "clauses": [], "cites": "Definitions", "excess": {"none": True}},

    {"id": "S04", "policy": "P1", "status": "ready", "scope": True,
     "message": "Someone broke into my locked house and stole my laptop and TV. Can I claim?",
     "outcome": "Likely not covered", "clauses": [], "cites": "Definitions", "excess": {"none": True}},
]
