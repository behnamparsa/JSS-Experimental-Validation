"""Build per-project CSV tables from the immutable dispatch evidence and run snapshots."""
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import median
import sys

from archive import elapsed
from slots import PROJECTS
from review import review

ROOT = Path("data/extension")
NOTES = {
    53227708101: "Pre-test configuration error. Aegis GMD execution setting checked with incorrect case.",
    53227797173: "Parallel build got HTTP 429 downloading a Robolectric dependency. Judge instrumentation separately.",
    53228551919: "Test Lab reported 21 passing and 2 failing cases. The independent build also encountered HTTP 429 downloading a dependency.",
    53228521786: "Independent build failed fetching a Robolectric dependency during the debug unit test task.",
    53228404177: "Fresh GMD R1 after configuration check repair. The earlier build populated a separate cache.",
}


def save_csv(file, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with file.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save_evidence(directory, snapshot, incoming):
    rid = snapshot["run"]["id"]
    path = directory / "evidence" / f"{rid}.json"
    if not path.exists():
        if not incoming:
            raise SystemExit("Pass the directory containing verified evidence ZIP folders to import missing evidence.")
        record = review(snapshot, incoming / str(rid))
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8") as out:
            json.dump(record, out, indent=2, allow_nan=False)
            out.write("\n")
    record = json.loads(path.read_text())
    if record["run_id"] != rid or record["controller_sha"] != snapshot["run"]["head_sha"]:
        raise ValueError("Mismatched snapshot or controller")
    return record


def table_row(project, s, ev):
    t, r = s["timing"], s["run"]
    rid = r["id"]
    jobs = [j for j in s["jobs"] if j["conclusion"] != "skipped"]
    start = min((j["started_at"] for j in jobs if j["started_at"]), default=None)
    stop = max((j["completed_at"] for j in jobs if j["completed_at"]), default=None)
    first_created = min((j["created_at"] for j in jobs if j["created_at"]), default=None)
    before_created = elapsed(r["run_started_at"], first_created)
    statuses = {j["name"]: j["conclusion"] for j in jobs}
    intervals = [("before_job_s", "job_s", "after_job_s"), ("pre_s", "window_s", "post_s")]
    for interval in intervals:
        if all(t[k] is not None for k in interval) and sum(t[k] for k in interval) != t["run_s"]:
            raise ValueError(f"Timing reconciliation failed for {rid}")
    if t["job_s"] != elapsed(start, stop):
        raise ValueError("Invalid job span")
    test_match = ev["workload_match"] and (ev["xml_match"] is True or ev.get("matrix_outcome") == "SUCCESS")
    if ev["ok"]:
        classification = "verified"
    elif test_match and ev["verdict"] in ("passed", "aggregate_passed") and ev["invocation"] == "success":
        classification = "review_parallel_or_other_failure"
    elif test_match and ev["verdict"] == "failed":
        classification = "matched_test_failure"
    else:
        classification = "unverified"
    row = dict(project=project, repetition=s["repetition"], style=s["style"], run_id=rid,
               url=r["html_url"], workflow=r["conclusion"], evidence=classification,
               build=statuses.get("Build Aegis", statuses.get("Build and lint MigrationCodelab")),
               instrumentation=statuses.get("Instrumentation"), remote=statuses.get("Firebase Test Lab"),
               invocation=ev["invocation"], verdict=ev["verdict"], workload_match=ev["workload_match"],
               reported_cases=len(ev["cases"]), passed=ev["counts"].get("passed",0),
               unknown=ev["counts"].get("unknown",0), skipped=ev["counts"].get("skipped",0),
               failed=ev["counts"].get("failed",0) + ev["counts"].get("error",0),
               api=ev["api"], abi=ev["abi"], build_cache=ev["build_cache_hit"], test_cache=ev["test_cache_hit"],
               build_image=ev["build_runner_image"], test_image=ev["runner_image"], matrix=ev["matrix_id"],
               controller=r["head_sha"], source=ev["source_sha"], created_at=r["created_at"],
               started_at=r["run_started_at"], first_job_created=first_created, first_job_started=start,
               last_job_completed=stop, updated_at=r["updated_at"], before_job_creation_s=before_created,
               note=NOTES.get(rid, ""))
    row.update(t)
    return row


def project_tables(project, incoming):
    directory = ROOT / (project + "-v1")
    rows, cases, jobs, steps = [], [], [], []
    for file in sorted((directory / "telemetry").glob("*.json")):
        s = json.loads(file.read_text())
        ev = save_evidence(directory, s, incoming)
        row = table_row(project, s, ev)
        rows.append(row)
        prefix = {k:row[k] for k in ("project","repetition","style","run_id")}
        cases.extend({**prefix, **case} for case in ev["cases"])
        for job in s["jobs"]:
            jobs.append({**prefix, **{k:v for k,v in job.items() if k != "steps"}})
            steps.extend({**prefix, "job_id":job["id"], "job":job["name"], **step} for step in job["steps"])
    if not rows:
        return []
    rows.sort(key=lambda r: r["first_job_started"] or r["created_at"])
    matrices = [r["matrix"] for r in rows if r["matrix"]]
    if len(matrices) != len(set(matrices)):
        raise ValueError("Duplicate matrix")
    verified_slots = Counter((r["repetition"],r["style"]) for r in rows if r["evidence"] == "verified")
    if any(n > 1 for n in verified_slots.values()):
        raise ValueError("Duplicate verified measurement")
    for name, records in [("run_registry", rows), ("cases", cases), ("jobs", jobs), ("steps", steps)]:
        if records:
            save_csv(directory / (name + ".csv"), records)
    print(project, len(rows), "dispatches", len(verified_slots), "verified")
    return rows


def report(incoming):
    by_project = {project: project_tables(project, incoming) for project in PROJECTS}
    lines = ["# Shared-controller pilots only", "",
        "**Excluded from the [upstream series](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/main/experiment).** The shared workflow selected only API 29 for MigrationCodelab, used a different cache policy, and included an extra job. This page retains the pilots for traceability. The [protocol](../../study/paired/README.md) identifies the pinned source, workload and execution order. See the [separate AndBible measurements](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/andbible-measurements-v1/data/extension/andbible-v1).", "",
        "GitHub starts the workflow clock before admitting queued runs. **Job span** covers the first active job start to the last active job finish, including slot validation, build time and handoffs. It excludes deliberate waiting before jobs start. The **pre-job** column includes that wait and normal scheduling. **Raw** is the unadjusted workflow time. All times are seconds.", "",
        "**Implementation** starts at KVM setup or Firebase APK assembly and ends at the invocation finish. It includes preparation and handoff. **Window** covers only the invocation step. Neither measure isolates time spent inside tests. Interpret results within each project and retain failed attempts.", ""]
    for project, rows in by_project.items():
        if not rows:
            continue
        passed = sum(r["workflow"]=="success" for r in rows)
        unique = len(set((r["repetition"],r["style"]) for r in rows))
        verified = sum(r["evidence"]=="verified" for r in rows)
        label = "MigrationCodelab" if project == "migration" else "Aegis"
        folder = project+"-v1/"
        lines += [f"## {label}", "", f"{unique} of four pilot slots have completed records. {passed} of {len(rows)} dispatches succeeded. {verified} have a successful workflow and verified evidence.", "",
                  " · ".join(f"[{title}]({folder}{path})" for title,path in [("Registry","run_registry.csv"),("Jobs","jobs.csv"),("Steps","steps.csv"),("Cases","cases.csv"),("Evidence","evidence"),("Snapshots","telemetry")] if (ROOT/folder/path).exists()), "",
                  "| Run | Round | Style | Workflow | Test verdict | Build / test cache | Raw | Pre-job | Job span | Window | Implementation |",
                  "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        def sec(x):
            return "—" if x is None else f"{x:g}"
        for r in rows:
            values = [f"[{r['run_id']}]({r['url']})",r["repetition"],r["style"],r["workflow"],r["verdict"].replace("_"," "),f"{r['build_cache'] or '—'} / {r['test_cache'] or '—'}"]
            values += [sec(r[k]) for k in ("run_s","before_job_s","job_s","window_s","implementation_s")]
            lines.append("| " + " | ".join(values) + " |")
        lines += [""] + [f"- Run {r['run_id']} — {r['note']}" for r in rows if r["note"]] + [""]
    lines += ["## Review rules","",
              "A workflow success requires the expected jobs and one active test invocation. Verification also checks the artifact size and digest, the source and workflow revisions, and the exact method IDs. Emulator reports are cross-checked against JUnit XML. A Firebase aggregate pass leaves unknown method statuses unknown. The registry separates build, invocation and test verdicts.", "",
              "The order is the observed start of the first active job. All dispatch attempts are retained. After the entry point was renamed, the remaining snapshots were collected through the same GitHub API and recorder logic offline. The recorder leaves analysis inclusion pending so the raw measurements remain independent of later inclusion decisions. The original test APKs and logs are omitted.", "",
              "Rebuild these tables offline with `python3 study/paired/summary.py` from the root of this branch. To import additional snapshots, pass the parent directory of the run-ID folders containing the original build.zip, test.zip and, for Firebase, cloud.zip evidence archives.",""]
    (ROOT/"README.md").write_text("\n".join(lines),encoding="utf-8")


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
