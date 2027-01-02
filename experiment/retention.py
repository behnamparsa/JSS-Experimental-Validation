"""Pure conversion of owner-checked recorder snapshots. No network or ZIP access."""
from datetime import datetime
import re

REPOSITORY = "behnamparsa/JSS-Experimental-Validation"
RESULTS_BRANCH = "study/upstream-measurements-v1"
TITLE = re.compile(r"Upstream / (migration|aegis) / (R[123]) / (Community|Custom|GMD|Firebase)")
SOURCES = {
    "migration": ("MigrationCodelab", "android/codelab-android-compose",
                  "11b4c9d97d6bb0b2676b1fed6f0a8f2653a6a18c", "MigrationCodelab.yaml", ["26", "29"]),
    "aegis": ("Aegis", "beemdevelopment/Aegis",
              "d5b5246efee1fa2c0cf2466e3df87a4f8b33a2f8", "build-app-workflow.yaml", ["31"]),
}


def _require(ok, message="Inconsistent study metadata"):
    if not ok:
        raise ValueError(message)


def _check(item, **expected):
    # JSON round-trips may represent a whole-second duration as 8 or 8.0.
    for key, value in expected.items():
        kinds = (float, int) if type(value) is float else (type(value),)
        _require(type(item[key]) in kinds and item[key] == value)


def _number(value):
    _require(type(value) is int and 0 < value < 10**20)
    return value


def _elapsed(start, end):
    for value in (start, end):
        _require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value))
    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    _require(seconds >= 0, "Reversed timestamps")
    return seconds


def _select(item, fields):
    return {key: item[key] for key in fields.split()}


def _active_jobs(snapshot, run):
    jobs, seen = {}, set()
    for job in snapshot["jobs"]:
        _check(job, run_id=run["id"], head_sha=run["head_sha"], run_attempt=1, status="completed")
        jid = _number(job["id"])
        _require(jid not in seen, "Repeated job ID")
        seen.add(jid)
        if job["conclusion"] == "skipped":
            continue
        _require(job["conclusion"] == "success" and job["name"] not in jobs, "Unsuccessful or duplicate job")
        _elapsed(run["run_started_at"], job["started_at"])
        _elapsed(job["completed_at"], run["updated_at"])
        _check(job, duration_s=_elapsed(job["started_at"], job["completed_at"]))
        clean = _select(job, "id name run_id run_attempt head_sha status conclusion created_at started_at completed_at duration_s")
        clean.update(html_url=f"{run['html_url']}/job/{jid}", steps=[])
        previous = 0
        for step in job["steps"]:
            _require(_number(step["number"]) > previous and step["status"] == "completed"
                     and step["conclusion"] in ("success", "skipped"), "Invalid step outcome or order")
            previous = step["number"]
            if step["conclusion"] == "success":
                _elapsed(job["started_at"], step["started_at"])
                _elapsed(step["completed_at"], job["completed_at"])
                _check(step, duration_s=_elapsed(step["started_at"], step["completed_at"]))
            clean["steps"].append(_select(step, "number name status conclusion started_at completed_at duration_s"))
        jobs[job["name"]] = clean
    return jobs


def _steps(job, names):
    """Each mandatory step must have succeeded exactly once and in workflow order."""
    hits = {}
    previous, end = 0, job["started_at"]
    for name in names:
        rows = [s for s in job["steps"] if s["name"] == name]
        _require(len(rows) == 1 and rows[0]["conclusion"] == "success"
                 and rows[0]["number"] > previous, "Missing, repeated or skipped mandatory step")
        step = hits[name] = rows[0]
        _elapsed(end, step["started_at"])
        previous, end = step["number"], step["completed_at"]
    return hits


