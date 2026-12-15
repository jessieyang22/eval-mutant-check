"""Fails if any headline number in README.md differs from results/ written by the code."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_readme_matches_results():
    summ = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    readme = open(os.path.join(ROOT, "README.md")).read()
    block = re.search(r"<!-- numbers:start -->(.*?)<!-- numbers:end -->", readme, re.S).group(1)
    found = dict(re.findall(r"`([a-z_]+)=([0-9.]+)`", block))
    assert found, "no tagged numbers in README"
    for k, v in found.items():
        assert k in summ, f"{k} not in summary.json"
        assert float(v) == float(summ[k]), f"{k}: README {v} vs results {summ[k]}"
    # every summary key must be shown in README
    assert set(summ) <= set(found), f"missing in README: {set(summ) - set(found)}"
