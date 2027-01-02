"""Read-only pre-dispatch check. Exit 0 if the proposed round fits, 2 to pause."""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

REPO = "behnamparsa/JSS-Experimental-Validation"
MAX_RUNS, MAX_PROJECTS = 12, 3
SLOT = re.compile(r"Upstream / ([a-z0-9-]+) / (R[123]) / (Community|Custom|GMD|Firebase)")
PILOT = re.compile(r"(?:JSS|Compatibility) / ([a-z0-9-]+) / .+")
STYLES = {"Community", "Custom", "GMD", "Firebase"}


def fetch():
    result = subprocess.run(["gh", "api", "--paginate", "--slurp",
        f"repos/{REPO}/actions/runs?event=workflow_dispatch&per_page=100"],
        check=True, capture_output=True, text=True)
    pages = json.loads(result.stdout)
    counts = {page["total_count"] for page in pages}
    runs = [r for page in pages for r in page["workflow_runs"]]
    if counts != {len(runs)} or len(runs) != len({r["id"] for r in runs}):
        raise ValueError("Partial or changing run inventory. Refresh before dispatch.")
    return runs


def project_name(title):
    match = SLOT.fullmatch(title) or PILOT.fullmatch(title)
    if match:
        return match[1]
    if title.startswith("AndBible / "):
        return "andbible"
    return None


def check(runs, project=None, rep=None, reviewed=()):
    manual = [r for r in runs if r["event"] == "workflow_dispatch"]
    active = [r for r in manual if r["status"] != "completed"]
    projects = Counter(project_name(r["display_title"]) or "unclassified" for r in active)
    reasons = []
    if "unclassified" in projects:
        reasons.append("Resolve the unidentified dispatch before admitting more work.")
    if len(active) >= MAX_RUNS or len(projects) > MAX_PROJECTS:
        reasons.append("Drain existing work. No new dispatches.")
    if project is not None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", project) or rep not in ("R1", "R2", "R3"):
            raise ValueError("Expected a project key and a round.")
        if len(set(projects) | {project}) > MAX_PROJECTS:
            reasons.append("Three projects already have outstanding runs.")
        if project in projects:
            reasons.append("Finish the outstanding work in this project first.")
        if len(active) + len(STYLES) > MAX_RUNS:
            reasons.append("Fewer than four slots available for a complete round.")
        history = [(r, m[2], m[3]) for r in manual
                   if (m := SLOT.fullmatch(r["display_title"])) and m[1] == project]
        if any(prior >= rep for _, prior, _ in history):
            reasons.append("This or a later round was already submitted. Check existing run IDs.")
        for n in range(1, int(rep[1])):
            prev = f"R{n}"
            rows = [x for x in reviewed if x['project'] == project and x['repetition'] == prev]
            prior = [(r, style) for r, label, style in history if label == prev]
            actual = {(str(r["id"]), style) for r, style in prior}
            inspected = {(x["run_id"], x["style"]) for x in rows}
            accepted = [x for x in rows if x["excluded"] == "False" and x["all_verified"] == "True"]
            ids = {(x["run_id"], x["style"]) for x in accepted}
            successes = {(str(r["id"]), style) for r, style in prior
                         if r.get("conclusion") == "success" and r.get("run_attempt") == 1}
            if (not actual or inspected != actual or len(rows) != len(actual) or
                    len(accepted) != 4 or {x["style"] for x in accepted} != STYLES or
                    any(x['excluded'] != 'True' and x not in accepted for x in rows) or
                    not ids.issubset(successes)):
                reasons.append(f"{prev} lacks four verified, reviewed results. Inspect failures or missing reports.")
    return dict(outstanding=len(active), queued_or_waiting=sum(r["status"] != "in_progress" for r in active),
                running=sum(r["status"] == "in_progress" for r in active), by_project=dict(projects),
                remaining_capacity=max(MAX_RUNS-len(active), 0),
                decision="hold" if reasons else ("fits" if project else "inventory only"), reasons=reasons)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, help="Offline JSON array of all manual runs, for replay")
    parser.add_argument("--project")
    parser.add_argument("--round", choices=['R1','R2','R3'])
    parser.add_argument("--registry", type=Path, help="Reviewed run_registry.csv from the measurement branch")
    args = parser.parse_args()
    if bool(args.project) != bool(args.round):
        parser.error("Supply --project and --round together.")
    runs = json.loads(args.inventory.read_text()) if args.inventory else fetch()
    reviewed = []
    if args.registry:
        with args.registry.open(newline="") as f:
            reviewed = list(csv.DictReader(f))
    result = check(runs, args.project, args.round, reviewed)
    print(json.dumps(result, indent=2))
    return 0 if result["decision"] != "hold" else 2


if __name__ == "__main__":
    sys.exit(main())
