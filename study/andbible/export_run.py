#!/usr/bin/env python3
"""Archive AndBible first-attempt telemetry from the repository root.

python3 export_run.py RUN_ID [RUN_ID ...]
Existing snapshots are reused offline. The CSV is a generated index only.
Check each evidence artifact against its run before inclusion in analysis.
"""
import argparse
import base64
import csv
import http.client
import json
import os
from pathlib import Path
import re

REPO = "behnamparsa/JSS-Experimental-Validation"
SOURCE = "f2d85453c5801d9464fcd9bad959bd3b418a1fe0"
ROOT = Path("data/extension/andbible-v1")


def get(path):
    headers = {"User-Agent": "JSS-AndBible-export", "Accept": "application/vnd.github+json"}
    if os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    conn = http.client.HTTPSConnection("api.github.com", timeout=30)
    try:
        conn.request("GET", f"/repos/{REPO}/{path}", headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"GitHub HTTP {response.status} for {path}")
        return json.load(response)
    finally:
        conn.close()


def collect(rid):
    path = f"actions/runs/{rid}"
    run = get(path)
    match = re.fullmatch(r"AndBible / (Community|Custom|GMD|Firebase) / (R[123])", run["display_title"])
    if not (match and run["repository"]["full_name"] == REPO and not run["repository"]["private"]
            and str(run["id"]) == rid and run["event"] == "workflow_dispatch"
            and run["head_branch"] == "main" and run["run_attempt"] == 1
            and run["status"] == "completed" and re.fullmatch("[a-f0-9]{40}", run["head_sha"])):
        raise ValueError("Expected a completed AndBible study dispatch on main, attempt 1")
    label, rep = match.groups()
    key = label.lower()
    workflow = f".github/workflows/andbible-study-{key}.yml"
    if run["path"] != workflow:
        raise ValueError("Run title and study workflow path disagree")
    file = get(f"contents/{workflow}?ref={run['head_sha']}")
    yaml = base64.b64decode(file["content"]).decode("utf-8")
    if set(re.findall(r"(?m)^[ \t]*SOURCE_SHA:[ \t]*(\S+)", yaml)) != {SOURCE}:
        raise ValueError("Check the source pin in the workflow at this commit")

    # Study workflows have only a few jobs and artifacts. Reject truncated responses.
    jobs = get(path + "/attempts/1/jobs?per_page=100")
    artifacts = get(path + "/artifacts?per_page=100")
    if not (len(jobs["jobs"]) == jobs["total_count"] and
            len(artifacts["artifacts"]) == artifacts["total_count"]):
        raise ValueError("Incomplete jobs or artifact list")
    for job in jobs["jobs"]:
        if (job["run_id"], job["run_attempt"], job["head_sha"]) != (run["id"], 1, run["head_sha"]):
            raise ValueError("Job identity differs from its parent run")
    files = artifacts["artifacts"]
    evidence = [a["id"] for a in files if a["name"] == f"andbible-{key}-{rep}-{rid}"]
    run_fields = ("id workflow_id run_number run_attempt name display_title path head_sha head_branch "
                  "event status conclusion created_at run_started_at updated_at completed_at html_url")
    row = dict(source_repository="AndBible/and-bible", style="Third-Party" if key == "firebase" else label,
               phase="study", repetition=rep, include_in_measured_repetitions="false",
               run_id=rid, run_attempt=1, run_conclusion=run["conclusion"], run_started_at=run["run_started_at"],
               workflow_repository=REPO, workflow_id=run["workflow_id"], workflow_path=workflow,
               workflow_commit=run["head_sha"], source_commit=SOURCE, event=run["event"],
               job_id="|".join(str(j["id"]) for j in jobs["jobs"]),
               artifact_id=evidence[0] if len(evidence) == 1 else "", run_url=run["html_url"],
               telemetry_path=(ROOT / "telemetry" / f"{rid}.json").as_posix())
    return {"registry": row, "workflow_blob_sha": file["sha"],
            "run": {k: run[k] for k in run_fields.split() if k in run},
            "jobs": jobs["jobs"], "artifacts": files}


def archive(ids):
    folder = ROOT / "telemetry"
    folder.mkdir(parents=True, exist_ok=True)
    for rid in ids:
        if not re.fullmatch(r"[1-9][0-9]*", rid):
            raise ValueError("Use numeric run IDs")
        dest = folder / f"{rid}.json"
        if not dest.exists():
            snapshot = collect(rid)
            with dest.open("x", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2)
                f.write("\n")
    rows = [json.loads(p.read_text(encoding="utf-8"))["registry"] for p in sorted(folder.glob("*.json"))]
    seen = set()
    for row in rows:
        slot = row["style"], row["repetition"]
        if slot in seen or not row["artifact_id"]:
            print("Review duplicate slot or missing evidence", row["run_id"], *slot)
        seen.add(slot)
    csv_path = ROOT / "run_registry.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Indexed {len(rows)} snapshots in {csv_path}. All await review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_ids", nargs="+")
    try:
        archive(parser.parse_args().run_ids)
    except (ValueError, KeyError, OSError, http.client.HTTPException) as exc:
        parser.exit(1, f"Export stopped. {exc}\n")
