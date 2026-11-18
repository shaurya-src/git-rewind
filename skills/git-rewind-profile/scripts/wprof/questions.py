"""Impact question bank, by item kind. Answers come only from the user and are stored verbatim."""
from __future__ import annotations

ROLE = ("role", "What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.")

BANK = {
    "feature": [
        ("who_used", "Who used it (for example customers, internal teams, partners)?"),
        ("how_many", "Roughly how many people or how much usage? Give a number only if you actually know it."),
        ("problem", "What problem did it solve for them?"),
        ROLE,
    ],
    "migration": [
        ("before_after", "What was the system before and after, in a sentence?"),
        ("improved", "What got faster, cheaper, safer or easier to maintain? Include a number only if you have one."),
        ("difficulty", "Anything that made it hard (no downtime allowed, lots of data, many teams)?"),
        ROLE,
    ],
    "infrastructure": [
        ("reliability", "What became more reliable or easier to operate, and how do you know?"),
        ("measures", "Any numbers you can stand behind: uptime, incidents, deploy time, cost?"),
        ("scale", "What did it run or serve (rough scale)?"),
        ROLE,
    ],
    "greenfield": [
        ("purpose", "What was it for, and for whom?"),
        ("outcomes", "What happened with it: launch, users, adoption, what it enabled?"),
        ("numbers", "Any numbers you can stand behind (users, usage, time saved)?"),
        ROLE,
    ],
    "tooling": [
        ("time_saved", "How much time or effort did it save, and for whom?"),
        ("who_used", "Who used it, and how often?"),
        ("before", "What was the manual process before it?"),
        ROLE,
    ],
    "learning": [
        ("learned", "What did you learn?"),
        ("applied", "Did you apply it afterwards? Where?"),
        ROLE,
    ],
    "maintenance": [
        ("what_improved", "What got better (stability, readability, speed, fewer incidents)?"),
        ("why_mattered", "Why did it matter to the team or product?"),
        ROLE,
    ],
}
FALLBACK_KIND = "feature"
MAX_ANSWER = 600


def questions_for(kind):
    rows = BANK.get(kind) or BANK[FALLBACK_KIND]
    return [{"id": qid, "prompt": prompt} for qid, prompt in rows]


def question_ids(kind):
    return [q["id"] for q in questions_for(kind)]
