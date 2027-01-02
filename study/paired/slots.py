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


def validate(config, runs, run_id, sha):
    project, slot, style = (config[k] for k in ("project", "slot", "style"))
    if slot == "check":
        return
    def earlier(label):
        return [r for r in runs if r['id'] < run_id and
                r['display_title'] == f"JSS / {project} / {label} / {style}" and
                r['actor']['id'] == OWNER and r["head_branch"] == "main" and
                r['event'] == 'workflow_dispatch']
    if earlier(slot):
        raise ValueError("Earlier dispatch exists. Review it before changing the protocol.")
    predecessor = {"R2": "R1", "R3": "R2"}.get(slot, "check" if style == "Firebase" else None)
    if predecessor:
        prev = earlier(predecessor)
        if not prev or prev[0]['head_sha'] != sha or prev[0]['conclusion'] != 'success' or prev[0]['run_attempt'] != 1:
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
