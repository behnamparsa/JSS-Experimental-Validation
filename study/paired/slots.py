"""Validate owner-dispatched slots before any source project or cloud access."""
import json
import os
from pathlib import Path
import urllib.request

REPO = 'behnamparsa/JSS-Experimental-Validation'
OWNER = 66279475
WORKFLOW = 'andbible-study-firebase.yml'
PROJECTS = json.loads(Path(__file__).with_name("plan.json").read_text())


def resolve(selection):
    project, slot, style = selection.split(" / ")
    spec = PROJECTS[project]
    if slot == "check":
        if style != "Firebase":
            raise ValueError("Unknown preflight")
    elif slot not in spec["rounds"] or style not in spec["rounds"][slot]:
        raise ValueError("Unplanned workload")
    return dict(project=project, slot=slot, style=style, source=spec["source"],
                revision=spec["revision"], root=spec["root"], api=spec["api"],
                jdk=spec["jdk"], distribution=spec["distribution"])


# Only the original pre-test failure may be followed by a corrected GMD R1.
# Existing checks and unchanged implementations retain their exact run IDs.
INITIAL = "cacec16a834794bfcf4d6750bbf8405cfa1e7c13"
CONFIG_FAILURE = 53227708101
REVIEWED = {
    ("aegis", "check", "Firebase"): 53227584914,
    ("aegis", "R1", "Community"): 53227797173,
    ("migration", "check", "Firebase"): 53227565902,
    ("migration", "R1", "Firebase"): 53227658119,
    ("migration", "R1", "GMD"): 53227780508,
}


def validate(config, runs, run_id, sha):
    project, slot, style = (config[k] for k in ("project", "slot", "style"))
    if slot == "check":
        return
    def earlier(label):
        return [r for r in runs if r['id'] < run_id and
                r['display_title'] == f"JSS / {project} / {label} / {style}" and
                r['actor']['id'] == OWNER and r["head_branch"] == "main" and
                r['event'] == 'workflow_dispatch']
    records = earlier(slot)
    config_error = ((project, slot, style) == ("aegis", "R1", "GMD") and
                    len(records) == 1 and records[0]["id"] == CONFIG_FAILURE and
                    records[0]["head_sha"] == INITIAL and records[0]["run_attempt"] == 1 and
                    records[0]["conclusion"] == "failure")
    if records and not config_error:
        raise ValueError("Earlier dispatch exists. Review it before changing the protocol.")
    predecessor = {"R2": "R1", "R3": "R2"}.get(slot, "check" if style == "Firebase" else None)
    if predecessor:
        prev = sorted(earlier(predecessor), key=lambda r: r["id"], reverse=True)
        reviewed = (prev and prev[0]["head_sha"] == INITIAL and
                    prev[0]["id"] == REVIEWED.get((project, predecessor, style)))
        if (not prev or (prev[0]["head_sha"] != sha and not reviewed)
                or prev[0]["conclusion"] != "success" or prev[0]["run_attempt"] != 1):
            raise ValueError("Missing successful first attempt at this revision for " + predecessor)


def main():
    env = os.environ
    cfg = resolve(env["SELECTION"])
    run_id, sha = int(env['GITHUB_RUN_ID']), env["GITHUB_SHA"]
    endpoint = (f"https://api.github.com/repos/{REPO}/actions/workflows/{WORKFLOW}/runs"
                "?event=workflow_dispatch&branch=main&per_page=100")
    req = urllib.request.Request(endpoint, headers={"Authorization": "Bearer " + env["GH_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = json.load(response)
    if len(data["workflow_runs"]) != data["total_count"]:
        raise ValueError("Review dispatch history before expanding the queue")
    validate(cfg, data['workflow_runs'], run_id, sha)
    print(json.dumps(cfg, indent=2))
    with open(env['GITHUB_OUTPUT'], 'a') as out:
        print("config=" + json.dumps(cfg), file=out)


if __name__ == "__main__":
    main()
