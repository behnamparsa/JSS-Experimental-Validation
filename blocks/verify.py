#!/usr/bin/env python3
"""Compare one Android JUnit output directory with its upstream method list.

Exit 0 on a complete pass, 1 on a matched test failure, 2 on drift or
unverifiable results. Keep the case-level observations in every report.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

PLAN=json.loads(Path(__file__).with_name("plan.json").read_text())
SIZES={k: v["case_count"] for k,v in PLAN.items()}

def expected(project):
    path=Path(__file__).parent / 'provenance' / (project+'.json')
    ids=json.loads(path.read_text())["cases"]
    if not ids or len(ids)!=SIZES[project] or not all(isinstance(x,str) and '#' in x for x in ids):
        raise ValueError('Incomplete test reference')
    return Counter(ids)


def status(case):
    # Standard JUnit represents a pass with an unmarked testcase.
    aliases = {"pass": "passed", "passed": "passed", "success": "passed",
               "failure": "failed", "failed": "failed", "error": "error",
               "skipped": "skipped", "ignored": "skipped", "notrun": "skipped"}
    labels = [c.tag for c in case if c.tag not in ("system-out", "system-err", "properties")]
    labels += [case.get(k).lower() for k in ("status", "result") if k in case.attrib
               and case.get(k).lower() not in ("run", "completed")]
    states = {aliases.get(label, "unknown") for label in labels}
    return "passed" if not states else states.pop() if len(states) == 1 else "unknown"


def read_report(path, issues):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000:
        raise ValueError("Expected a regular JUnit XML file of at most 10 MB.")
    raw = path.read_bytes()
    if b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError("Expected XML without DTD or NUL bytes.")
    root = ET.fromstring(raw)
    for el in root.iter():
        el.tag = el.tag.rsplit("}", 1)[-1]
    if root.tag not in ("testsuite", "testsuites"):
        raise ValueError("Expected JUnit XML.")
    rows = []
    for case in root.iter("testcase"):
        row = {"id": case.get("classname", "") + "#" + case.get("name", ""),
               "status": status(case)}
        elapsed = case.get("time", "")
        if re.fullmatch(r"\d{1,6}(?:\.\d{1,9})?", elapsed):
            row["reported_seconds"] = float(elapsed)
        rows.append(row)
    if not rows:
        raise ValueError("No test cases found in a report.")
    for suite in root.iter():
        if suite.tag not in ("testsuite", "testsuites"):
            continue
        counts = Counter(status(c) for c in suite.iter("testcase"))
        totals = {"tests": sum(counts.values()), "failures": counts["failed"],
                  "errors": counts["error"], "skipped": counts["skipped"]}
        for key, n in totals.items():
            if key in suite.attrib and suite.get(key) != str(n):
                issues.append(f"JUnit {key} count disagrees with the case list.")
        if any(child.tag in ("error", "failure", "skipped") for child in suite):
            issues.append("Unexpected suite-level failure or skip.")
    return rows


def verify(project, directory):
    reference = expected(project)
    rows, issues = [], []
    try:
        directory = Path(directory)
        files = sorted(directory.rglob("*.xml")) if directory.is_dir() else []
        if not files:
            issues.append("No XML reports found.")
        for path in files:
            try:
                rows.extend(read_report(path, issues))
            except (ValueError, ET.ParseError, OSError, LookupError):
                issues.append("Unreadable, empty or malformed JUnit report.")
    except OSError:
        issues.append("Cannot list the JUnit directory.")
    counts = Counter(row["status"] for row in rows)
    actual = Counter(row["id"] for row in rows if row["status"] != "skipped")
    skipped = sorted(row["id"] for row in rows if row["status"] == "skipped")
    if counts["unknown"]:
        issues.append("Unrecognized or conflicting case status.")
    match = not issues and Counter(skipped) == Counter(PLAN[project].get("skipped",[])) and actual == reference
    verdict = "unverified"
    if not issues:
        verdict = "failed" if counts["failed"] or counts["error"] else "passed"
    if not match and verdict == "passed":
        verdict = "unverified"
    return dict(project=project, workload_match=match, verdict=verdict, counts=dict(counts),
                missing=sorted((reference - actual).elements()),
                extra_or_repeated=sorted((actual - reference).elements()),
                skipped=skipped, expected_skipped=PLAN[project].get("skipped",[]), cases=rows, issues=issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=SIZES)
    parser.add_argument("xml_directory", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args(argv)
    result = verify(args.project, args.xml_directory)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.project, "workload match", result["workload_match"],
          "JUnit verdict", result["verdict"], "counts", result["counts"])
    if not result["workload_match"] or result["verdict"] == "unverified":
        return 2
    return 1 if result["verdict"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
