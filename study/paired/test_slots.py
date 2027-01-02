import importlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from slots import PROJECTS, resolve, validate
from verify import expected


class SlotTests(unittest.TestCase):
    def test_configurations(self):
        refs = json.loads(Path(__file__).with_name("expected.json").read_text())
        for project, config in PROJECTS.items():
            self.assertEqual(refs[project]["source_sha"], config["revision"])
            self.assertEqual(list(config["rounds"]), ["R1", "R2", "R3"])
            for slot, styles in config["rounds"].items():
                self.assertCountEqual(styles, ["Firebase", "GMD", "Community", "Custom"])
                for style in styles:
                    resolved = resolve(f"{project} / {slot} / {style}")
                    self.assertEqual(resolved["revision"], config["revision"])
            for invalid in ("check / Custom", "R4 / GMD", "R3 / unlisted"):
                with self.assertRaises(ValueError):
                    resolve(f"{project} / {invalid}")

    def test_slot_guard(self):
        previous = dict(id=1, display_title="JSS / migration / R1 / GMD", actor=dict(id=66279475),
                        head_branch="main", head_sha="abc", event="workflow_dispatch",
                        run_attempt=1, conclusion="success")
        cfg = resolve("migration / R2 / GMD")
        validate(cfg, [previous], 2, "abc")
        for changes in (dict(conclusion="failure"), dict(run_attempt=2),
                        dict(head_sha="def"), dict(display_title="JSS / migration / R2 / GMD")):
            with self.assertRaises(ValueError):
                validate(cfg, [{**previous, **changes}], 2, "abc")
        with self.assertRaises(ValueError):
            validate(resolve("aegis / R1 / Firebase"), [], 3, "abc")

    def test_only_reviewed_pretest_failure(self):
        from slots import INITIAL, CONFIG_FAILURE
        bad = dict(id=CONFIG_FAILURE, display_title="JSS / aegis / R1 / GMD", actor=dict(id=66279475),
                   head_branch="main", head_sha=INITIAL, event="workflow_dispatch",
                   run_attempt=1, conclusion="failure")
        cfg = resolve("aegis / R1 / GMD")
        validate(cfg, [bad], CONFIG_FAILURE + 1, "new")
        fresh = {**bad, "id": CONFIG_FAILURE + 1, "head_sha": "new", "conclusion": "success"}
        validate(resolve("aegis / R2 / GMD"), [bad, fresh], CONFIG_FAILURE + 2, "new")
        for records in ([bad, fresh], [{**bad,"conclusion":"success"}], [{**bad,"head_sha":"other"}]):
            with self.assertRaises(ValueError):
                validate(cfg, records, CONFIG_FAILURE + 2, "new")

    def test_firebase_case_identity_and_aggregate(self):
        for key in PROJECTS:
            with TemporaryDirectory() as folder, patch.dict(os.environ, dict(
                    PROJECT_KEY=key, PROJECT="sample", NUMBER="5", BUCKET="test", RESULTS_DIR="data",
                    GITHUB_RUN_ID="17", TEST_RC="0", SLOT="R1", RUNNER_TEMP=folder,
                    GITHUB_STEP_SUMMARY=folder+"/summary")):
                import firebase
                f = importlib.reload(firebase)
                methods = expected(key)
                Path(folder, "ftl.log").write_text("matrix-abc %d test cases passed" % len(methods))
                rows = [dict(id=k, status="unknown") for k in methods]
                step = dict(historyId="h", executionId="e", stepId="s")
                matrix = dict(testMatrixId="matrix-abc", projectId="sample", state="FINISHED",
                              testSpecification=dict(androidInstrumentationTest={}), outcomeSummary="SUCCESS",
                              resultStorage=dict(googleCloudStorage=dict(gcsPath="gs://test/data/")),
                              testExecutions=[dict(id="123", state="FINISHED", toolResultsStep=step,
                                                   environment=dict(androidDevice=f.DEVICE))])
                with patch.object(f, "fetch", return_value=matrix), patch.object(f, "out", Path(folder)), \
                     patch.object(f, "cases", return_value=rows), patch.object(f.time, "sleep"):
                    f.review()
                    data = json.loads(Path(folder, "firebase.json").read_text())
                    self.assertTrue(data["workload_match"] and data["aggregate_success"])
                    self.assertEqual(data["counts"], {"unknown": len(methods)})
                    rows[0]["id"] = rows[1]["id"]
                    with self.assertRaises(ValueError):
                        f.review()
