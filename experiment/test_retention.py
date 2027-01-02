"""Offline conversion checks. Synthetic metadata only, no GitHub client or downloads."""
from copy import deepcopy
import json
import unittest

import retention as r


def when(i):
    return f"2027-01-01T00:00:{i:02d}Z"


def make_job(jid, name, start, names):
    steps = [dict(name=item, number=i, status="completed", conclusion="success",
                  started_at=when(start+i), completed_at=when(start+i+1), duration_s=1.0)
             for i, item in enumerate(names, 1)]
    return dict(id=jid, name=name, run_id=17, run_attempt=1, status="completed", conclusion="success",
                head_sha="a"*40, steps=steps, created_at=when(start-1), started_at=when(start),
                completed_at=when(start+11), duration_s=11.0)


def fixture(project="migration", cloud=False):
    from archive import times
    name, source, revision, original, apis = r.SOURCES[project]
    style = "Firebase" if cloud else "Community"
    endpoints = f"https://github.com/{source}/blob/{revision}/.github/workflows/{original}"
    plan = {project: dict(source=source, revision=revision, upstream=endpoints, api_levels=apis[:],
                          rounds={"R2": [style]})}
    role = f"Upstream / {project} / R2 / {style}"
    file = "andbible-study-firebase.yml" if cloud else f"{name}-Community.yml"
    run = dict(id=17, display_title=role, head_sha="a"*40, path=".github/workflows/" + file,
               run_attempt=1, workflow_id=95, run_number=40, status="completed", conclusion="success",
               created_at=when(0), run_started_at=when(1), updated_at=when(59),
               event="workflow_dispatch", head_branch="main",
               html_url=f"https://github.com/{r.REPOSITORY}/actions/runs/17", private="SECRET")
    approved = {"17": dict(project=project, repetition="R2", style=style, head_sha=run["head_sha"])}
    prefix = name + " / " if cloud else ""
    migration = project == "migration"
    build = ["Checkout", "Build project"] if migration else ["Checkout the code", "Validate Gradle wrapper", "Build the app"]
    jobs = [make_job(101, prefix+"build", 2, build)]
    records = []
    for i, api in enumerate(apis):
        stem = prefix + (f"test ({api})" if migration else "test")
        pre = ["Checkout", "Load study evidence tools at this workflow revision",
               "Verify upstream workflow, revision and all androidTest files"]
        invoke = "Run instrumentation tests" if migration else "Tests"
        if cloud:
            jobs.append(make_job(102+i, stem, 16+i, pre + ["Build instrumentation APKs",
                "Verify the source files and identify the two APKs",
                "Send only this API entry's debug pair to the isolated Test Lab job", "Save the APK build receipt"]))
            jobs.append(make_job(106+i, f"Firebase ({api})", 34+i, ["Check out only the trusted study scripts",
                "Download this run's APK pair without running project code",
                "Verify Firebase access, device availability and any APK pair", "Reserve this repetition once",
                invoke, "Check matrix identity, case IDs and aggregate outcome", "Save redacted build and matrix evidence"]))
            names = [f"upstream-source-{api}-17", f"upstream-{project}-matrix-api-{api}-R2-17"]
        else:
            pre.insert(0 if migration else 1, "Enable KVM group perms")
            jobs.append(make_job(102+i, stem, 16+i, pre + [invoke,
                "Verify test sources after execution and compare JUnit method IDs", "Preserve execution evidence"]))
            names = [f"upstream-{project}-{style}-R2-api-{api}-17"]
        for n in names:
            records.append(dict(id=201+len(records), name=n, size_in_bytes=1200, expired=False,
                                digest="sha256:"+str(len(records))*64, created_at=when(24), expires_at=when(59),
                                download_url="SECRET"))
    snapshot = dict(project=project, repetition="R2", style="Third-Party" if cloud else style,
                    run=run, jobs=jobs, timing=times(run, jobs, project, cloud), artifacts=records)
    return snapshot, plan, approved


