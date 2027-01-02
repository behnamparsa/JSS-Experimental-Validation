"""Record GitHub metadata only. The recorder never downloads or executes study artifacts."""
import base64
from datetime import datetime
import http.client
import json
import os
import re

REPO = "behnamparsa/JSS-Experimental-Validation"
BRANCH = "study/upstream-measurements-v1"
FIREBASE = ".github/workflows/andbible-study-firebase.yml"
TITLE = re.compile(r"Upstream / (migration|aegis) / (R[123]) / (Firebase|Community|Custom|GMD)")


COMPAT = re.compile(r"Compatibility / (migration) / (R[123]) / (GMD) / API 26")


def api(path, body=None):
    """No redirects, write retries or user-selected hosts."""
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "User-Agent": "JSS-recorder", "Accept": "application/vnd.github+json",
               "Content-Type": "application/json"}
    conn = http.client.HTTPSConnection("api.github.com", timeout=30)
    try:
        conn.request("GET" if body is None else "PUT", f"/repos/{REPO}/{path}",
                     None if body is None else json.dumps(body).encode(), headers)
        response = conn.getresponse()
        if response.status != (200 if body is None else 201):
            raise RuntimeError(f"Archive HTTP {response.status}. Inspect existing snapshots before recovery.")
        return json.load(response)
    finally:
        conn.close()


def elapsed(start, end):
    if start and end:
        delta = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
        if delta >= 0:
            return delta
    return None


def select(obj, fields):
    return {key: obj.get(key) for key in fields.split()}


def times(run, jobs, project, cloud):
    """Each API has its own invocation window. Never sum durations of parallel jobs."""
    start, end = run["run_started_at"], run["updated_at"]
    active = [j for j in jobs if j["conclusion"] != "skipped"]
    first = min((j["started_at"] for j in active if j["started_at"]), default=None)
    last = max((j["completed_at"] for j in active if j["completed_at"]), default=None)

    def find(rows, name):
        matches = [row for row in rows if row["name"] == name and row["conclusion"] != "skipped"]
        return matches[0] if len(matches) == 1 else {}

    by_api = {}
    migration = project == "migration"
    # GitHub prefixes reusable workflow jobs with the name assigned by the caller.
    prefix = "MigrationCodelab / " if migration else "Aegis / "
    named = [dict(j, name=j["name"].removeprefix(prefix)) for j in active]
    for level in ("26", "29") if migration else ("31",):
        local = find(named, f"test ({level})" if migration else "test")
        runner = find(named, f"Firebase ({level})") if cloud else local
        prep = find(local.get("steps", []), "Build instrumentation APKs" if cloud else "Enable KVM group perms")
        inv = find(runner.get("steps", []), "Run instrumentation tests" if migration else "Tests")
        a, b = inv.get("started_at"), inv.get("completed_at")
        # MigrationCodelab enables KVM before checkout and toolchain setup.
        # Preserve that inclusive span separately from the implementation measure.
        prep_span = elapsed(prep.get("started_at"), b)
        early_kvm = migration and not cloud
        by_api[level] = dict(
            preparation_job_id=local.get("id"), invocation_job_id=runner.get("id"),
            invocation_job_s=runner.get("duration_s"), pre_s=elapsed(start, a),
            window_s=inv.get("duration_s"), post_s=elapsed(b, end),
            within_job_pre_s=elapsed(runner.get("started_at"), a),
            within_job_post_s=elapsed(b, runner.get("completed_at")),
            implementation_s=None if early_kvm else prep_span,
            kvm_to_invocation_end_s=prep_span if early_kvm else None,
            assembly_s=prep.get("duration_s") if cloud else None,
            handoff_s=elapsed(local.get("completed_at"), runner.get("started_at")) if cloud else None)
    return dict(created_to_start_s=elapsed(run["created_at"], start),
                run_s=elapsed(start, end), before_job_s=elapsed(start, first),
                job_s=elapsed(first, last), after_job_s=elapsed(last, end), by_api=by_api)


def collect(rid):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", rid):
        raise ValueError("Invalid run ID")
    path = f"actions/runs/{rid}"
    run = api(path)
    special = COMPAT.fullmatch(run["display_title"])
    match = special or TITLE.fullmatch(run["display_title"])
    if not (match and run["id"] == int(rid) and run["status"] == "completed"
            and run["event"] == "workflow_dispatch"
            and run["actor"]["id"] == 66279475 and run["run_attempt"] == 1
            and run["head_branch"] == "main" and re.fullmatch("[a-f0-9]{40}", run["head_sha"])
            and all(run[k]["id"] == 1520753923 and run[k]["full_name"] == REPO
                    for k in ("repository", "head_repository"))):
        raise ValueError("Unexpected study dispatch")
    project, rep, style = match.groups()
    name = "MigrationCodelab" if project == "migration" else "Aegis"
    expected = FIREBASE if style == "Firebase" else f".github/workflows/{name}-{style}.yml"
    if special:
        expected = ".github/workflows/MigrationCodelab-GMD-API26.yml"
    if run["path"] != expected:
        raise ValueError("Workflow path does not match dispatch title")

    def listing(endpoint, field):
        data = api(path + endpoint + "?per_page=100")
        if len(data[field]) != data["total_count"]:
            raise ValueError("Incomplete metadata")
        return data[field]

    jobs = []
    for raw in listing("/attempts/1/jobs", "jobs"):
        if (raw["run_id"], raw["run_attempt"], raw["head_sha"]) != (run["id"], 1, run["head_sha"]):
            raise ValueError("Mismatched job")
        job = select(raw, "id name run_id run_attempt head_sha status conclusion created_at started_at completed_at")
        job["duration_s"] = elapsed(job["started_at"], job["completed_at"])
        job["created_to_start_s"] = elapsed(job["created_at"], job["started_at"])
        job["steps"] = []
        for entry in raw.get("steps") or []:
            step = select(entry, "number name status conclusion started_at completed_at")
            step["duration_s"] = elapsed(step["started_at"], step["completed_at"])
            job["steps"].append(step)
        jobs.append(job)
    artifacts = []
    for artifact in listing("/artifacts", "artifacts"):
        if artifact["workflow_run"]["id"] != run["id"]:
            raise ValueError("Mismatched artifact")
        artifacts.append(select(artifact, "id name digest size_in_bytes created_at expires_at expired"))
    public = select(run, "id workflow_id run_number run_attempt display_title path head_branch head_sha "
                         "event status conclusion created_at run_started_at updated_at html_url")
    return dict(project=project, repetition=rep, style="Third-Party" if style == "Firebase" else style,
                include_in_measured_repetitions=False, review="pending", run=public, jobs=jobs,
                artifacts=artifacts, timing=times(public, jobs, project, style == "Firebase"))


def archive(rid):
    snapshot = collect(rid)
    dest = f"data/upstream/{snapshot['project']}-v1/telemetry/{rid}.json"
    if COMPAT.fullmatch(snapshot["run"]["display_title"]):
        dest = f"data/upstream/compatibility/telemetry/{rid}.json"
    raw = json.dumps(snapshot, indent=2, allow_nan=False) + "\n"
    # Deliberately omit the file SHA. GitHub will refuse any replacement.
    api("contents/" + dest, {"branch": BRANCH, "message": f"Record upstream study run {rid}",
                             "content": base64.b64encode(raw.encode()).decode()})
    print(f"Recorded {dest} on {BRANCH}. Audit snapshot retained.")
    return snapshot


if __name__ == "__main__":
    archive(os.environ["MEASURED_RUN"])