def _evidence(snapshot, name, run):
    records = [a for a in snapshot["artifacts"] if a["name"] == name]
    _require(len(records) == 1, "Expected exactly one evidence artifact")
    item = records[0]
    aid = _number(item["id"])
    _require(sum(a["id"] == aid for a in snapshot["artifacts"]) == 1 and item["expired"] is False
             and _number(item["size_in_bytes"]) <= 32 * 1024**2
             and re.fullmatch(r"sha256:[0-9a-f]{64}", item["digest"]), "Invalid evidence metadata")
    _elapsed(run["run_started_at"], item["created_at"])
    _elapsed(item["created_at"], run["updated_at"])
    _elapsed(item["created_at"], item["expires_at"])
    selected = _select(item, "id name digest size_in_bytes created_at expires_at")
    selected["html_url"] = f"{run['html_url']}/artifacts/{aid}"
    return selected


def _screen(snapshot, plan, approved):
    run = snapshot["run"]
    rid, sha = _number(run["id"]), run["head_sha"]
    match = TITLE.fullmatch(run["display_title"])
    _require(match and re.fullmatch(r"[a-f0-9]{40}", sha), "Unexpected title or workflow commit")
    project, rep, style = match.groups()
    _check(approved[str(rid)], project=project, repetition=rep, style=style, head_sha=sha)
    cloud, migration = style == "Firebase", project == "migration"
    label = "Third-Party" if cloud else style
    _check(snapshot, project=project, repetition=rep, style=label)
    name, source, revision, original, levels = SOURCES[project]
    upstream = f"https://github.com/{source}/blob/{revision}/.github/workflows/{original}"
    _check(plan[project], source=source, revision=revision, upstream=upstream, api_levels=levels)
    _require(plan[project]["rounds"][rep].count(style) == 1, "Unplanned selection")
    path = ".github/workflows/" + ("andbible-study-firebase.yml" if cloud else f"{name}-{style}.yml")
    url = f"https://github.com/{REPOSITORY}/actions/runs/{rid}"
    _check(run, path=path, html_url=url, event="workflow_dispatch", run_attempt=1,
           status="completed", conclusion="success", head_branch="main")
    _number(run["workflow_id"])
    _number(run["run_number"])
    jobs = _active_jobs(snapshot, run)
    prefix = name + " / " if cloud else ""
    build = prefix + "build"
    stages = {level: prefix + (f"test ({level})" if migration else "test") for level in levels}
    remote = {level: f"Firebase ({level})" for level in levels} if cloud else {}
    _require(set(jobs) == {build, *stages.values(), *remote.values()}, "Unexpected active job set")
    _steps(jobs[build], ["Checkout", "Build project"] if migration else
           ["Checkout the code", "Validate Gradle wrapper", "Build the app"])
    active = sorted(jobs.values(), key=lambda j: (j["started_at"], j["id"]))
    start, end = run["run_started_at"], run["updated_at"]
    first, last = active[0]["started_at"], max(j["completed_at"] for j in active)
    timing = dict(created_to_start_s=_elapsed(run["created_at"], start), run_s=_elapsed(start, end),
                  before_job_s=_elapsed(start, first), job_s=_elapsed(first, last), after_job_s=_elapsed(last, end))
    _check(snapshot["timing"], **timing)
    _require(set(snapshot["timing"]["by_api"]) == set(levels))
    artifacts, entries = [], {}
    root = f"data/upstream/{project}-v1"
    for level in levels:
        prep = jobs[stages[level]]
        runner = jobs[remote[level]] if cloud else prep
        if migration:
            _elapsed(jobs[build]["completed_at"], prep["started_at"])
        inv = "Run instrumentation tests" if migration else "Tests"
        checks = ["Checkout", "Load study evidence tools at this workflow revision",
                  "Verify upstream workflow, revision and all androidTest files"]
        if cloud:
            made = _steps(prep, checks + ["Build instrumentation APKs", "Verify the source files and identify the two APKs",
                          "Send only this API entry's debug pair to the isolated Test Lab job", "Save the APK build receipt"])
            call = _steps(runner, ["Check out only the trusted study scripts",
                          "Download this run's APK pair without running project code",
                          "Verify Firebase access, device availability and any APK pair", "Reserve this repetition once",
                          inv, "Check matrix identity, case IDs and aggregate outcome",
                          "Save redacted build and matrix evidence"])[inv]
            initial = made["Build instrumentation APKs"]
            names = [f"upstream-source-{level}-{rid}", f"upstream-{project}-matrix-api-{level}-{rep}-{rid}"]
        else:
            checks.insert(0 if migration else 1, "Enable KVM group perms")
            checked = _steps(prep, checks + [inv, "Verify test sources after execution and compare JUnit method IDs",
                                             "Preserve execution evidence"])
            initial, call = checked["Enable KVM group perms"], checked[inv]
            names = [f"upstream-{project}-{style}-{rep}-api-{level}-{rid}"]
        selected = [_evidence(snapshot, n, run) for n in names]
        artifacts.extend(selected)
        a, b = call["started_at"], call["completed_at"]
        span = _elapsed(initial["started_at"], b)
        _require(_elapsed(a, b) > 0, "No invocation duration")
        api = dict(preparation_job_id=prep["id"], invocation_job_id=runner["id"],
                   invocation_job_s=runner["duration_s"], pre_s=_elapsed(start, a), window_s=_elapsed(a, b),
                   post_s=_elapsed(b, end), within_job_pre_s=_elapsed(runner["started_at"], a),
                   within_job_post_s=_elapsed(b, runner["completed_at"]),
                   implementation_s=None if migration and not cloud else span,
                   kvm_to_invocation_end_s=span if migration and not cloud else None,
                   assembly_s=initial["duration_s"] if cloud else None,
                   handoff_s=_elapsed(prep["completed_at"], runner["started_at"]) if cloud else None)
        _check(snapshot["timing"]["by_api"][level], **api)
        marker = dict(job_id=runner["id"], step_number=call["number"])
        entries[level] = dict(**api, invocation_start=dict(**marker, at=a), invocation_end=dict(**marker, at=b),
                              api_job_span_s=_elapsed(prep["started_at"], runner["completed_at"]),
                              artifact_ids=[x["id"] for x in selected],
                              offline_review_path=f"{root}/evidence/{rid}-{level}.json")
    attempt = f"https://api.github.com/repos/{REPOSITORY}/actions/runs/{rid}/attempts/1"
    public = _select(run, "id workflow_id html_url head_sha head_branch event run_number run_attempt status conclusion "
                          "created_at run_started_at updated_at path display_title")
    public["name"] = "JSS - Firebase" if cloud else f"{name} - {style}"
    telemetry = dict(schema_version=2, workflow_repository=REPOSITORY, source_repository=source,
                     source_commit=revision, style=label, phase="study", repetition=rep,
                     include_in_measured_repetitions=True, attempt_api_url=attempt, jobs_api_url=attempt + "/jobs",
                     run=public, jobs=active, artifacts=artifacts, timing=timing,
                     instrumentation=dict(job_ids=[j["id"] for j in active if j["name"] != build], by_api=entries),
                     configuration=dict(api_levels=list(levels), upstream_workflow=upstream,
                                        workflow_url=f"https://github.com/{REPOSITORY}/blob/{sha}/{path}"),
                     test_report=dict(basis="Successful pinned CI verification steps and GitHub artifact metadata",
                                      offline_review_branch=RESULTS_BRANCH, snapshot_path=f"{root}/telemetry/{rid}.json",
                                      artifact_contents_reviewed_by_collector=False))
    row = dict(source_repository=source, style=label, phase="study", repetition=rep,
               include_in_measured_repetitions="true", run_id=str(rid), run_attempt="1", run_conclusion="success",
               run_started_at=start, workflow_repository=REPOSITORY, workflow_id=str(run["workflow_id"]),
               workflow_path=path, workflow_commit=sha, source_commit=revision, event="workflow_dispatch",
               job_id="|".join(str(j["id"]) for j in active), artifact_id="|".join(str(a["id"]) for a in artifacts),
               run_url=url, telemetry_path=f"data/telemetry/{rid}/attempt-1.json")
    return row, telemetry


def make_entry(snapshot, plan, approved):
    """Return a registry row and v2 telemetry or raise ValueError. Caller authenticates the recorder."""
    try:
        return _screen(snapshot, plan, approved)
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("Missing or malformed recorder metadata") from exc
