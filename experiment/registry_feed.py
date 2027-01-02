"""Append reviewed run metadata and its telemetry together, without dispatching any tests."""
import base64
import csv
import http.client
import io
import json
import os
from pathlib import Path
import re
import sys

# The recorder uses python -I and a checkout restricted to trusted files on main.
ROOT = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

REPO = "behnamparsa/JSS-Experimental-Validation"
REGISTRY = "data/run_registry.csv"
COLUMNS = ("source_repository style phase repetition include_in_measured_repetitions run_id "
           "run_attempt run_conclusion run_started_at workflow_repository workflow_id workflow_path "
           "workflow_commit source_commit event job_id artifact_id run_url telemetry_path").split()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def append_csv(original, row):
    """Keep existing rows byte-for-byte. Refuse a second primary result for any study slot."""
    records = csv.DictReader(io.StringIO(original, newline=""), strict=True)
    require(records.fieldnames == COLUMNS and original.endswith("\n"), "Unexpected registry format")
    require(set(row) == set(COLUMNS), "Invalid row schema")
    row = {key: str(row[key]) for key in COLUMNS}
    require(all(v and not v.startswith(("=", "+", "-", "@")) and not any(c in v for c in "\r\n\0")
                for v in row.values()), "Invalid field")
    rid = row["run_id"]
    require(re.fullmatch("[1-9][0-9]{0,19}", rid) and row['run_attempt'] == '1'
            and row["workflow_repository"] == REPO and row["event"] == "workflow_dispatch"
            and row["phase"] == "study" and row["include_in_measured_repetitions"] == "true"
            and row["repetition"] in ("R1", "R2", "R3") and row["run_conclusion"] == "success"
            and row["style"] in ("Custom", "Community", "GMD", "Third-Party")
            and row["telemetry_path"] == f"data/telemetry/{rid}/attempt-1.json", "Non-study row")
    keys, retained, exists = set(), set(), False
    slot = lambda r: (r["source_repository"], r["style"], r["repetition"])
    for old in records:
        require(None not in old and None not in old.values(), "Malformed existing row")
        key = old["run_id"], old["run_attempt"]
        require(key not in keys, "Duplicate existing run attempt")
        keys.add(key)
        if key == (rid, "1"):
            require(old == row, "Existing run has different metadata")
            exists = True
        if old["include_in_measured_repetitions"].lower() == "true":
            require(slot(old) not in retained, "Duplicate measured slot")
            retained.add(slot(old))
    if exists:
        return original
    require(slot(row) not in retained, "Study slot already occupied")
    out = io.StringIO(newline="")
    csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\r\n" if original.endswith("\r\n") else "\n").writerow(row)
    return original + out.getvalue()


def rest(method, path, body=None, expected=(200,)):
    """Fixed GitHub API origin. No redirects, force pushes or token output."""
    conn = http.client.HTTPSConnection("api.github.com", timeout=30)
    try:
        conn.request(method, f"/repos/{REPO}/{path}", json.dumps(body).encode() if body else None,
                     {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept":"application/vnd.github+json",
                      "User-Agent":"JSS-study-registry", "Content-Type":"application/json"})
        resp = conn.getresponse()
        require(resp.status in expected, f"GitHub returned HTTP {resp.status} during {method} {path.split('?')[0]}")
        return None if resp.status == 404 else json.load(resp)
    finally:
        conn.close()


def read_text(path, ref):
    obj = rest("GET", f"contents/{path}?ref={ref}", expected=(200,404))
    if obj is None:
        return None
    require(obj["type"] == "file" and obj["encoding"] == "base64", "Expected GitHub file")
    return base64.b64decode(obj["content"]).decode("utf-8")


def publish(row, telemetry):
    """Fast-forward only. Any unrelated concurrent change leaves a recoverable audit snapshot."""
    parent = rest("GET", "git/ref/heads/main")["object"]["sha"]
    require(re.fullmatch("[a-f0-9]{40}", parent), "Invalid branch head")
    old = read_text(REGISTRY, parent)
    require(old is not None, "Refuse to replace an unavailable registry")
    new = append_csv(old, row)
    path = row["telemetry_path"]
    previous = read_text(path, parent)
    if old == new:
        require(previous and json.loads(previous) == telemetry, "Existing telemetry mismatch")
        return
    require(previous is None, "Refuse to overwrite prior telemetry")
    base = rest("GET", "git/commits/" + parent)["tree"]["sha"]
    serialized = json.dumps(telemetry, indent=2, allow_nan=False) + "\n"
    items = [dict(path=k, mode="100644", type="blob", content=v) for k,v in
             ((path, serialized), (REGISTRY, new))]
    tree = rest("POST","git/trees", {"base_tree":base, "tree":items}, (201,))["sha"]
    message = "Retain verified study run " + str(row["run_id"])
    sha = rest("POST","git/commits",{"message":message,"tree":tree,"parents":[parent]},(201,))["sha"]
    require(read_text(REGISTRY, sha) == new and read_text(path, sha) == serialized, "Bad staged files")
    updated = rest("PATCH", "git/refs/heads/main", {"sha":sha,"force":False})
    require(updated["object"]["sha"] == sha, "Cannot confirm branch update")
    print(message)


def record():
    from archive import archive
    snapshot = archive(os.environ["MEASURED_RUN"])
    approved = json.loads((ROOT/"approved_runs.json").read_text())
    run = snapshot["run"]
    if run["conclusion"] != "success" or str(run["id"]) not in approved:
        print("Audit snapshot only. No main registry change.")
        return
    plan = json.loads((ROOT/"plan.json").read_text())
    publish(*prepare(snapshot, plan, approved))


def prepare(snapshot, plan, approved):
    from retention import make_entry
    row, telemetry = make_entry(snapshot, plan, approved)
    telemetry.update(registry=row, in_historical_dataset=False,
                     inclusion=dict(scope="within-project", technical_review="CI verification passed",
                                    in_historical_dataset=False, pooled_inference="pending study review"),
                     provenance=dict(series="upstream-v1", workflow_repository=REPO,
                                     source_job=plan[snapshot["project"]]["upstream_job"]))
    return row, telemetry


if __name__ == "__main__":
    record()
