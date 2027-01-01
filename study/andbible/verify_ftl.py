#!/usr/bin/env python3
"""Verify one AndBible JUnit report against the three Android pilot suites.

Usage: python3 verify_ftl.py REPORT_XML_OR_DIRECTORY OUTPUT_JSON
Exit 0 for matched and passed, 1 for matched with failures, 2 for review.
Use a directory containing only JUnit XML from one execution.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

# AndBible f2d85453c5801d9464fcd9bad959bd3b418a1fe0, standardGoogleplayDebug.
EXPECTED = Counter("net.bible.android.DatabasePatchingTests#" + name for name in """
testBasicDeletion
testBasicUpdate
testBookmarkToLabelIsAddedAgain
testBookmarkToLabelIsAddedAgain1
testBookmarkToLabelUpdates
testClearedNoteStaysClearedWhenBookmarkComesBack
testEveryCascadeIsDeclaredAsParent
testMergingChanges
testParentDeleteConflictsBibleBookmark
testParentDeleteConflictsGenericBookmark
testParentDeleteConflictsLabel
testParentDeleteConflictsLlmProvider
testParentDeleteConflictsMyDocument
testParentDeleteConflictsWindow
testParentDeleteConflictsWorkspace
testSimplePatchFileWritingAndReading
testSimultaneousUpdate
testThreeDevices
testThreeDevices1
testWindowMoveDoesNotOverwriteUnsyncedVerseChange
""".split())
SKIP = "net.bible.android.MainBibleActivityTests#null"


def status(case):
    # Standard JUnit success is an unmarked testcase. Preserve unknown labels.
    aliases = {"pass": "passed", "passed": "passed", "success": "passed",
               "failure": "failed", "failed": "failed", "error": "error",
               "skipped": "skipped", "ignored": "skipped", "notrun": "skipped"}
    labels = [c.tag for c in case if c.tag not in ("system-out", "system-err", "properties")]
    labels += [case.get(k).lower() for k in ("status", "result")
               if k in case.attrib and case.get(k).lower() not in ("run", "completed")]
    states = {aliases.get(label, "unknown") for label in labels}
    return "passed" if not states else states.pop() if len(states) == 1 else "unknown"


def read_report(path, issues):
    if path.stat().st_size > 10_000_000:
        raise ValueError("Report exceeds 10 MB.")
    raw = path.read_bytes()
    if b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError("Expected XML without DTD or NUL bytes.")
    root = ET.fromstring(raw)
    for el in root.iter():
        el.tag = el.tag.rsplit("}", 1)[-1]
    if root.tag not in ("testsuites", "testsuite"):
        raise ValueError("Expected JUnit XML.")
    rows = []
    for case in root.iter("testcase"):
        rows.append({"id": case.get("classname", "") + "#" + case.get("name", ""),
                     "status": status(case)})
    if not rows:
        raise ValueError("No test cases found in report.")
    for suite in root.iter():
        if suite.tag not in ("testsuites", "testsuite"):
            continue
        counts = Counter(status(c) for c in suite.iter("testcase"))
        totals = {"tests": sum(counts.values()), "failures": counts["failed"],
                  "errors": counts["error"], "skipped": counts["skipped"]}
        for key, n in totals.items():
            if key in suite.attrib and suite.get(key) != str(n):
                issues.append(f"JUnit {key} count disagrees with the case list.")
    return rows


def verify(path):
    rows, issues = [], []
    files = sorted(path.rglob("*.xml")) if path.is_dir() else [path]
    complete = False
    try:
        if not files:
            raise ValueError("No XML reports found.")
        for f in files:
            rows.extend(read_report(f, issues))
        complete = True
    except (OSError, ValueError, ET.ParseError, LookupError) as exc:
        issues.append(str(exc))
    counts = Counter(r["status"] for r in rows)
    actual = Counter(r["id"] for r in rows if r["status"] != "skipped")
    skipped = sorted(r["id"] for r in rows if r["status"] == "skipped")
    match = complete and actual == EXPECTED and skipped == [SKIP]
    if counts["unknown"]:
        issues.append("Unrecognized or conflicting case status.")
    verdict = "unverified"
    if complete and not issues:
        verdict = "failed" if counts["failed"] or counts["error"] else "passed"
    return dict(workload_match=match, verdict=verdict, counts=dict(counts),
                missing=sorted((EXPECTED - actual).elements()),
                extra_or_repeated=sorted((actual - EXPECTED).elements()),
                skipped=skipped, expected_skipped=[SKIP], cases=rows, issues=issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    result = verify(args.report)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("AndBible workload match:", result["workload_match"],
          "| JUnit verdict:", result["verdict"], "| Counts:", result["counts"])
    if not result["workload_match"] or result["verdict"] == "unverified":
        return 2
    return 1 if result["verdict"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
