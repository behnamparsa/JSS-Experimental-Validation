"""Offline APK, preflight and evidence tests. No cloud commands or network calls."""
import contextlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import firebase as fb
from package_apks import PLAN, REPO, package


class FirebaseTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(contextlib.chdir(tmp))
        self.stdout = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.env = self.enterContext(patch.dict(os.environ, dict(
            PROJECT="test-project", NUMBER="123456", BUCKET="jss-ftl-123456-andbible-v1",
            GITHUB_RUN_ID="420", GITHUB_RUN_ATTEMPT="1", SLOT="R1", GITHUB_SHA="a"*40,
            GITHUB_REPOSITORY=REPO, GITHUB_STEP_SUMMARY=tmp+"/summary", RUNNER_TEMP=tmp,
            TEST_RC="0", ImageVersion="20261220.41.1"), clear=True))
        self.model = dict(id="MediumPhone.arm", form="VIRTUAL", supportedVersionIds=["26", "29", "31"],
                          supportedAbis=["arm64-v8a"])
        self.enterContext(patch.object(fb.subprocess, "check_output", side_effect=self.describe))
        self.enterContext(patch.object(fb, "fetch", side_effect=self.fetch))
        self.enterContext(patch.object(fb.time, "sleep"))
        self.configure("migration", "26")

    def configure(self, project, api):
        path = f"results/{project}/upstream-v1/api-{api}/R1/420-1"
        self.env.update(PROJECT_KEY=project, API_LEVEL=api, UPSTREAM=PLAN[project]["source"],
                        REVISION=PLAN[project]["revision"], ROOT="MigrationCodelab" if project == "migration" else ".",
                        RESULTS_DIR=path)
        self.rows = [dict(testCaseReference=dict(zip(("className", "name"), k.split("#"))))
                     for k in fb.reference_cases(project)]
        Path("ftl.log").write_text(f"matrix-abc\n{len(self.rows)} test cases passed\n")
        self.execution = dict(id="matrix-abc_execution-x", state="FINISHED", environment=dict(androidDevice=fb.device()),
                              toolResultsStep=dict(historyId="1", executionId="2", stepId="3"))
        self.matrix = dict(testMatrixId="matrix-abc", projectId=self.env["PROJECT"], state="FINISHED",
                           outcomeSummary="SUCCESS", testSpecification={"androidInstrumentationTest": {}},
                           testExecutions=[self.execution], resultStorage=dict(googleCloudStorage=dict(
                               gcsPath="gs://" + self.env["BUCKET"] + "/" + path)))

    def describe(self, args, **kwargs):
        self.assertEqual(args[:7], ["gcloud", "firebase", "test", "android", "models", "describe", "MediumPhone.arm"])
        return json.dumps(self.model)

    def fetch(self, host, path):
        if host == "storage.googleapis.com":
            return dict(projectNumber="123456", iamConfiguration=dict(publicAccessPrevention="enforced"))
        if host == "testing.googleapis.com":
            return self.matrix
        if "histories?" in path:
            return {}
        if "testCases" in path:
            return dict(testCases=self.rows[6:]) if "?" in path else dict(testCases=self.rows[:6], nextPageToken="q")
        self.fail("Unexpected request")

    def build(self, abi="arm64-v8a"):
        root = Path(self.env["ROOT"]) / "app/build/outputs/apk"
        for name in ("debug/app-debug.apk", "androidTest/debug/app-debug-androidTest.apk"):
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("AndroidManifest.xml", name)
                z.writestr(f"lib/{abi}/libtest.so", b"test")
        package()
        Path("ftl-apks").rename("pair")

    def report(self):
        return json.loads(Path("evidence/firebase.json").read_text())

    def test_preflight_without_apks_or_submission(self):
        self.env["SLOT"] = "check"
        fb.check()
        self.assertFalse(Path("evidence").exists())
        self.model["supportedVersionIds"] = ["29", "31"]
        with self.assertRaisesRegex(ValueError, "unavailable"):
            fb.check()
        self.assertIn('supportedVersionIds ["29", "31"]', self.stdout.getvalue())

    def test_package_and_trusted_check(self):
        self.build()
        fb.check()
        result = json.loads(Path("evidence/build.json").read_text())
        self.assertEqual(result["api_level"], "26")
        self.assertEqual(result["cache_hit"], "unreported")
        self.assertEqual(result["series"], "upstream-v1")
        Path("pair/test.apk").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            fb.check()

    def test_other_api_pair_rejected(self):
        self.build()
        self.configure("migration", "29")
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            fb.check()

    def test_wrong_architecture_rejected(self):
        self.configure("aegis", "31")
        self.build("x86_64")
        with self.assertRaisesRegex(ValueError, "ARM64"):
            fb.check()

    def test_old_slot_and_wrong_source_rejected(self):
        self.env["RESULTS_DIR"] = "results/migration/v1/R1/420-1"
        with self.assertRaisesRegex(ValueError, "path"):
            fb.check()
        self.env["REVISION"] = "b"*40
        with self.assertRaisesRegex(ValueError, "source revision"):
            package()

    def test_matrix_each_api_retains_unknowns(self):
        for project, api, n in (("migration", "26", 13), ("migration", "29", 13), ("aegis", "31", 23)):
            with self.subTest(api=api):
                self.configure(project, api)
                fb.review()
                data = self.report()
                self.assertEqual(data["counts"], {"unknown": n})
                self.assertEqual(data["device"]["androidVersionId"], api)
                self.assertEqual(data["review"], "matched")
                self.assertFalse(data["include_in_measured_repetitions"])

    def test_swapped_or_multiple_devices_rejected(self):
        self.execution["environment"]["androidDevice"]["androidVersionId"] = "29"
        with self.assertRaisesRegex(ValueError, "Unexpected device"):
            fb.review()
        self.matrix["testExecutions"] *= 2
        with self.assertRaisesRegex(ValueError, "execution count"):
            fb.review()

    def test_duplicate_tests_fail_at_equal_count(self):
        self.rows[0] = self.rows[1]
        with self.assertRaises(ValueError):
            fb.review()
        self.assertFalse(self.report()["workload_match"])

    def test_matrix_failure_preserved(self):
        self.env["TEST_RC"] = "10"
        self.matrix["outcomeSummary"] = "FAILURE"
        self.rows[0]["status"] = "FAILED"
        with self.assertRaises(ValueError):
            fb.review()
        self.assertEqual(self.report()["counts"], {"failed": 1, "unknown": 12})
        self.assertTrue(self.report()["workload_match"])
        self.assertFalse(self.report()["aggregate_success"])

    def test_unknown_outcome_requires_aggregate(self):
        Path("ftl.log").write_text("matrix-abc\n")
        with self.assertRaises(ValueError):
            fb.review()
        self.assertFalse(self.report()["aggregate_success"])


if __name__ == "__main__":
    unittest.main()
