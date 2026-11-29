"""Synthetic demo data: a fictional developer, a fictional org and invented repositories.

Nothing here is derived from any real account. Seeded, so output is identical on every run.
Used by `git-rewind demo`, the tests and examples/.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import random
import zlib

from . import safeio
from .util import RAW_SCHEMA_VERSION, ensure_private_dir, is_bot_pr, write_json, write_jsonl, safe_name

LOGIN = "demo-user"
ORG = "example-org"
SINCE, UNTIL = "2022-01-01", "2026-11-30"

# name, owner, private, language, first month, last month, commits/month, prs/month, description, readme, nouns
SPEC = [
    ("storefront-web", ORG, True, "TypeScript", "2022-03", "2026-11", (14, 70), 5.0, "Customer-facing web storefront.",
     "Storefront web app: product catalog, cart and checkout flows.",
     ["cart drawer", "checkout form", "search filters", "product page", "order history", "i18n strings", "analytics events"]),
    ("storefront-api", ORG, True, "Go", "2022-06", "2025-09", (10, 38), 3.0, "", "REST API behind the storefront: orders, inventory and pricing.",
     ["orders endpoint", "pagination", "inventory sync", "rate limiter", "pricing rules", "webhook retries", "request logging"]),
    ("payments-service", ORG, True, "Go", "2023-02", "2026-06", (4, 22), 2.0, "Payment provider integration.", "",
     ["refund flow", "idempotency keys", "provider timeouts", "settlement report", "retry policy"]),
    ("mobile-app", ORG, True, "Dart", "2022-01", "2024-06", (20, 80), 4.0, "", "Cross-platform mobile client for the storefront, built with Flutter.",
     ["onboarding screens", "push notifications", "offline cache", "deep links", "profile page", "theme tokens"]),
    ("infra-config", ORG, True, "HCL", "2023-04", "2026-11", (2, 9), 1.0, "Infrastructure as code.", "Terraform modules and environment configs.",
     ["staging environment", "queue autoscaling", "alert thresholds", "dns records", "secrets rotation"]),
    ("design-system", ORG, False, "TypeScript", "2024-03", "2026-11", (6, 30), 2.5, "Shared UI components.", "Accessible, themeable UI component library.",
     ["button variants", "modal focus trap", "date picker", "tokens", "storybook docs", "dark theme"]),
    ("data-pipeline", ORG, True, "Python", "2025-01", "2026-11", (6, 24), 2.0, "Nightly analytics jobs.", "Scheduled jobs that build the reporting tables.",
     ["daily rollup", "backfill script", "schema checks", "failure alerts", "partition pruning"]),
    ("dotfiles", LOGIN, False, "Shell", "2022-01", "2026-11", (1, 6), 0.2, "Personal dev environment setup.", "My shell, editor and terminal configuration.",
     ["zsh aliases", "editor keymap", "terminal theme", "git config", "install script"]),
    ("learn-rust", LOGIN, False, "Rust", "2022-09", "2023-03", (3, 14), 0.0, "Rust exercises.", "Exercises while learning Rust.",
     ["ownership examples", "iterators", "error handling", "lifetimes", "traits"]),
    ("budget-tracker", LOGIN, False, "Svelte", "2024-06", "2025-02", (4, 26), 0.6, "Small budgeting web app.", "Local-first budgeting app built with Svelte.",
     ["monthly view", "csv import", "category chart", "export", "settings page"]),
    ("advent-of-code", LOGIN, False, "Python", "2022-12", "2022-12", (10, 12), 0.0, "Puzzle solutions.", "Daily puzzle solutions.",
     ["day solver", "parser helper", "grid utils"]),
    ("cli-toolbox", LOGIN, False, "Go", "2025-03", "2026-10", (2, 14), 0.5, "Small command-line utilities.", "A few handy CLI tools.",
     ["file renamer", "json formatter", "port checker", "flag parsing"]),
    ("old-prototype", LOGIN, False, "JavaScript", "2022-02", "2022-04", (2, 6), 0.0, "Abandoned prototype.", "", ["landing page", "form validation"]),
    ("placeholder", ORG, True, "", "2022-01", "2022-01", (0, 0), 0.0, "", "", []),
]
VERBS = ["Add", "Fix", "Refactor", "Update", "Improve", "Remove", "Speed up", "Document"]
PR_ARCH = ["Add {n}", "Fix {n} regression", "Refactor {n}", "Improve {n} performance", "{n}: handle edge cases", "Support {n} on mobile"]
TEAM = ["teammate-a", "teammate-b", "teammate-c"]
# Routine PR topics: an adjective x noun grid (600 combinations) picked deterministically, without the RNG so existing
# data does not shift. Two routine PRs rarely share both words, like real day-to-day work.
ADJ = ["pending", "saved", "scheduled", "shared", "bulk", "recurring", "draft", "archived", "featured", "guest", "regional",
       "custom", "priority", "trial", "partial", "manual", "hidden", "linked", "default", "expired"]
NOUN = ["returns", "invoices", "coupons", "reports", "alerts", "exports", "labels", "sessions", "reviews", "banners", "reminders",
        "tokens", "filters", "orders", "receipts", "addresses", "bundles", "quotas", "webhooks", "templates", "tags", "notes",
        "points", "rules", "limits", "channels", "digests", "uploads", "logs", "grids"]


def routine_topic(name, y, m, num):
    h = zlib.crc32(name.encode())
    return "%s %s" % (ADJ[(h + y * 7 + m * 3 + num * 11) % len(ADJ)], NOUN[(h // 7 + y * 13 + m * 5 + num * 17) % len(NOUN)])


def _months(a, b):
    y, m = map(int, a.split("-"))
    y2, m2 = map(int, b.split("-"))
    while (y, m) <= (y2, m2):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _oid(*parts):
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()


def _day(rng, y, m):
    while True:
        d = rng.randint(1, 28)
        wd = dt.date(y, m, d).weekday()
        if wd < 5 or rng.random() < 0.15:
            return d


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _review_events(seed, reviews):
    """Turn each reviewed PR into one or two dated review events (a separate RNG keeps the other sample data unchanged)."""
    rng = random.Random(seed + 1)
    end = dt.datetime.fromisoformat(UNTIL + "T23:00:00")
    out = []
    for r in reviews:
        r["author"], r["bot"] = rng.choice(TEAM), False
        t = dt.datetime.fromisoformat(r["created"][:-1]) + dt.timedelta(hours=rng.randint(2, 70))
        for k in range(2 if rng.random() < 0.3 else 1):
            out.append(dict(r, reviewed_at=_iso(min(t, end)), review_state="approved" if k else "commented"))
            t += dt.timedelta(hours=rng.randint(5, 48))
    return out


def _bot_rows(seed, prs):
    """Dependency-bump PRs: some opened by the user (added to `prs`), some by a bot that the user reviews (returned)."""
    rng = random.Random(seed + 2)
    reviewed, n = [], 0
    for name, owner, private, lang, first, last, (lo, hi), prm, *_ in SPEC:
        if name not in ("storefront-web", "storefront-api", "design-system", "data-pipeline"):
            continue
        for y, m in _months(first, last):
            if rng.random() < 0.3:
                n += 1
                d = _day(rng, y, m)
                a, b = rng.randint(1, 9), rng.randint(1, 9)
                title = f"Bump {rng.choice(['lodash', 'left-pad-lite', 'tiny-logger', 'sample-lib'])} from {a}.{b}.0 to {a}.{b + 1}.0"
                prs.append({"repo": f"{owner}/{name}", "private": private, "number": 5000 + n, "title": title, "state": "merged",
                            "created": f"{y}-{m:02d}-{d:02d}T08:00:00Z", "closed": f"{y}-{m:02d}-{d:02d}T09:30:00Z",
                            "url": f"https://example.com/{owner}/{name}/pull/{5000 + n}", "body": "", "merged": True,
                            "merged_at": f"{y}-{m:02d}-{d:02d}T09:30:00Z", "author": LOGIN, "bot": is_bot_pr(LOGIN, None, title),
                            "additions": 4, "deletions": 4, "changed_files": 2})
            if rng.random() < 0.12:
                n += 1
                d = _day(rng, y, m)
                title = f"Bump {rng.choice(['sample-lib', 'tiny-logger', 'left-pad-lite'])} from 2.{rng.randint(0, 9)}.0 to 3.0.0"
                reviewed.append({"repo": f"{owner}/{name}", "private": private, "number": 7000 + n, "title": title, "state": "merged",
                                 "created": f"{y}-{m:02d}-{d:02d}T06:00:00Z", "closed": None, "merged": True, "merged_at": None,
                                 "url": f"https://example.com/{owner}/{name}/pull/{7000 + n}", "body": "", "author": "dependabot",
                                 "bot": True, "additions": 0, "deletions": 0, "changed_files": 0,
                                 "reviewed_at": f"{y}-{m:02d}-{d:02d}T14:00:00Z", "review_state": "approved"})
    return [r for r in reviewed if r["reviewed_at"][:10] <= UNTIL]


def initiative_prs():
    """Known pieces of work for testing major-work detection (ground truth lives in tests/test_highlights.py).
    Titles are invented; numbers start at 9000 so they never clash with the random PRs."""
    priv = {f"{ORG if o == ORG else LOGIN}/{n}": p for n, o, p, *_ in SPEC}
    plan = [
        # (repo name, owner, title, date, lines, files)
        ("storefront-web", ORG, "Redesign checkout form", "2023-03-06", 900, 40),
        ("storefront-web", ORG, "Checkout address validation", "2023-03-15", 450, 18),
        ("storefront-api", ORG, "Checkout order endpoint changes", "2023-03-22", 380, 14),
        ("storefront-web", ORG, "Checkout payment step revamp", "2023-04-03", 700, 30),
        ("payments-service", ORG, "Refund request flow", "2024-05-06", 800, 22),
        ("storefront-api", ORG, "Refund request endpoints", "2024-05-13", 600, 16),
        ("mobile-app", ORG, "Refund status screen", "2024-05-27", 500, 20),
        ("payments-service", ORG, "Refund idempotency keys", "2024-06-03", 350, 9),
        ("storefront-web", ORG, "Migrate to framework v5", "2025-02-10", 6500, 140),
        ("storefront-web", ORG, "Update terms and conditions text", "2025-03-03", 4800, 2),
        ("advent-of-code", LOGIN, "Exercise solutions part 1", "2022-12-04", 420, 6),
        ("advent-of-code", LOGIN, "Exercise solutions part 2", "2022-12-11", 380, 5),
        ("advent-of-code", LOGIN, "Exercise solutions part 3", "2022-12-18", 410, 6),
        ("storefront-api", ORG, "Fix flaky order tests", "2024-09-02", 400, 8),
        ("storefront-api", ORG, "Fix flaky payment tests", "2024-09-09", 380, 7),
        ("storefront-api", ORG, "Fix flaky inventory tests", "2024-09-16", 420, 8),
        ("storefront-web", ORG, "Release v2.4 [PROD]", "2023-04-10", 2600, 70),
        ("storefront-web", ORG, "Release v2.4.1 [PROD] [Dev to Master]", "2023-04-24", 300, 12),
    ]
    rows = []
    for n, (name, owner, title, day, lines, files) in enumerate(plan):
        full = f"{owner}/{name}"
        created = day + "T10:00:00Z"
        rows.append({"repo": full, "private": priv.get(full, False), "number": 9000 + n, "title": title, "state": "merged",
                     "created": created, "closed": created, "url": f"https://example.com/{full}/pull/{9000 + n}", "body": "",
                     "merged": True, "merged_at": created, "author": LOGIN, "bot": False, "additions": int(lines * 0.85),
                     "deletions": lines - int(lines * 0.85), "changed_files": files, "branch": "", "commit_count": 3, "labels": []})
    return rows


def generate(data_dir, seed=7):
    rng = random.Random(seed)
    raw = os.path.join(data_dir, "raw")
    ensure_private_dir(data_dir)
    safeio.makedirs(os.path.join(raw, "commits"))
    metas, state, prs, reviews, issues = [], {}, [], [], []
    for name, owner, private, lang, first, last, (lo, hi), prm, desc, readme, nouns in SPEC:
        full = f"{owner}/{name}"
        months = list(_months(first, last))
        commits = []
        for i, (y, m) in enumerate(months):
            if hi == 0:
                break
            ramp = 0.35 + 0.65 * (i / max(1, len(months) - 1)) if name == "storefront-web" else 1.0
            n = int(rng.uniform(lo, hi) * ramp * (0.6 if m in (8, 12) else 1.0))
            for k in range(n):
                d = _day(rng, y, m)
                ts = f"{y}-{m:02d}-{d:02d}T{rng.randint(7, 19):02d}:{rng.randint(0, 59):02d}:00Z"
                merge = rng.random() < 0.10
                noun = rng.choice(nouns)
                head = (f"Merge pull request #{rng.randint(10, 900)} from {LOGIN}/{noun.replace(' ', '-')}" if merge
                        else f"{rng.choice(VERBS)} {noun}")
                add = int(rng.lognormvariate(3.6, 1.1))
                dele = int(add * rng.uniform(0.05, 0.8))
                commits.append({"oid": _oid(full, y, m, k), "date": ts, "headline": head, "additions": 0 if merge else add,
                                "deletions": 0 if merge else dele, "files": rng.randint(1, 9), "merge": merge})
        if name == "infra-config" and commits:  # one bulk-generated change so the "bulk" flag is demonstrated
            commits[len(commits) // 2].update(additions=41250, deletions=120, headline="Regenerate provider lockfile")
        commits.sort(key=lambda c: c["date"])
        if commits:
            write_jsonl(os.path.join(raw, "commits", safe_name(full) + ".jsonl"), commits)
        langs = [{"name": lang, "size": 90000}, {"name": "Shell", "size": 4000}] if lang else []
        pushed = (commits[-1]["date"] if commits else f"{first}-15T09:00:00Z")
        meta = {"full_name": full, "private": private, "fork": False, "archived": name == "old-prototype",
                "description": desc, "created_at": f"{first}-01T09:00:00Z", "pushed_at": pushed,
                "language": lang, "languages": langs, "readme": readme}
        if hi > 0:
            metas.append(meta)
        state[full] = {"done": True, "empty": hi == 0, "commits": len(commits), "pushed_at": pushed,
                       "sig": {"since": SINCE, "emails": []}}
        # pull requests authored by the user
        num = 1
        for (y, m) in months:
            for _ in range(int(prm) + (1 if rng.random() < prm % 1 else 0)):
                d = _day(rng, y, m)
                created = f"{y}-{m:02d}-{d:02d}T10:00:00Z"
                tpl, noun = rng.choice(PR_ARCH), rng.choice(nouns)
                title = tpl.format(n=routine_topic(name, y, m, num))
                r = rng.random()
                merged = r < 0.86
                closed_dt = (dt.date(y, m, d) + dt.timedelta(days=rng.randint(0, 6))).isoformat() + "T15:00:00Z"
                prs.append({"repo": full, "private": private, "number": num, "title": title,
                            "state": "merged" if merged else ("closed" if r < 0.95 else "open"), "created": created,
                            "closed": None if r >= 0.95 else closed_dt, "url": f"https://example.com/{full}/pull/{num}",
                            "body": f"Changes {title.lower()} so the flow is simpler and easier to test.", "merged": merged,
                            "merged_at": closed_dt if merged else None, "author": LOGIN, "bot": False, "additions": rng.randint(5, 600),
                            "deletions": rng.randint(0, 200), "changed_files": rng.randint(1, 14)})
                num += 1
        # reviews of teammates' PRs in shared repos, increasing over time
        if owner == ORG and hi > 0:
            for (y, m) in months:
                for _ in range(int(rng.uniform(0, 1.2) * (1 + (y - 2022) * 0.5))):
                    d = _day(rng, y, m)
                    reviews.append({"repo": full, "private": private, "number": 1000 + len(reviews), "title": f"{rng.choice(PR_ARCH).format(n=rng.choice(nouns))}",
                                    "state": "merged", "created": f"{y}-{m:02d}-{d:02d}T11:00:00Z", "closed": None,
                                    "url": f"https://example.com/{full}/pull/{1000 + len(reviews)}", "body": "", "merged": True,
                                    "merged_at": None, "additions": 0, "deletions": 0, "changed_files": 0})
    reviews = _review_events(seed, reviews) + _bot_rows(seed, prs)
    issues.append({"repo": f"{ORG}/storefront-web", "private": True, "number": 7, "title": "Checkout button misaligned on small screens",
                   "state": "closed", "created": "2022-05-04T09:00:00Z", "closed": "2022-05-05T09:00:00Z", "url": "https://example.com/issue/7", "body": ""})
    prs.extend(initiative_prs())
    key = lambda r: (r["created"], r["repo"], r["number"])
    write_json(os.path.join(raw, "repos.json"), sorted(metas, key=lambda m: m["full_name"]))
    write_jsonl(os.path.join(raw, "prs.jsonl"), sorted(prs, key=key))
    write_jsonl(os.path.join(raw, "reviews.jsonl"), sorted(reviews, key=lambda r: (r["reviewed_at"], r["repo"], r["number"])))
    write_jsonl(os.path.join(raw, "issues.jsonl"), sorted(issues, key=key))
    write_json(os.path.join(raw, "manifest.json"), {
        "schema_version": RAW_SCHEMA_VERSION, "tool_version": "sample", "login": LOGIN, "collected_at": "2026-11-30T12:00:00Z", "demo": True,
        "options": {"since": SINCE, "until": UNTIL, "orgs": [], "exclude": [], "public_only": False, "emails": []},
        "repos": state, "failures": [], "counts": {"repos": len(metas), "prs": len(prs), "reviews": len(reviews), "issues": len(issues)}})
    return data_dir


def sample_narrative():
    """A hand-written narrative matching the synthetic data (no numbers, so it never drifts from the stats)."""
    s = f"{ORG}/storefront-web"
    a = f"{ORG}/storefront-api"
    return {
        "version": 1,
        "summary": "A fictional five-year arc: from mobile app work to full-stack ownership of a storefront, then shared UI and data tooling.",
        "arc": ["Flutter mobile", "Go services", "TypeScript web", "Python data"],
        "years": {
            "2022": {"theme": "Mobile app and first services",
                     "highlights": [{"text": "Built most of the Flutter mobile client: onboarding, offline cache and push notifications.", "evidence": [f"{ORG}/mobile-app"]},
                                    {"text": "Started the storefront web app and the Go API behind it.", "evidence": [s, a]},
                                    {"text": "Worked through Advent of Code and early Rust exercises on the side.", "evidence": [f"{LOGIN}/advent-of-code", f"{LOGIN}/learn-rust"]}],
                     "narrative": "The year centred on the mobile client while the storefront web app and its Go API got off the ground."},
            "2023": {"theme": "Payments and infrastructure",
                     "highlights": [{"text": "Launched the payments service with refunds and idempotency keys.", "evidence": [f"{ORG}/payments-service"]},
                                    {"text": "Introduced infrastructure as code for staging and alerting.", "evidence": [f"{ORG}/infra-config"]}],
                     "narrative": "Work widened from features to the plumbing around them: payments, deployment and monitoring."},
            "2024": {"theme": "Shared design system",
                     "highlights": [{"text": "Created the shared design system with accessible components and tokens.", "evidence": [f"{ORG}/design-system"]},
                                    {"text": "Shipped a personal budgeting app in Svelte.", "evidence": [f"{LOGIN}/budget-tracker"]}],
                     "narrative": "A component library unified the web and mobile look; a side project explored local-first apps."},
            "2025": {"theme": "Data and tooling",
                     "highlights": [{"text": "Stood up nightly analytics jobs with schema checks and alerts.", "evidence": [f"{ORG}/data-pipeline"]},
                                    {"text": "Published small Go command-line utilities.", "evidence": [f"{LOGIN}/cli-toolbox"]}],
                     "narrative": "Attention moved toward data reliability and small developer tools."},
            "2026": {"theme": "Storefront polish",
                     "highlights": [{"text": "Kept investing in the storefront web app: filters, history and analytics events.", "evidence": [s]},
                                    {"text": "Maintained the shared design system as the main consumer.", "evidence": [f"{ORG}/design-system"]}],
                     "narrative": "The storefront became the main focus again, supported by the design system and data pipeline."}},
        "repos": {s: "Customer-facing web storefront: catalog, cart and checkout.", a: "Go REST API for orders, inventory and pricing.",
                  f"{ORG}/mobile-app": "Flutter mobile client for the storefront.", f"{ORG}/design-system": "Shared accessible UI component library."},
        "patterns": [{"text": "Review work grows steadily as the team and codebase expand.", "evidence": [s]}]}


_DESC = {
    "Redesign checkout form": ("Redesigned checkout", "Reworked the checkout flow across the web app and API: form, address validation, order endpoint and payment step."),
    "Refund request flow": ("Refund flow", "Added customer refunds end to end: request flow, API endpoints, a status screen and idempotent payment calls."),
    "Migrate to framework": ("Framework migration", "Moved the web app to the next major version of its framework in one large change."),
    "Exercise solutions": ("Practice exercises", "A series of practice solutions kept as a small learning project."),
}


def sample_highlight_descriptions(items):
    """Plausible, fictional descriptions for confirmed work items (used by `demo`; real ones are written by the agent)."""
    out = {}
    for it in items:
        e = it["evidence"]
        name, summary = None, None
        for key, (n, sm) in _DESC.items():
            if any(key in t for t in e["titles"]):
                name, summary = n, sm
        if not name:
            first = e["titles"][0] if e["titles"] else e["repos"][0].split("/")[-1]
            name = first[:60]
            summary = "Changes to %s over %s." % (", ".join(r.split("/")[-1] for r in e["repos"][:2]), e["first"][:7])
        out[it["id"]] = {"name": name, "summary": summary, "your_role": "", "evidence": [e["repos"][0]]}
    return {"version": 1, "items": out}
