"""Construct in-memory study fixtures, never contact GitHub or Test Lab."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
import zipfile

from archive import WORKFLOW, REPO
from slots import resolve
from verify import expected, verify
from review import device, review


class ReviewTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)

    def archive(self, key, name, files):
        path = self.path / (key + ".zip")
        with zipfile.ZipFile(path, "w") as z:
            for f, data in files.items():
                z.writestr(f, json.dumps(data) if isinstance(data, dict) else data)
        raw = path.read_bytes()
        records = self.snapshot["artifacts"]
        records.append(dict(id=100 + len(records), name=name, size_in_bytes=len(raw),
                            digest="sha256:" + sha256(raw).hexdigest()))

    def prepare(self, cloud=False):
        style = "Firebase" if cloud else "Community"
        cfg = resolve(f"migration / R1 / {style}")
        run = dict(id=17, head_sha="a"*40, path=WORKFLOW, run_attempt=1, status="completed", head_branch="main",
                   conclusion="success", display_title=f"JSS / migration / R1 / {style}", event="workflow_dispatch")
        self.snapshot = dict(run=run, jobs=[], artifacts=[], project="migration", repetition="R1",
                             style="Third-Party" if cloud else style)
        instrument = ["Prepare upstream instrumentation", "Reject stale test outputs",
                      "Archive instrumentation context and reports"]
        jobs = {"Check slot": ["Check plan, duplicate slots and prerequisites"],
                "Build and lint MigrationCodelab": ["Prepare upstream build", "Build project", "Save build environment"],
                "Instrumentation": instrument}
        if cloud:
            instrument.extend(["Build instrumentation APKs", "Record APK provenance", "Transfer the APK pair"])
            jobs["Firebase Test Lab"] = ["Run instrumentation tests", "Reserve this repetition once",
                                         "Check matrix identity, case IDs and aggregate outcome",
                                         "Save redacted build and matrix evidence"]
        else:
            instrument.extend(["Enable KVM for the emulator", "Check exact method IDs and JUnit verdict",
                               "Run instrumentation tests"])
        for name, steps in jobs.items():
            self.snapshot["jobs"].append(dict(name=name, run_id=17, run_attempt=1, head_sha="a"*40,
                status="completed", conclusion="success",
                steps=[dict(name=s, status="completed", conclusion="success") for s in steps]))
        common = dict(cfg, workflow_sha="a"*40, run_id="17", attempt="1", runner_image="20261220.41.1")
        self.archive("build", "build-context-17", {"build.json": dict(common, role="build", cache_hit="miss")})
        self.context = dict(common, role="instrumentation", cache_hit="true")

    def local(self, failure=False, altered=False, unexpected=False):
        self.prepare()
        root = ET.Element("testsuite")
        for i, method in enumerate(expected("migration")):
            cls, name = method.split("#")
            case = ET.SubElement(root, "testcase", classname=cls, name="PRIVATE" if unexpected and not i else name)
            if failure and not i:
                ET.SubElement(case, "failure").text = "PRIVATE"
        xml = ET.tostring(root)
        (self.path / "raw.xml").write_bytes(xml)
        report = verify("migration", self.path)
        if altered:
            report["cases"][0]["status"] = "unknown"
        self.archive("test", "migration-Community-R1-17", {
            "evidence/instrumentation.json": self.context, "evidence/cases.json": report,
            "evidence/api.txt": "29\n", "evidence/abi.txt": "x86\n", "source/results/TEST-debug.xml": xml,
            "logcat.txt": "PRIVATE"})

    def test_matched_xml_and_wrong_pin(self):
        self.local()
        result = review(self.snapshot, self.path)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["xml_match"])
        self.assertEqual(result["counts"], {"passed": 13})
        self.assertEqual(result["test_cache_hit"], "true")
        self.assertEqual(result["build_cache_hit"], "miss")
        self.assertFalse(review(self.snapshot, self.path, "b"*40)["ok"])

    def test_absent_invocation(self):
        self.local()
        self.snapshot["jobs"][-1]["steps"][-1]["conclusion"] = "skipped"
        result = review(self.snapshot, self.path)
        self.assertEqual(result["invocation"], "missing")
        self.assertFalse(result["ok"])

    def test_failure_preserved(self):
        self.local(failure=True)
        self.snapshot["run"]["conclusion"] = "failure"
        self.snapshot["jobs"][-1]["steps"][-1]["conclusion"] = "failure"
        result = review(self.snapshot, self.path)
        self.assertFalse(result["ok"])
        self.assertTrue(result["workload_match"])
        self.assertEqual(result["verdict"], "failed")
        self.assertEqual(result["counts"], {"passed": 12, "failed": 1})
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_unexpected_method_redacted(self):
        self.local(unexpected=True)
        result = review(self.snapshot, self.path)
        self.assertFalse(result["workload_match"])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_disagreeing_xml(self):
        self.local(altered=True)
        result = review(self.snapshot, self.path)
        self.assertFalse(result["xml_match"])
        self.assertFalse(result["ok"])

    def test_bad_digest_and_no_test_artifact(self):
        self.local()
        self.snapshot["artifacts"][0]["digest"] = "sha256:" + "0"*64
        (self.path / "test.zip").unlink()
        result = review(self.snapshot, self.path)
        self.assertFalse(result["ok"])
        self.assertFalse(result["artifacts"])
        self.assertEqual(result["verdict"], "unverified")

    def test_gmd_requires_config_but_never_guesses_abi(self):
        settings = (b"project=aegis\ndevice=Pixel 3a\napi_level=31\nsystem_image_source=aosp\nrequire64Bit=true\n"
                    b"animationsDisabled=true\nrunner=com.beemdevelopment.aegis.AegisTestRunner\n")
        files = {"gmd-configured.txt": settings}
        cfg, result = resolve("aegis / R1 / GMD"), {"abi": ""}
        device(files, cfg, result)
        self.assertEqual(result["abi"], "")
        files["managed-images.txt"] = b"abi.type = x86_64\n"
        device(files, cfg, result)
        self.assertEqual(result["abi"], "x86_64")
        files["managed-images.txt"] = b"abi.type=x86\n"
        with self.assertRaises(ValueError):
            device(files, cfg, result)

    def test_custom_device(self):
        data = b"api_level=29\nabi=x86\ndevice_profile=default\nimage=system-images;android-29;default;x86\n"
        result = {}
        device({"device.txt": data}, resolve("migration / R1 / Custom"), result)
        self.assertEqual(result["abi"], "x86")
        with self.assertRaises(ValueError):
            device({"device.txt": data}, resolve("aegis / R1 / Custom"), result)

    def test_cloud_aggregate_keeps_unknowns(self):
        self.prepare(cloud=True)
        self.archive("test", "migration-Firebase-R1-17", {"instrumentation.json": self.context})
        common = dict(device=dict(androidModelId="MediumPhone.arm", androidVersionId="29", locale="en",
                                  orientation="portrait"), slot="R1", results_dir="results/migration/v1/R1/17-1")
        build = dict(common, controller=REPO, controller_sha="a"*40, source=self.context["source"],
                     source_sha=self.context["revision"], variant="debug", image=self.context["runner_image"],
                     run_id="17", attempt="1", phase="study", cache_hit="true",
                     sha256={"app.apk": "a"*64, "test.apk": "b"*64})
        report = dict(common, matrix_id="matrix-abc", execution_id="matrix-abc_execution-def",
                      project_key="migration", github_run_id="17", execution_count=1, execution_state="FINISHED",
                      state="FINISHED", outcome="SUCCESS", review="matched", cli_exit_code=0,
                      cli_pass_total_matches=True, workload_match=True, counts={"unknown": 13}, aggregate_success=True,
                      cases=[dict(id=k, status="unknown") for k in expected("migration")], private="PRIVATE")
        self.archive("cloud", "migration-matrix-R1-17", {"build.json": build, "firebase.json": report})
        result = review(self.snapshot, self.path)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verdict"], "aggregate_passed")
        self.assertEqual(result["counts"], {"unknown": 13})
        self.assertNotIn("PRIVATE", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