class RetentionTest(unittest.TestCase):
    def test_layout_and_scope(self):
        for key in ("aegis", "migration"):
            for cloud in (True, False):
                with self.subTest(project=key, cloud=cloud):
                    snap, plan, approved = fixture(key, cloud)
                    original = deepcopy(snap)
                    row, telemetry = r.make_entry(snap, plan, approved)
                    self.assertEqual(original, snap)
                    self.assertTrue(all(isinstance(v, str) for v in row.values()))
                    self.assertEqual(row["include_in_measured_repetitions"], "true")
                    self.assertIs(telemetry["include_in_measured_repetitions"], True)
                    self.assertEqual(telemetry["schema_version"], 2)
                    self.assertEqual(telemetry["style"], "Third-Party" if cloud else "Community")
                    self.assertEqual(row["telemetry_path"], "data/telemetry/17/attempt-1.json")
                    self.assertNotIn("SECRET", json.dumps(telemetry))
                    self.assertNotIn("cases", telemetry["test_report"])
                    self.assertFalse(telemetry["test_report"]["artifact_contents_reviewed_by_collector"])
                    self.assertEqual(len(row["job_id"].split("|")), len(snap["jobs"]))
                    self.assertEqual(len(row["artifact_id"].split("|")), len(snap["artifacts"]))
                    by_api = telemetry["instrumentation"]["by_api"]
                    self.assertEqual(list(by_api), plan[key]["api_levels"])
                    for api, entry in by_api.items():
                        self.assertEqual(entry["api_job_span_s"], 29 if cloud else 11)
                        self.assertEqual(entry["invocation_start"]["job_id"], entry["invocation_job_id"])
                        self.assertLess(entry["invocation_start"]["at"], entry["invocation_end"]["at"])
                        self.assertTrue(entry["offline_review_path"].endswith(f"/17-{api}.json"))

    def test_wrong_dispatch_or_source(self):
        for change in ({"run_attempt": 2}, {"head_sha":"b"*40}, {"head_branch":"other"}, {"event":"push"},
                       {"display_title":"Upstream / migration / R2 / Custom"}, {"html_url":"https://example.org"},
                       {"path":".github/workflows/Aegis-Community.yml"}, {"conclusion":"failure"}):
            snap, plan, approved = fixture()
            snap["run"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.make_entry(snap, plan, approved)
        snap, plan, approved = fixture()
        with self.assertRaises(ValueError):
            r.make_entry(snap, plan, {})
        plan["migration"]["revision"] = "b"*40
        with self.assertRaises(ValueError):
            r.make_entry(snap, plan, approved)

    def test_missing_or_failed_build_and_duplicate_jobs(self):
        for action in ("fail", "skip", "remove", "repeat", "same_name"):
            snap, plan, approved = fixture()
            jobs = snap["jobs"]
            if action in ("fail", "skip"):
                jobs[0]["conclusion"] = "failure" if action == "fail" else "skipped"
            if action == "remove":
                jobs.pop(0)
            if action == "repeat":
                jobs.append(jobs[1])
            if action == "same_name":
                jobs[2]["name"] = jobs[1]["name"]
            with self.subTest(action=action), self.assertRaises(ValueError):
                r.make_entry(snap, plan, approved)

    def test_mandatory_steps_and_timing(self):
        for cloud in (True, False):
            for action in ("absent", "skipped", "failed", "timestamp", "telemetry"):
                snap, plan, approved = fixture(cloud=cloud)
                steps = snap["jobs"][-1]["steps"]
                if action == "absent":
                    steps.pop(-2)
                elif action in ("skipped", "failed"):
                    steps[-2]["conclusion"] = "skipped" if action == "skipped" else "failure"
                elif action == "timestamp":
                    steps[-3]["started_at"] = when(0)
                else:
                    snap["timing"]["by_api"]["29"]["window_s"] = 5.0
                with self.subTest(cloud=cloud, action=action), self.assertRaises(ValueError):
                    r.make_entry(snap, plan, approved)

    def test_artifacts(self):
        for change in ({"id":201}, {"digest":"bad"}, {"name":"other"}, {"size_in_bytes":0},
                       {"expired":True}, {"size_in_bytes":40*1024**2}):
            snap, plan, approved = fixture(cloud=True)
            snap["artifacts"][-1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.make_entry(snap, plan, approved)


if __name__ == "__main__":
    unittest.main()
