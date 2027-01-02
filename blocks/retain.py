"""Build an audit record and, only on full verification, a study registry row.

The caller authenticates the dispatch and binds it to a reviewed entry. This
module reads no files or network resources and never opens artifacts.
"""
from datetime import datetime
import re

REPOSITORY = "behnamparsa/JSS-Experimental-Validation"
BASE = f"https://github.com/{REPOSITORY}"
FIELDS = ("source_repository style phase repetition include_in_measured_repetitions "
          "run_id run_attempt run_conclusion run_started_at workflow_repository workflow_id "
          "workflow_path workflow_commit source_commit event job_id artifact_id run_url telemetry_path").split()
SOURCE = "Verify upstream test sources"
INVOKE = "Run instrumentation tests"
CHECK = "Verify executed methods"
SAVE = "Save study evidence"
ASSEMBLE = "Build instrumentation APKs"
APK_CHECK = "Verify APK source identity"
CLOUD_SAVE = "Save cloud evidence"
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
SHA = re.compile(r"[0-9a-f]{40}")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _id(value):
    return type(value) is int and 0 < value < 10**20


def _pick(record, fields):
    """Limit stored data to scalar fields. Never propagate API headers, signed links or logs."""
    if not isinstance(record, dict):
        record = {}
    return {k: record[k] if type(record.get(k)) in (str, int, bool) else None for k in fields.split()}


def _seconds(start, finish):
    if not (isinstance(start, str) and isinstance(finish, str)
            and STAMP.fullmatch(start) and STAMP.fullmatch(finish)):
        return None
    try:
        value = (datetime.fromisoformat(finish) - datetime.fromisoformat(start)).total_seconds()
    except ValueError:
        return None
    return int(value) if value >= 0 else None


def _job(raw):
    job = _pick(raw, "id name run_id run_attempt head_sha status conclusion created_at started_at completed_at")
    job["duration_s"] = _seconds(job["started_at"], job["completed_at"])
    job["created_to_start_s"] = _seconds(job["created_at"], job["started_at"])
    job["steps"] = []
    for item in raw["steps"] if isinstance(raw, dict) and isinstance(raw.get("steps"), list) else []:
        step = _pick(item, "number name status conclusion started_at completed_at")
        step["duration_s"] = _seconds(step["started_at"], step["completed_at"])
        job["steps"].append(step)
    return job


def _one(active, name):
    matches = [(j, s) for j in active for s in j["steps"]
               if s["name"] == name and s["conclusion"] != "skipped"]
    return matches[0] if len(matches) == 1 else ({}, {})


def _timing(run, active, level, cloud):
    """Preserve observed boundaries even if a build or test did not succeed."""
    start, end = run["run_started_at"], run["updated_at"]
    first = min((j["started_at"] for j in active if isinstance(j["started_at"], str)), default=None)
    last = max((j["completed_at"] for j in active if isinstance(j["completed_at"], str)), default=None)
    runner, call = _one(active, INVOKE)
    prep, init = _one(active, ASSEMBLE if cloud else SOURCE)
    a, b = call.get("started_at"), call.get("completed_at")
    span_start, span_end = prep.get("started_at"), runner.get("completed_at")
    level_times = dict(
        preparation_job_id=prep.get("id"), invocation_job_id=runner.get("id"),
        invocation_job_s=runner.get("duration_s"), api_job_span_s=_seconds(span_start, span_end),
        api_job_pre_s=_seconds(span_start, a), api_job_post_s=_seconds(b, span_end),
        pre_s=_seconds(start, a), window_s=_seconds(a, b), post_s=_seconds(b, end),
        within_job_pre_s=_seconds(runner.get("started_at"), a), within_job_post_s=_seconds(b, span_end),
        assembly_s=init.get("duration_s") if cloud else None,
        handoff_s=_seconds(prep.get("completed_at"), runner.get("started_at")) if cloud else None,
        implementation_s=_seconds(init.get("started_at"), b) if cloud else None)
    if call:
        marker = dict(job_id=runner["id"], step_number=call["number"])
        level_times.update(invocation_start=dict(**marker, at=a), invocation_end=dict(**marker, at=b))
    return dict(created_to_start_s=_seconds(run["created_at"], start), run_s=_seconds(start, end),
                before_job_s=_seconds(start, first), job_s=_seconds(first, last), after_job_s=_seconds(last, end),
                by_api={level: level_times})


