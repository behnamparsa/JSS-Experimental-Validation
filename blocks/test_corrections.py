"""Correction runs are visible but cannot replace primary observations."""
import json
import unittest
from unittest.mock import patch
import archive_block as recorder
import admission
from test_admission import HEADER, PLAN, REG, run
from test_retain import sample

KEY = "amazefilemanager"
CELL = (KEY, "R1", "GMD")
FIX = "amazefilemanager / R1-fix1-12 / GMD"
ORIGINAL = HEADER + "5,amazefilemanager,R1,GMD,12,failure,false\n"


class CorrectionTests(unittest.TestCase):
    def test_distinct_non_primary(self):
        self.assertIsNone(admission.study_slot(FIX))
        self.assertEqual(admission.correction_slot(FIX), (CELL, "12", 1))
        for bad in ("R1", "R1-fix0-12", "R1-fix1-012", "R1-fix1-x", "R4-fix1-12"):
            self.assertIsNone(admission.correction_slot(FIX.replace("R1-fix1-12", bad)))

    def test_inventory(self):
        primary = run(CELL, 12)
        fix = dict(run(CELL, 17), display_title=FIX, conclusion="success")
        before = admission.next_runs(PLAN, ORIGINAL, REG, [primary])
        self.assertEqual(before, admission.next_runs(PLAN, ORIGINAL, REG, [fix, primary]))
        pending = admission.next_runs(PLAN, ORIGINAL, REG, [dict(fix, status="pending"), primary])
        self.assertEqual(pending["wait_for"], ["17"])
        self.assertEqual(pending["candidates"], [])
        for extra in (dict(fix, id=18), dict(fix, display_title=FIX.replace("-12", "-99")),
                      dict(fix, actor={"id":1}), dict(fix, head_branch="other")):
            with self.assertRaises(ValueError):
                admission.next_runs(PLAN, ORIGINAL, REG, [extra, fix, primary])

    def fixture(self, passed=True, wrong_source=False):
        dispatch, jobs, artifacts, _, slot, style = sample("GMD")
        p = PLAN[KEY]
        repo=dict(id=1520753923, full_name=recorder.REPOSITORY)
        dispatch.update(path=".github/workflows/AmazeFileManager-GMD.yml", display_title=FIX,
                        actor={"id":66279475}, repository=repo, head_repository=repo)
        artifacts[0]["name"]="block-amazefilemanager-R1-GMD-17"
        if not passed:
            dispatch["conclusion"]="failure"
        source = dict(include_in_measured_repetitions=False,run=dict(id=12,path=dispatch["path"]),
                      project=KEY,style=style,repetition=slot,source_commit="bad" if wrong_source else p["commit"])
        def read(path, ref):
            return json.dumps(PLAN if path=="blocks/plan.json" else source)
        def rest(method, path):
            if "jobs?" in path:
                return dict(total_count=len(jobs), jobs=jobs)
            if "artifacts?" in path:
                return dict(total_count=len(artifacts), artifacts=artifacts)
            return dispatch
        with patch.object(recorder, "rest", rest), patch.object(recorder, "read_text", read):
            return recorder.collect("17")

    def test_archive(self):
        for passed in (True, False):
            data=self.fixture(passed)
            idx,audit,row,telemetry=data
            self.assertIsNone(row)
            self.assertIsNone(telemetry)
            self.assertEqual(audit["verification_passed"],passed)
            self.assertFalse(audit["include_in_measured_repetitions"])
            self.assertEqual(audit["original_run_id"],"12")
            self.assertEqual(idx["audit_file"],"data/blocks/corrections/amazefilemanager/17.json")
            if passed:
                self.assertFalse(audit["telemetry"]["include_in_measured_repetitions"])
                self.assertGreater(audit["telemetry"]["instrumentation"]["by_api"]["28"]["window_s"],0)
            else:
                self.assertNotIn("telemetry",audit)
            paths=[]
            def rest(method,path,data=None,expected=None):
                if path=="git/ref/heads/main":return {"object":{"sha":"parent"}}
                if path=="git/commits/parent":return {"tree":{"sha":"tree"}}
                if path=="git/trees":paths.extend(x["path"] for x in data["tree"])
                if method=="PATCH":return {"object":{"sha":"new"}}
                return {"sha":"new"}
            with patch.object(recorder,"rest",rest),patch.object(recorder,"read_text",return_value=None):
                self.assertTrue(recorder.publish(data))
            self.assertEqual(paths,[idx["audit_file"]])

    def test_different_source_rejected(self):
        with self.assertRaises(ValueError):
            self.fixture(wrong_source=True)
