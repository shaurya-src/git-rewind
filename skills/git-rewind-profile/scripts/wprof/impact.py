"""Impact answers: what the user said, stored verbatim in profile/impact.json (`provided_by: user`)."""
from __future__ import annotations

from .questions import MAX_ANSWER, question_ids
from .util import ProfileError, dumps, read_profile_json, write_profile_file

FILE = "impact.json"


def load(data_dir):
    doc = read_profile_json(data_dir, FILE, {"version": 1, "items": {}})
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), dict):
        raise ProfileError("profile/impact.json is malformed; delete it and ask the questions again.")
    return doc


def _save(data_dir, doc):
    write_profile_file(data_dir, FILE, dumps(doc))


def set_answers(data_dir, item, answers):
    """Store the user's answers for one item. Keys must be question ids for the item's kind; text is kept as given."""
    valid = question_ids(item["kind"])
    if not isinstance(answers, dict) or not answers:
        raise ProfileError("The answers must be a JSON object such as {\"%s\": \"...\"}." % valid[0])
    unknown = [k for k in answers if k not in valid]
    if unknown:
        raise ProfileError("Unknown question id(s) %s for a %s item. Valid ids: %s." % (", ".join(unknown), item["kind"], ", ".join(valid)))
    kept = {}
    for k, v in answers.items():
        if not isinstance(v, str):
            raise ProfileError("Answer %r must be text, exactly as the user wrote it." % k)
        if len(v) > MAX_ANSWER:
            raise ProfileError("Answer %r has %d characters, limit %d. Ask the user for a shorter version; do not shorten it yourself." % (k, len(v), MAX_ANSWER))
        if v.strip():
            kept[k] = v
    if not kept:
        raise ProfileError("All answers are blank. Use `impact skip --item %s` if the user wants to skip." % item["id"])
    doc = load(data_dir)
    doc["items"][item["id"]] = {"provided_by": "user", "status": "answered", "answers": kept}
    _save(data_dir, doc)
    return kept


def skip(data_dir, item):
    doc = load(data_dir)
    doc["items"][item["id"]] = {"provided_by": "user", "status": "skipped", "answers": {}}
    _save(data_dir, doc)


def counts(doc):
    entries = doc.get("items", {}).values()
    return (sum(1 for e in entries if e.get("status") == "answered"), sum(1 for e in entries if e.get("status") == "skipped"))
