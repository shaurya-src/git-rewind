"""Command line interface: python3 rewind.py <command> [options]"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

from . import (aggregate, cli_highlights, collect as collect_mod, compare as compare_mod, consent as consent_mod, doctor, ghapi,
                harden as harden_mod, highlights as highlights_mod, narrative, safeio, sample, share)
from .render import html as html_mod, markdown as md_mod, pdf as pdf_mod
from .util import ensure_private_dir, log, parse_date, read_json, today, write_json, __version__

DEFAULT_DIR = "git-rewind-data"


def _csv(v):
    return [x.strip() for x in v.split(",") if x.strip()] if v else []


def _window(args):
    until = parse_date(args.until) if args.until else today()
    if args.since:
        since = parse_date(args.since)
    else:
        try:
            since = until.replace(year=until.year - args.years) + dt.timedelta(days=1)
        except ValueError:  # Feb 29
            since = until.replace(year=until.year - args.years, day=28) + dt.timedelta(days=1)
    if since > until:
        raise SystemExit("--since must be before --until")
    return since, until


def _opts(args):
    since, until = _window(args)
    return collect_mod.Options(since, until, _csv(args.orgs), _csv(args.exclude), args.public_only, args.email or [], args.workers)


def _status_writer(data_dir):
    path = os.path.join(data_dir, "status.json")

    def w(s):
        s["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        write_json(path, s)
    return w


def cmd_doctor(args):
    res = doctor.check()
    print(doctor.format_results(res))
    return 0 if all(r["ok"] or r["check"] == "pdf browser" for r in res) else 1


def cmd_collect(args):
    opts = _opts(args)
    if args.plan:
        print(json.dumps(collect_mod.plan(opts, show_owners=not args.no_owners), indent=1))
        return 0
    if args.background:
        ensure_private_dir(args.dir)
        argv = [sys.executable, os.path.abspath(sys.argv[0]), "collect"] + [a for a in sys.argv[2:] if a != "--background"]
        logf = safeio.open_write(os.path.join(args.dir, "collect.log"))
        subprocess.Popen(argv, stdout=logf, stderr=logf, start_new_session=True)
        _status_writer(args.dir)({"phase": "starting", "done": 0, "total": 0, "failed": 0})
        print(f"Collecting in the background. Check progress with: rewind.py status --dir {args.dir}")
        return 0
    res = collect_mod.collect(args.dir, opts, force=args.force, status=_status_writer(args.dir))
    print(json.dumps(res))
    return 0


def cmd_refresh(args):
    man = read_json(os.path.join(args.dir, "raw", "manifest.json"))
    if not man:
        raise SystemExit("Nothing to refresh: run `collect` first.")
    opts = collect_mod.Options.from_json(man["options"], until=today())
    res = collect_mod.collect(args.dir, opts, force=args.force, status=_status_writer(args.dir))
    print(json.dumps(res))
    return 0


def cmd_status(args):
    s = read_json(os.path.join(args.dir, "status.json"))
    print(json.dumps(s, indent=1) if s else "No collection has been started in this directory.")
    return 0


def cmd_aggregate(args):
    stats, privacy = aggregate.write_all(args.dir, redact=args.redact, level=args.level, public_only=args.public_only)
    t = stats["totals"]
    print(f"stats.json written: {t['commits']:,} commits, {t['prs_opened']:,} PRs, {t['reviews']:,} reviews, "
          f"{t['repos_committed']} repos, years {stats['year_list'][0]}-{stats['year_list'][-1]}")
    print(f"digest/ written (level {privacy['level']}, redacted={privacy['redacted']}, public_only={privacy['public_only']}). "
          "Run `privacy` before reading it with an agent.")
    notice = aggregate.schema_notice(stats["meta"]["raw_schema"])
    if notice:
        print(f"note: {notice}")
    return 0


def cmd_privacy(args):
    p = read_json(os.path.join(args.dir, "digest", "privacy.json"))
    if not p:
        raise SystemExit("No digest yet: run `aggregate` first.")
    print(json.dumps(p, indent=1) if args.json else consent_mod.card(p))
    return 0


def cmd_consent(args):
    if not args.accept:
        print(consent_mod.describe(args.dir))
        print("To record a choice: consent --accept --level N --choice continue|redact|public-only|stats-only")
        return 0 if consent_mod.problem(args.dir) is None else 1
    if args.level is None:
        raise SystemExit("error: --level is required with --accept (use the level `privacy` reports).")
    rec = consent_mod.accept(args.dir, args.level, args.choice)
    print(f"Consent recorded: level {rec['level']}, choice {rec['choice']}, digest {rec['digest_sha256'][:12]}.")
    return 0


def _load_stats(data_dir):
    stats = read_json(os.path.join(data_dir, "stats.json"))
    if not stats:
        raise SystemExit("No stats.json: run `aggregate` first.")
    return stats


def cmd_narrative_check(args):
    consent_mod.require(args.dir)
    stats = _load_stats(args.dir)
    try:
        narr = narrative.load(args.dir)
    except narrative.NarrativeFormatError as e:
        print(f"error: {e}")
        return 1
    if narr is None:
        print(f"No narrative.json found at {narrative.path(args.dir)}. Run `narrative-template` for a file to fill in.")
        return 1
    index = read_json(os.path.join(args.dir, "digest", "index.json"))
    errors, warnings = narrative.validate(narr, stats, index)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    print("narrative.json is valid." if not errors else f"{len(errors)} error(s): fix narrative.json as described above and run this check again.")
    return 1 if errors else 0


def cmd_narrative_template(args):
    consent_mod.require(args.dir)
    stats = _load_stats(args.dir)
    index = read_json(os.path.join(args.dir, "digest", "index.json"))
    if not index:
        raise SystemExit("No digest yet: run `aggregate` first.")
    ensure_private_dir(args.dir)
    # keep the intended key order (no sort_keys)
    safeio.write_text(narrative.template_path(args.dir), json.dumps(narrative.template(stats, index), indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {narrative.template_path(args.dir)}: fill in the blanks and save it as narrative.json, "
          "then run `narrative-check`.")
    return 0


def cmd_render(args):
    stats = _load_stats(args.dir)
    narr = None
    if not args.no_narrative:
        try:
            narr = narrative.load(args.dir)
        except narrative.NarrativeFormatError as e:
            raise SystemExit(f"error: {e} Or render with --no-narrative.")
        if narr is not None:
            consent_mod.require(args.dir)
            errors, _ = narrative.validate(narr, stats, read_json(os.path.join(args.dir, "digest", "index.json")))
            if errors:
                for e in errors[:15]:
                    print(f"error: {e}")
                raise SystemExit("narrative.json is invalid (see above). Fix it, or render with --no-narrative.")
    ensure_private_dir(args.dir)
    out = os.path.join(args.dir, "report")
    safeio.makedirs(out)
    formats = set(_csv(args.format))
    written = []
    hl, note = highlights_mod.usable_final(args.dir, stats)
    if note:
        log(note)
    if hl and not args.no_narrative and any(i.get("described_by_agent") for i in hl["items"]):
        consent_mod.require(args.dir)  # model-written descriptions are the same kind of text as the narrative
    hl = highlights_mod.git_only(hl) if args.no_narrative else hl
    html = html_mod.build(stats, narr, hl)
    html_path = os.path.join(out, "report.html")
    if formats & {"html", "pdf"}:
        safeio.write_text(html_path, html)
        if "html" in formats:
            written.append(html_path)
    if "md" in formats:
        p = os.path.join(out, "report.md")
        safeio.write_text(p, md_mod.build(stats, narr, hl))
        written.append(p)
    if "pdf" in formats:
        ok, msg = pdf_mod.to_pdf(html_path, os.path.join(out, "report.pdf"))
        (written.append(msg) if ok else log(f"PDF skipped: {msg}"))
        if "html" not in formats and not args.keep_html:
            safeio.remove(html_path)
    print("Wrote:\n" + "\n".join(f"  {w}" for w in written))
    print("narrative: " + ("included" if narr else "not included (statistics and charts only)"))
    return 0


def cmd_share_check(args):
    code, text = share.check(args.dir, strict=args.strict)
    print(text)
    return code


def cmd_harden(args):
    if not args.print:
        raise SystemExit("error: harden only prints settings for you to apply yourself. Run: harden --print [--phase collect|narrate]")
    print(harden_mod.render(args.phase, args.dir))
    return 0


def cmd_clean(args):
    ok, msg = safeio.clean(args.dir, args.yes)
    print(msg)
    return 0 if ok else 1


def cmd_compare(args):
    md, stem = compare_mod.build(_load_stats(args.dir), args.a, args.b)
    ensure_private_dir(args.dir)
    out = os.path.join(args.dir, "report")
    safeio.makedirs(out)
    path = os.path.join(out, stem + ".md")
    safeio.write_text(path, md)
    print(md)
    print(f"Wrote {path}")
    return 0


def cmd_all(args):
    ok = [r for r in doctor.check() if not r["ok"] and r["check"] in ("gh installed", "gh authenticated")]
    if ok:
        print(doctor.format_results(ok))
        return 1
    args.plan = args.background = False
    cmd_collect(args)
    args.redact, args.level = False, 2
    cmd_aggregate(args)
    args.no_narrative = True
    args.keep_html = False
    return cmd_render(args)


def cmd_demo(args):
    d = args.dir if args.dir != DEFAULT_DIR else "git-rewind-demo"
    sample.generate(d)
    aggregate.write_all(d)
    write_json(narrative.path(d), sample.sample_narrative())
    consent_mod.accept(d, 2, "continue", synthetic=True)
    highlights_mod.run_detect(d)
    confirmed = highlights_mod.confirm(d, accept_all=True, top=3)
    write_json(os.path.join(d, "highlights", "described.json"), sample.sample_highlight_descriptions(confirmed))
    highlights_mod.build(d)
    args.dir, args.no_narrative, args.keep_html = d, False, False
    print("Synthetic demo data (a fictional developer; nothing from any real account).")
    return cmd_render(args)


def build_parser():
    p = argparse.ArgumentParser(prog="git-rewind", description="Multi-year GitHub work report from your own gh login.")
    p.add_argument("--version", action="version", version=f"git-rewind {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--dir", default=DEFAULT_DIR, help=f"data directory (default ./{DEFAULT_DIR}; git-ignored automatically)")

    def window(sp):
        sp.add_argument("--years", type=int, default=5, help="how many years back (default 5)")
        sp.add_argument("--since", help="start date YYYY-MM-DD (overrides --years)")
        sp.add_argument("--until", help="end date YYYY-MM-DD (default today)")
        sp.add_argument("--orgs", help="comma-separated orgs to include besides your own repos (default: all)")
        sp.add_argument("--exclude", help="comma-separated owner/repo glob patterns to skip, e.g. 'acme/*-fork'")
        sp.add_argument("--public-only", action="store_true", help="exclude private repositories entirely")
        sp.add_argument("--email", action="append", help="extra commit email to match (repeatable)")
        sp.add_argument("--workers", type=int, default=6)

    sp = sub.add_parser("doctor", help="check gh, auth, scopes and PDF browser")
    sp.set_defaults(fn=cmd_doctor)
    sp = sub.add_parser("collect", help="fetch raw data (use --plan first to see what would be scanned)")
    common(sp); window(sp)
    sp.add_argument("--plan", action="store_true", help="print counts of what would be scanned and exit (no repo names)")
    sp.add_argument("--no-owners", action="store_true", help="with --plan: also hide organisation names (counts only)")
    sp.add_argument("--background", action="store_true", help="run detached; poll with `status`")
    sp.add_argument("--force", action="store_true", help="refetch every repo")
    sp.set_defaults(fn=cmd_collect)
    sp = sub.add_parser("refresh", help="re-fetch only what changed since the last collect")
    common(sp)
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(fn=cmd_refresh)
    sp = sub.add_parser("status", help="show background collection progress")
    common(sp)
    sp.set_defaults(fn=cmd_status)
    sp = sub.add_parser("aggregate", help="compute stats.json and the agent digest")
    common(sp)
    sp.add_argument("--redact", action="store_true", help="alias private repos and drop their free text")
    sp.add_argument("--public-only", action="store_true", help="leave private repositories out of stats and digest (no re-collect needed)")
    sp.add_argument("--level", type=int, default=2,
                    help="data level: 0 aggregates only, 1 adds repo names and dates, 2 adds scrubbed free text (default); 3 is reserved")
    sp.set_defaults(fn=cmd_aggregate)
    sp = sub.add_parser("privacy", help="show the Data Flow Card: what the digest exposes to an agent")
    common(sp)
    sp.add_argument("--json", action="store_true", help="print the raw summary instead of the card")
    sp.set_defaults(fn=cmd_privacy)
    sp = sub.add_parser("consent", help="record the user's privacy choice for the current digest (needed before any narrative step)")
    common(sp)
    sp.add_argument("--accept", action="store_true", help="record the choice (without it: show the current state)")
    sp.add_argument("--level", type=int, help="data level the digest was written at")
    sp.add_argument("--choice", choices=consent_mod.CHOICES, default="continue")
    sp.set_defaults(fn=cmd_consent)
    sp = sub.add_parser("narrative-check", help="validate narrative.json")
    common(sp)
    sp.set_defaults(fn=cmd_narrative_check)
    sp = sub.add_parser("narrative-template", help="write narrative.template.json: every year with blank fields and the allowed evidence")
    common(sp)
    sp.set_defaults(fn=cmd_narrative_template)
    for name, fn, hlp in (("render", cmd_render, "build report.html / report.md / report.pdf"),
                          ("demo", cmd_demo, "render a report from built-in synthetic data")):
        sp = sub.add_parser(name, help=hlp)
        common(sp)
        sp.add_argument("--format", default="html,md,pdf", help="comma list of html,md,pdf")
        sp.add_argument("--no-narrative", action="store_true", help="ignore narrative.json")
        sp.add_argument("--keep-html", action="store_true")
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("compare", help="compare two years (or ranges like 2022..2023) from stats.json")
    common(sp)
    sp.add_argument("--a", required=True, help="first period: YYYY or YYYY..YYYY")
    sp.add_argument("--b", required=True, help="second period: YYYY or YYYY..YYYY")
    sp.set_defaults(fn=cmd_compare)
    sp = sub.add_parser("share-check", help="scan report/ for private names, emails, local paths and secrets before sharing")
    common(sp)
    sp.add_argument("--strict", action="store_true", help="exit non-zero on any finding, even for a report not meant to be shared")
    sp.set_defaults(fn=cmd_share_check)
    sp = sub.add_parser("harden", help="EXPERIMENTAL: print optional settings that enforce privacy rules (writes nothing)")
    sp.add_argument("--print", action="store_true", help="print the settings and instructions (required; nothing is ever written)")
    sp.add_argument("--phase", choices=harden_mod.PHASES, help="print only this phase (default: both)")
    sp.add_argument("--dir", default=DEFAULT_DIR, help="data directory name used in the printed paths")
    sp.set_defaults(fn=cmd_harden)
    sp = sub.add_parser("clean", help="delete the data directory (only if git-rewind created it; needs --yes)")
    common(sp)
    sp.add_argument("--yes", action="store_true", help="really delete it")
    sp.set_defaults(fn=cmd_clean)
    sp = sub.add_parser("all", help="doctor, collect, aggregate, render (statistics only, no narrative)")
    common(sp); window(sp)
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--format", default="html,md,pdf")
    sp.set_defaults(fn=cmd_all)
    cli_highlights.register(sub)
    return p


def main(argv=None):
    os.umask(0o077)  # everything we create is private to this user, whatever the shell's umask says
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ghapi.GhError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # a traceback can contain repository names or text: say what failed, not with what
        if os.environ.get("GIT_REWIND_DEBUG"):
            raise
        print(f"error: unexpected {type(e).__name__}. Set GIT_REWIND_DEBUG=1 to see the traceback (it may contain names).", file=sys.stderr)
        return 1