def _validate_jobs(run, jobs, cloud):
    seen, names = set(), set()
    for j in jobs:
        _require(_id(j["id"]) and j["id"] not in seen, "Invalid or duplicate job ID")
        seen.add(j["id"])
        _require(j["run_id"] == run["id"] and _id(j["run_id"]) and j["head_sha"] == run["head_sha"]
                 and _id(j["run_attempt"]) and j["run_attempt"] == 1 and j["status"] == "completed",
                 "Job does not match the completed first attempt")
        if j["conclusion"] == "skipped":
            continue
        _require(j["conclusion"] == "success" and isinstance(j["name"], str) and j["name"]
                 and j["name"] not in names and j["steps"], "Unsuccessful, empty or duplicate active job")
        names.add(j["name"])
        _require(j["duration_s"] is not None and j["created_to_start_s"] is not None
                 and _seconds(run["run_started_at"], j["started_at"]) is not None
                 and _seconds(j["completed_at"], run["updated_at"]) is not None,
                 "Invalid job timestamps")
        number, past = 0, j["started_at"]
        for s in j["steps"]:
            _require(_id(s["number"]) and s["number"] > number and s["status"] == "completed"
                     and isinstance(s["name"], str) and s["name"] and s["conclusion"] in ("success", "skipped"),
                     "Invalid step identity, order or outcome")
            number = s["number"]
            if s["conclusion"] != "skipped":
                _require(s["duration_s"] is not None and _seconds(past, s["started_at"]) is not None
                         and _seconds(s["completed_at"], j["completed_at"]) is not None, "Invalid step timestamps")
                past = s["completed_at"]
        _require(any(s["conclusion"] == "success" for s in j["steps"]), "Empty active job")

    active = [j for j in jobs if j["conclusion"] != "skipped"]
    def sequence(required):
        job, previous = None, 0
        for name in required:
            found = [(j, s) for j in active for s in j["steps"] if s["name"] == name]
            _require(len(found) == 1, "Missing or repeated step " + name)
            current, step = found[0]
            _require((job is None or current is job) and step["number"] > previous
                     and step["conclusion"] == "success", "Skipped, reordered or misplaced step " + name)
            job, previous = current, step["number"]
        return job

    if cloud:
        prep = sequence([SOURCE, ASSEMBLE, APK_CHECK, SAVE])
        runner = sequence([INVOKE, CHECK, CLOUD_SAVE])
        _require(prep is not runner and _seconds(prep["completed_at"], runner["started_at"]) is not None,
                 "Cloud submission must follow a separate preparation job")
        return [prep["id"], runner["id"]]
    _require(not any(s["name"] in (ASSEMBLE, APK_CHECK, CLOUD_SAVE) and s["conclusion"] != "skipped"
                     for j in active for s in j["steps"]), "Cloud steps in emulator dispatch")
    return [sequence([SOURCE, INVOKE, CHECK, SAVE])["id"]]


def _artifacts(raw, run, key, slot, style):
    rid = run["id"]
    names = [f"block-{key}-{slot}-{style}-{rid}"]
    if style == "Firebase":
        names.append(f"block-cloud-{key}-{slot}-{rid}")
    selected = []
    for name in names:
        hits = [a for a in raw if a.get("name") == name]
        _require(len(hits) == 1, "Missing or duplicate study artifact " + name)
        item = hits[0]
        aid = item["id"]
        _require(_id(aid) and sum(a.get("id") == aid for a in raw) == 1
                 and item["expired"] is False and _id(item["size_in_bytes"])
                 and item["size_in_bytes"] <= 32 * 1024**2
                 and re.fullmatch(r"sha256:[a-f0-9]{64}", item["digest"]), "Invalid evidence metadata")
        if "workflow_run" in item:
            parent = item["workflow_run"]
            _require(_id(parent["id"]) and parent["id"] == rid and parent["head_sha"] == run["head_sha"]
                     and parent["head_branch"] == "main" and parent["repository_id"] == 1520753923
                     and parent["head_repository_id"] == 1520753923, "Evidence belongs to another run")
        _require(_seconds(run["run_started_at"], item["created_at"]) is not None
                 and _seconds(item["created_at"], run["updated_at"]) is not None
                 and (_seconds(item["created_at"], item["expires_at"]) or 0) > 0,
                 "Invalid evidence timestamps")
        result = _pick(item, "id name digest size_in_bytes created_at expires_at")
        result["html_url"] = f"{run['html_url']}/artifacts/{aid}"
        selected.append(result)
    return selected


