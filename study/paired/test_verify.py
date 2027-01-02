"""Offline regression tests for the paired-study Android report verifier."""
from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from verify import expected, main, verify


class TestVerify(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "androidTest-results"
        self.xml = self.directory / "connected" / "debug" / "TEST-emulator.xml"
        self.output = self.root / "evidence" / "cases.json"
        self.xml.parent.mkdir(parents=True)
        self.ids = sorted(expected("migration"))

    def write(self, keys, path=None, outcome=None, **summary):
        suite = ET.Element("testsuite", tests=str(len(keys)), **summary)
        for i, key in enumerate(keys):
            cls, method = key.split("#")
            case = ET.SubElement(suite, "testcase", classname=cls, name=method, time="0.125")
            if i == 0 and outcome:
                ET.SubElement(case, outcome)
        ET.ElementTree(suite).write(path or self.xml)

    def run_cli(self, code, project="migration"):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main([project, str(self.directory), str(self.output)]), code)
        return json.loads(self.output.read_text())

    def test_matched_both_projects_split_reports(self):
        for project, size, anchor in (
            ("migration", 13, "com.google.samples.apps.sunflower.GardenActivityTest#clickAddPlant_OpensPlantList"),
            ("aegis", 23, "com.beemdevelopment.aegis.OverallTest#testOverall"),
        ):
            with self.subTest(project=project):
                refs = expected(project)
                self.assertIsInstance(refs, Counter)
                self.assertEqual(len(refs), size)
                self.assertEqual(set(refs.values()), {1})
                self.assertIn(anchor, refs)
                keys = sorted(refs)
                self.write(keys[:3], xmlns="urn:junit")
                self.write(keys[3:], path=self.directory / "other.xml")
                result = self.run_cli(0, project)
                self.assertTrue(result["workload_match"])
                self.assertEqual(result["verdict"], "passed")
                self.assertEqual(result["counts"], {"passed": size})
                self.assertEqual(result["cases"][0]["reported_seconds"], 0.125)

    def test_same_count_wrong_method(self):
        other = "unexpected.Class#wrong"
        self.write([other] + self.ids[1:])
        result = self.run_cli(2)
        self.assertFalse(result["workload_match"])
        self.assertEqual(result["missing"], self.ids[:1])
        self.assertEqual(result["extra_or_repeated"], [other])

    def test_repeated_method(self):
        self.write(self.ids + self.ids[:1])
        result = self.run_cli(2)
        self.assertEqual(result["extra_or_repeated"], self.ids[:1])
        self.assertEqual(result["counts"], {"passed": 14})

    def test_matching_failure_preserves_case(self):
        for outcome, status in (("failure", "failed"), ("error", "error")):
            with self.subTest(outcome=outcome):
                self.write(self.ids, outcome=outcome)
                result = self.run_cli(1)
                self.assertTrue(result["workload_match"])
                self.assertEqual(result["verdict"], "failed")
                self.assertEqual(result["cases"][0]["status"], status)

    def test_skip_is_not_an_execution(self):
        self.write(self.ids, outcome="skipped")
        result = self.run_cli(2)
        self.assertEqual(result["skipped"], self.ids[:1])
        self.assertEqual(result["missing"], self.ids[:1])
        self.assertEqual(result["counts"], {"skipped": 1, "passed": 12})

    def test_empty_or_absent_directory(self):
        self.assertTrue(self.run_cli(2)["issues"])
        self.assertFalse(verify("aegis", self.root / "absent")["workload_match"])

    def test_bad_sibling_report_preserves_valid_records(self):
        self.write(self.ids)
        for bad in ("<bad", "<testsuite/>", "<!DOCTYPE doc><testsuite/>"):
            (self.directory / "bad.xml").write_text(bad)
            result = self.run_cli(2)
            self.assertEqual(result["counts"], {"passed": 13})
            self.assertFalse(result["workload_match"])

    def test_unknown_status_or_inconsistent_summary(self):
        self.write(self.ids, outcome="unexpected")
        self.assertEqual(self.run_cli(2)["counts"]["unknown"], 1)
        self.write(self.ids, failures="1")
        self.assertTrue(self.run_cli(2)["issues"])


if __name__ == "__main__":
    unittest.main()
