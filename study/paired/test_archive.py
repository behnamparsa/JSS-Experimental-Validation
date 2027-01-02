"""Offline checks for the owner-only, create-only recorder."""
import base64
import json
import unittest
from unittest.mock import patch

import archive


def ts(seconds):
    return f"2027-01-01T00:00:{seconds:02}Z"


def job(start, end, name, result="success"):
    return dict(id=start, run_id=17, run_attempt=1, head_sha="a"*40,
                name="example", status="completed", conclusion=result,
                created_at=ts(start-1), started_at=ts(start), completed_at=ts(end),
                steps=[dict(name=name, conclusion=result, started_at=ts(start+1),
                            completed_at=ts(end-1), details_url="PRIVATE")])


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        repo = dict(id=1520753923, full_name=archive.REPO)
        self.run = dict(id=17, name="JSS paired study", display_title="JSS / migration / R1 / Firebase",
                        repository=repo, head_repository=repo, actor=dict(id=66279475, login="PRIVATE"),
                        run_attempt=1, event="workflow_dispatch", head_branch="main", path=archive.WORKFLOW,
                        head_sha="a"*40, status="completed", conclusion="success",
                        created_at=ts(0), run_started_at=ts(2), updated_at=ts(50), logs_url="PRIVATE")
        self.jobs = [job(4, 7, "Check slot"), job(8, 10, "Build"), job(11, 25, "Build instrumentation APKs"),
                     job(29, 42, "Run instrumentation tests"), job(43, 49, "Run instrumentation tests", "skipped")]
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

    def test_create_and_redact(self):
        archive.archive("17")
        (path, body), = self.writes
        self.assertEqual(path, "contents/data/extension/migration-v1/telemetry/17.json")
        self.assertEqual(body["branch"], "study/paired-measurements-v1")
        self.assertNotIn("sha", body)
        raw = base64.b64decode(body["content"])
        self.assertNotIn(b"PRIVATE", raw)
        snapshot = json.loads(raw)
        self.assertFalse(snapshot["include_in_measured_repetitions"])
        self.assertEqual(snapshot["style"], "Third-Party")
        self.assertEqual(snapshot["timing"], dict(created_to_start_s=2, run_s=48, before_job_s=2,
                                                 job_s=38, after_job_s=8, pre_s=28, window_s=11,
                                                 post_s=9, implementation_s=29, assembly_s=12, handoff_s=4))

    def test_failure_preserved(self):
        self.run.update(display_title="JSS / aegis / R3 / GMD", conclusion="failure")
        self.jobs = [job(7, 15, "Enable KVM for the emulator", "failure")]
        result = archive.collect("17")
        self.assertEqual(result["run"]["conclusion"], "failure")
        self.assertIsNone(result["timing"]["window_s"])
        self.assertIsNone(result["timing"]["handoff_s"])

    def test_reject_wrong_source(self):
        for update in (dict(id=99), dict(head_branch="other"), dict(head_repository={"id": 1}),
                       dict(actor={"id": 5}), dict(event="push"), dict(display_title="JSS / aegis / check / Firebase"),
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