def _verified(snapshot, raw_artifacts, entry, slot, style):
    run, timing = snapshot["run"], snapshot["timing"]
    rid, sha, path = run["id"], run["head_sha"], run["path"]
    _require(_id(rid) and _id(run["workflow_id"]) and _id(run["run_number"]) and SHA.fullmatch(sha)
             and _id(run["run_attempt"]) and run["run_attempt"] == 1 and run["head_branch"] == "main"
             and run["event"] == "workflow_dispatch" and run["status"] == "completed"
             and run["html_url"] == f"{BASE}/actions/runs/{rid}", "Unexpected run metadata")
    _require(run["conclusion"] == "success", "Workflow did not succeed")
    _require(slot in ("R1","R2","R3") and style in ("Community","Custom","GMD","Firebase")
             and re.fullmatch(r"[A-Za-z0-9._-]+", entry["key"]) and _id(entry["api"])
             and SHA.fullmatch(entry["commit"]) and SHA.fullmatch(entry["workflow_blob"])
             and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", entry["repo"]),
             "Unexpected project, source or slot")
    _require(path.startswith(".github/workflows/") and path.endswith((".yaml",".yml"))
             and ".." not in path and isinstance(run["display_title"], str) and run["display_title"],
             "Invalid dispatch path or title")
    source = entry["source"]
    _require(source.startswith(f"https://github.com/{entry['repo']}/blob/{entry['commit']}/.github/workflows/")
             and source.endswith("/"+entry["workflow"].split("/")[-1]), "Upstream workflow pin mismatch")
    _require(all(timing[k] is not None for k in ("created_to_start_s","run_s","before_job_s","job_s","after_job_s"))
             and timing["before_job_s"] + timing["job_s"] + timing["after_job_s"] == timing["run_s"],
             "Inconsistent workflow interval")
    cloud, level = style == "Firebase", str(entry["api"])
    job_ids = _validate_jobs(run, snapshot["jobs"], cloud)
    api = dict(timing["by_api"][level])
    _require((api["window_s"] or 0) > 0, "No invocation duration")
    for total, left, right in [(timing["run_s"], "pre_s", "post_s"),
                               (api["invocation_job_s"], "within_job_pre_s", "within_job_post_s"),
                               (api["api_job_span_s"], "api_job_pre_s", "api_job_post_s")]:
        _require(total == api[left] + api["window_s"] + api[right], "Invocation timing mismatch")
    artifacts = _artifacts(raw_artifacts, run, entry["key"], slot, style)
    api["artifact_ids"] = [a["id"] for a in artifacts]
    active = sorted((j for j in snapshot["jobs"] if j["conclusion"] != "skipped"),
                    key=lambda j: (j["started_at"], j["id"]))
    active = [dict(j, html_url=f"{run['html_url']}/job/{j['id']}") for j in active]
    attempt = f"https://api.github.com/repos/{REPOSITORY}/actions/runs/{rid}/attempts/1"
    config = _pick(entry, "key root module variant workflow_blob")
    config.update(api_levels=[level], upstream_workflow=source, workflow_url=f"{BASE}/blob/{sha}/{path}")
    telemetry = dict(schema_version=3, workflow_repository=REPOSITORY, source_repository=entry["repo"],
                     source_commit=entry["commit"], style=snapshot["style"], phase="study", repetition=slot,
                     include_in_measured_repetitions=True, attempt_api_url=attempt, jobs_api_url=attempt+"/jobs",
                     run=run, jobs=active, artifacts=artifacts, configuration=config,
                     timing={k:v for k,v in timing.items() if k!="by_api"},
                     instrumentation=dict(job_ids=job_ids, by_api={level:api}),
                     test_report=dict(basis="Successful source and method verification steps and artifact metadata",
                                      artifact_contents_reviewed_by_collector=False))
    row = dict(source_repository=entry["repo"], style=snapshot["style"], phase="study", repetition=slot,
               include_in_measured_repetitions="true", run_id=str(rid), run_attempt="1", run_conclusion="success",
               run_started_at=run["run_started_at"], workflow_repository=REPOSITORY, workflow_id=str(run["workflow_id"]),
               workflow_path=path, workflow_commit=sha, source_commit=entry["commit"], event="workflow_dispatch",
               job_id="|".join(str(j["id"]) for j in active), artifact_id="|".join(str(a["id"]) for a in artifacts),
               run_url=run["html_url"], telemetry_path=f"data/telemetry/{rid}/attempt-1.json")
    return row, telemetry


def make_record(run, jobs, artifacts, entry, slot, style):
    """Return (row, telemetry, audit). Failed or unverified attempts produce an audit only."""
    public = _pick(run, "id workflow_id html_url head_sha head_branch event run_number run_attempt name status "
                        "conclusion created_at run_started_at updated_at path display_title")
    project = _pick(entry, "key repo commit api")
    sanitized = [_job(j) for j in jobs] if isinstance(jobs, list) else []
    active = [j for j in sanitized if j["conclusion"] != "skipped"]
    files = [_pick(a, "id name digest size_in_bytes created_at expires_at expired")
             for a in artifacts] if isinstance(artifacts, list) else []
    audit = dict(schema_version=3, project=project["key"], source_repository=project["repo"],
                 source_commit=project["commit"], workflow_repository=REPOSITORY, phase="study",
                 repetition=slot, style="Third-Party" if style=="Firebase" else style,
                 include_in_measured_repetitions=False, run=public, jobs=sanitized, artifacts=files,
                 timing=_timing(public, active, str(project["api"]), style=="Firebase"), issues=[])
    try:
        _require(isinstance(artifacts, list), "Expected an artifact list")
        row, telemetry = _verified(audit, artifacts, entry, slot, style)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as error:
        audit["issues"].append(str(error) if isinstance(error, ValueError) else "Missing or malformed metadata")
        return None, None, audit
    audit["include_in_measured_repetitions"] = True
    return row, telemetry, audit
