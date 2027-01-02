"""Offline checks for the owner-only, create-only recorder."""
import base64
import json
import unittest
from unittest.mock import patch

import archive


def ts(seconds):
    return f"2027-01-01T00:00:{seconds:02}Z"


def job(start, end, job_name, name, result="success"):
    return dict(id=start, run_id=17, run_attempt=1, head_sha="a"*40,
                name=job_name, status="completed", conclusion=result,
                created_at=ts(start-1), started_at=ts(start), completed_at=ts(end),
                steps=[dict(name=name, conclusion=result, started_at=ts(start+1),
                            completed_at=ts(end-1), details_url="PRIVATE")])


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        repo = dict(id=1520753923, full_name=archive.REPO)
        self.run = dict(id=17, name="JSS - Firebase", display_title="Upstream / migration / R1 / Firebase",
                        repository=repo, head_repository=repo, actor=dict(id=66279475, login="PRIVATE"),
                        run_attempt=1, event="workflow_dispatch", head_branch="main", path=archive.FIREBASE,
                        head_sha="a"*40, status="completed", conclusion="success",
                        created_at=ts(0), run_started_at=ts(2), updated_at=ts(50), logs_url="PRIVATE")
        self.jobs = [
            job(4, 10, "MigrationCodelab / build", "Build"),
            job(11, 25, "MigrationCodelab / test (26)", "Build instrumentation APKs"),
            job(12, 27, "MigrationCodelab / test (29)", "Build instrumentation APKs"),
            job(29, 42, "Firebase (26)", "Run instrumentation tests"),
            job(30, 45, "Firebase (29)", "Run instrumentation tests"),
            job(43, 49, "Firebase (31)", "Tests", "skipped")]
        self.item = dict(id=1, workflow_run={"id": 17}, archive_download_url="PRIVATE")
        self.writes = []
        stub = patch.object(archive, "api", side_effect=self.fake)
        stub.start()
        self.addCleanup(stub.stop)

    def fake(self, path, body=None):
        if body is not None:
            self.writes.append((path, body))
            return {}
        return {"actions/runs/17": self.run,
                "actions/runs/17/attempts/1/jobs?per_page=100": dict(total_count=len(self.jobs), jobs=self.jobs),
                "actions/runs/17/artifacts?per_page=100": dict(total_count=1, artifacts=[self.item])}[path]

    def test_isolate_compatibility(self):
        self.run.update(display_title="Compatibility / migration / R1 / GMD / API 26",
                        path=".github/workflows/MigrationCodelab-GMD-API26.yml")
        self.jobs = [job(10, 39, "test (26)", "Run instrumentation tests")]
        archive.archive("17")
        path, body = self.writes[0]
        self.assertEqual(path, "contents/data/upstream/compatibility/telemetry/17.json")
        snap = json.loads(base64.b64decode(body["content"]))
        self.assertEqual(snap["timing"]["by_api"]["26"]["window_s"], 27)
        self.run.update(path=".github/workflows/MigrationCodelab-GMD.yml")
        with self.assertRaises(ValueError):
            archive.collect("17")

    def test_create_and_redact(self):
        archive.archive("17")
        (path, body), = self.writes
        self.assertEqual(path, "contents/data/upstream/migration-v1/telemetry/17.json")
        self.assertEqual(body["branch"], "study/upstream-measurements-v1")
        self.assertNotIn("sha", body)
        raw = base64.b64decode(body["content"])
        self.assertNotIn(b"PRIVATE", raw)
        snapshot = json.loads(raw)
        self.assertFalse(snapshot["include_in_measured_repetitions"])
        self.assertEqual(snapshot["style"], "Third-Party")
        times = snapshot["timing"]
        by_api = times.pop("by_api")
        self.assertEqual(times, dict(created_to_start_s=2, run_s=48, before_job_s=2, job_s=41, after_job_s=5))
        self.assertEqual(set(by_api), {"26", "29"})
        for level, assembly, gap, window, implementation in [("26", 12, 4, 11, 29), ("29", 13, 3, 13, 31)]:
            row = by_api[level]
            self.assertEqual((row["assembly_s"], row["handoff_s"], row["window_s"], row["implementation_s"]),
                             (assembly, gap, window, implementation))
            self.assertEqual(row["pre_s"] + window + row["post_s"], times["run_s"])
            self.assertEqual(row["within_job_pre_s"] + window + row["within_job_post_s"], row["invocation_job_s"])

    def test_aegis_firebase(self):
        self.run.update(display_title="Upstream / aegis / R2 / Firebase")
        self.jobs = [job(4, 41, "Aegis / build", "Build"), job(5, 11, "Aegis / test", "Build instrumentation APKs"),
                     job(14, 31, "Firebase (31)", "Tests")]
        result = archive.collect("17")["timing"]
        self.assertEqual(result["job_s"], 37)
        row = result["by_api"]["31"]
        self.assertEqual(row["window_s"], 15)
        self.assertEqual(row["handoff_s"], 3)
        self.assertEqual(row["implementation_s"], 24)

    def test_local_routes(self):
        for project, filename in (("migration", "MigrationCodelab"), ("aegis", "Aegis")):
            for style in ("Community", "Custom", "GMD"):
                self.run.update(display_title=f"Upstream / {project} / R3 / {style}",
                                path=f".github/workflows/{filename}-{style}.yml")
                self.jobs = []
                for level in ([26, 29] if project == "migration" else [31]):
                    name = f"test ({level})" if project == "migration" else "test"
                    step = "Run instrumentation tests" if project == "migration" else "Tests"
                    item = job(level, 48, name, step)
                    item["steps"].insert(0, dict(name="Enable KVM group perms", started_at=ts(level),
                                                 completed_at=ts(level+1), conclusion="success"))
                    self.jobs.append(item)
                times = archive.collect("17")["timing"]["by_api"]
                if project == "migration":
                    self.assertEqual(times["26"]["window_s"], 20)
                    self.assertEqual(times["29"]["kvm_to_invocation_end_s"], 18)
                    self.assertIsNone(times["29"]["implementation_s"])
                else:
                    self.assertEqual(times["31"]["implementation_s"], 16)

    def test_failure_preserved(self):
        self.run.update(display_title="Upstream / aegis / R3 / GMD", conclusion="failure",
                        path=".github/workflows/Aegis-GMD.yml")
        self.jobs = [job(7, 15, "test", "Enable KVM group perms", "failure")]
        result = archive.collect("17")
        self.assertEqual(result["run"]["conclusion"], "failure")
        self.assertIsNone(result["timing"]["by_api"]["31"]["window_s"])
        self.assertIsNone(result["timing"]["by_api"]["31"]["handoff_s"])

    def test_reject_wrong_source(self):
        for update in (dict(id=99), dict(head_branch="other"), dict(head_repository={"id": 1}),
                       dict(actor={"id": 5}), dict(event="push"), dict(display_title="Upstream / aegis / check / Firebase"),
                       dict(display_title="JSS / migration / R1 / Firebase"),
                       dict(display_title="Upstream / migration / R1 / Community"),
                       dict(path=".github/workflows/other.yml"), dict(run_attempt=2), dict(status="queued")):
            with self.subTest(update=update), patch.dict(self.run, update), self.assertRaises(ValueError):
                archive.archive("17")
        with self.assertRaises(ValueError):
            archive.archive("../17")
        with self.assertRaises(ValueError):
            self.item["workflow_run"]["id"] = 11
            archive.archive("17")
        with self.assertRaises(ValueError):
            self.jobs[0]["run_attempt"] = 2
            archive.archive("17")
        self.assertFalse(self.writes)
