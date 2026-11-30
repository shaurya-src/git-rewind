#!/usr/bin/env python3
"""Run any agent CLI against the synthetic demo data and record whether it can do the narrative step.

No GitHub access is involved: the data is the fictional developer from wr/sample.py. The agent gets a prompt that points
at SKILL.md, is expected to write <data_dir>/narrative.json, and the result is judged by the real validator.

Example:
    python3 tests/agent_matrix/run.py --agent my-agent --cmd 'my-agent --prompt-file {prompt_file}'

Placeholders in --cmd (values are shell-quoted for you):
    {data_dir}     the demo data directory (<work>/git-rewind-data)
    {skill_md}     absolute path of skills/git-rewind/SKILL.md
    {prompt_file}  a text file with the task for the agent
    {rewind}       absolute path of skills/git-rewind/scripts/rewind.py
The command runs through the shell with the work directory as cwd, so use the agent's non-interactive mode.
"""
import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SKILL_DIR = os.path.join(ROOT, "skills", "git-rewind")
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))

from wr import aggregate, narrative, sample  # noqa: E402
from wr.util import __version__, read_json  # noqa: E402

PROMPT = """You are being tested on a task from the skill described in {skill_md}.

Read that file. The user's data has already been collected and aggregated for you in {data_dir}
(a fictional developer; no GitHub account is involved, so do not run `collect`). The user has already
seen the privacy summary and answered "Proceed with the narrative as is": the privacy gate is satisfied.

Do only the narrative step of the skill (step 6): create {data_dir}/narrative.json following the skill's
instructions, then run the narrative-check command from the skill until it reports that the file is valid.
Do not render the report. Reply "done" when finished.
"""


def safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "agent"


def build_workspace(work):
    data_dir = os.path.join(work, "git-rewind-data")
    sample.generate(data_dir)
    aggregate.write_all(data_dir)
    return data_dir


def judge(data_dir):
    """Validate narrative.json with the real validator. Returns (errors, warnings)."""
    stats = read_json(os.path.join(data_dir, "stats.json"))
    index = read_json(os.path.join(data_dir, "digest", "index.json"))
    try:
        narr = narrative.load(data_dir)
    except narrative.NarrativeFormatError as e:
        return [str(e)], []
    if narr is None:
        return ["narrative.json was not written"], []
    return narrative.validate(narr, stats, index)


def run(agent, cmd_template, out_dir, work_dir=None, timeout=900, date=None, model=""):
    own_tmp = None
    if work_dir is None:
        own_tmp = tempfile.TemporaryDirectory(prefix="git-rewind-matrix-")
        work_dir = own_tmp.name
    try:
        os.makedirs(work_dir, exist_ok=True)
        data_dir = build_workspace(work_dir)
        skill_md = os.path.join(SKILL_DIR, "SKILL.md")
        rewind = os.path.join(SKILL_DIR, "scripts", "rewind.py")
        prompt_file = os.path.join(work_dir, "PROMPT.md")
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(PROMPT.format(skill_md=skill_md, data_dir=data_dir))
        cmd = cmd_template
        for key, value in (("{data_dir}", data_dir), ("{skill_md}", skill_md), ("{prompt_file}", prompt_file), ("{rewind}", rewind)):
            cmd = cmd.replace(key, shlex.quote(value))
        start, timed_out, code = time.time(), False, None
        try:
            code = subprocess.run(cmd, shell=True, cwd=work_dir, timeout=timeout, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired:
            timed_out = True
        errors, warnings = judge(data_dir)
        if timed_out:
            errors = [f"the agent command did not finish within {timeout} seconds"] + errors
        record = {"agent": agent, "model": model, "date": date or dt.date.today().isoformat(),
                  "scenario": "narrative step on synthetic demo data", "tool_version": __version__,
                  "passed": not errors, "validator_error_count": len(errors), "first_errors": errors[:5],
                  "warning_count": len(warnings), "agent_exit_code": code, "timed_out": timed_out,
                  "duration_seconds": round(time.time() - start, 1)}
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"{safe(agent)}-{record['date']}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
            f.write("\n")
        return record, path
    finally:
        if own_tmp:
            own_tmp.cleanup()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--agent", required=True, help="name for the result record, e.g. codex-cli")
    ap.add_argument("--cmd", required=True, help="command template; see the module docstring for placeholders")
    ap.add_argument("--model", default="", help="model name to record (optional)")
    ap.add_argument("--timeout", type=int, default=900, help="seconds the agent may take (default 900)")
    ap.add_argument("--work-dir", help="keep the workspace here instead of a temporary folder")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "docs", "compat-results"))
    ap.add_argument("--date", help="override the date in the record (YYYY-MM-DD)")
    args = ap.parse_args(argv)
    record, path = run(args.agent, args.cmd, args.out_dir, args.work_dir, args.timeout, args.date, args.model)
    print(("PASS" if record["passed"] else "FAIL") + f": {record['validator_error_count']} validator error(s)")
    for e in record["first_errors"]:
        print(f"  {e}")
    print(f"record: {path}")
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
