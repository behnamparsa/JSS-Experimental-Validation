"""Require exact JUnit method sets for every selected module and variant."""
from collections import Counter
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from verify import PLAN, read_report


def verify_groups(key, style, workspace=Path(".")):
    cfg = PLAN[key]
    source = Path(__file__).parent / "provenance" / (key + ".json")
    ref = json.loads(source.read_text())
    assignments = cfg["test_groups"]
    expected = ref.get("case_ids_by_module", {"app": ref["cases"]})
    want = {}
    for module, variants in assignments.items():
        for variant in variants:
            want[(module, variant)] = Counter(expected[module])
    if (set(assignments) != set(expected) or not want or
            sum(map(len, want.values())) != cfg["execution_count"] or
            Counter(a for ids in expected.values() for a in ids) != Counter(ref["cases"])):
        raise ValueError("Invalid module reference")
    rows, issues = [], []
    actual = {group: Counter() for group in want}
    for module, variants in assignments.items():
        root = workspace / module / "build/outputs/androidTest-results"
        for path in sorted(root.rglob("*.xml")):
            relative = path.relative_to(root)
            directories = [p.lower() for p in relative.parts[:-1]]
            # AGP versions use either <flavor>Debug or debug/flavors/<flavor>.
            matches = [v for v in variants if v.lower() in directories or
                       (v.endswith("Debug") and v[:-5].lower() in directories and "debug" in directories)]
            family = "manageddevice" if style == "GMD" else "connected"
            if (not directories or directories[0] != family or len(matches) != 1 or
                    not path.resolve().is_relative_to(workspace.resolve())):
                issues.append(f"Unexpected report location in {module}.")
                continue
            variant = matches[0]
            try:
                report = read_report(path, issues)
            except (ValueError, ET.ParseError, OSError, LookupError):
                issues.append(f"Invalid XML in {module} {variant}.")
                continue
            for row in report:
                rows.append(dict(row, module=module, variant=variant))
                actual[module, variant][row["id"]] += 1
    counts = Counter(row["status"] for row in rows)
    groups = {}
    for group, ids in want.items():
        got = actual[group]
        groups[":".join(group)] = dict(expected=len(ids), listed=sum(got.values()),
                                    missing=sorted((ids-got).elements()),
                                    extra_or_repeated=sorted((got-ids).elements()))
    if counts["unknown"] or counts["skipped"]:
        issues.append("Unexpected skips or unknown case status.")
    match = not issues and actual == want
    verdict = "failed" if counts["failed"] or counts["error"] else "passed" if match else "unverified"
    return dict(project=key, workload_match=match, verdict=verdict, counts=dict(counts),
                skipped=[r["id"] for r in rows if r["status"] == "skipped"],
                groups=groups, cases=rows, issues=issues)


if __name__ == "__main__":
    result = verify_groups(os.environ["PROJECT_KEY"], os.environ["STYLE"])
    target = Path("evidence/cases.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(result["project"], result["verdict"], result["counts"], result["groups"])
    sys.exit(2 if not result["workload_match"] else int(result["verdict"] != "passed"))
