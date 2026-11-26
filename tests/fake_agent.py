#!/usr/bin/env python3
"""A stand-in 'agent' for harness tests: writes a valid, invalid, broken or no narrative.json.

usage: fake_agent.py <data_dir> <valid|invalid|broken|none>
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "git-rewind", "scripts"))
from wr import sample  # noqa: E402

data_dir, mode = sys.argv[1], sys.argv[2]
target = os.path.join(data_dir, "narrative.json")
if mode == "valid":
    narr = sample.sample_narrative()
elif mode == "invalid":
    narr = sample.sample_narrative()
    narr["years"]["2022"]["highlights"][0]["evidence"] = ["example-org/invented-project"]
    narr["years"]["2023"]["theme"] = "x" * 90
elif mode == "broken":
    with open(target, "w") as f:
        f.write('{"version": 1,')
    sys.exit(0)
else:
    sys.exit(0)
with open(target, "w") as f:
    json.dump(narr, f)
