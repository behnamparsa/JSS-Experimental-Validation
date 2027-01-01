"""Exercise the evidence reader without GitHub, Google Cloud, APKs or credentials."""
import io
import json
import sys
from pathlib import Path
import unittest
import warnings
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_evidence as ev

SHA = "a" * 40
PATH = "results/andbible/v1/R1/123-1"
RID = "123"
LOCAL = "evidence/cases.json"


def artifact(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for key, value in files.items():
            z.writestr(key, json.dumps(value) if isinstance(value, dict) else value)
    return data.getvalue()


def reports(style):
    cases = [dict(id=key, status="passed") for key in ev.EXPECTED]
    cases.append(dict(id=ev.SKIP, status="skipped"))
    report = dict(workload_match=True, cases=cases, counts=dict(passed=20, skipped=1), missing=[])
    if style == "Firebase":
        build = dict(source="AndBible/and-bible", source_sha=ev.SOURCE, controller=ev.REPOSITORY,
                     controller_sha=SHA, run_id=RID, slot="R1", phase="study", attempt="1",
                     image="20261220.41.1", cache_hit="miss", variant="standardGoogleplayDebug",
                     device=ev.DEVICE.copy(), sha256={"app.apk": "c"*64, "test.apk": "d"*64},
                     results_dir=PATH)
        report.update(matrix_id="matrix-abc", execution_id="matrix-abc_execution-1",
                      github_run_id=RID, slot="R1", device=ev.DEVICE.copy(), results_dir=PATH,
                      state="FINISHED", execution_count=1, execution_state="FINISHED",
                      outcome="SUCCESS", cli_exit_code=0, aggregate_success=True, review="matched",
                      cli_20_passed_1_skipped=True, extra=[])
        return {"build.json": build, "firebase.json": report}
    report.update(verdict="passed", extra_or_repeated=[], skipped=[ev.SKIP], issues=[])
    files = {LOCAL: report}
    props = dict(stage="study", slot="R1", style=style, source="AndBible/and-bible",
                 source_sha=ev.SOURCE, workflow_repository=ev.REPOSITORY, workflow_sha=SHA,
                 run_url=f"https://github.com/{ev.REPOSITORY}/actions/runs/{RID}",
                 attempt="1", api_level="31", runner_image="ubuntu26 20261220.41.1",
                 cache_hit="true", cache_policy="isolated Gradle cache per style",
                 gradle_task="connectedStandardGooglePlayDebugAndroidTest")
    if style == "Community":
        props.update(abi="x86_64")
    else:
        props.update(requested_abi="x86_64", system_image_source="aosp", device_profile="Pixel 3")
    if style == "GMD":
        props.update(gradle_task=":app:emulatorStandardGoogleplayDebugAndroidTest")
        files["evidence/gmd-configured.txt"] = (
            "AndBible GMD: Pixel 3, API 31, aosp, require64Bit=true, animationsDisabled=true")
    if style == "Custom":
        files["evidence/device.txt"] = ("api_level=31\nabi=x86_64\ndevice_profile=pixel_3\n"
                                        "image=system-images;android-31;default;x86_64\n")
    files["evidence/run.txt"] = "".join(f"{k}={v}\n" for k, v in props.items())
    return files


def check(style, files):
    return ev.review(artifact(files) if isinstance(files, dict) else files,
                     style=style, slot="R1", run_id=int(RID), workflow_sha=SHA, source_sha=ev.SOURCE)


class EvidenceTests(unittest.TestCase):
    def test_all_styles(self):
        for style in ("Community", "GMD", "Custom", "Firebase"):
            result = check(style, reports(style))
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"], {"passed": 20, "skipped": 1})
            self.assertEqual(result["cache_hit"], "miss" if style == "Firebase" else "true")

    def test_aggregate_success_preserves_unknown(self):
        files = reports("Firebase")
        report = files["firebase.json"]
        for row in report["cases"][:-1]:
            row["status"] = "unknown"
        report["cases"][-1]["id"] = ev.SKIP.removesuffix("null")
        report["counts"] = {"unknown": 20, "skipped": 1}
        result = check("Firebase", files)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["verdict"], "aggregate_passed")
        self.assertEqual(result["counts"]["unknown"], 20)
        report["cli_20_passed_1_skipped"] = False
        self.assertFalse(check("Firebase", files)["ok"])

    def test_failed_case_is_kept(self):
        files = reports("Community")
        report = files[LOCAL]
        report["cases"][0]["status"] = "failed"
        report.update(verdict="failed", counts=dict(passed=19, failed=1, skipped=1))
        result = check("Community", files)
        self.assertFalse(result["ok"])
        self.assertEqual(result["verdict"], "failed")
        self.assertEqual(result["counts"]["failed"], 1)

    def test_no_silent_substitution(self):
        for method in ("unexpected_sensitive_string", ev.SKIP, list(ev.EXPECTED)[8]):
            files = reports("Custom")
            files[LOCAL]["cases"][0]["id"] = method
            result = check("Custom", files)
            self.assertFalse(result["ok"])
            self.assertFalse(result["workload_match"])
            self.assertNotIn("sensitive_string", json.dumps(result))

    def test_provenance_and_device(self):
        for style, name, before, after in [
            ("GMD", "evidence/run.txt", SHA, "b"*40),
            ("Community", "evidence/run.txt", "slot=R1", "slot=R2"),
            ("Community", "evidence/run.txt", "stage=study", "stage=feasibility"),
            ("Custom", "evidence/run.txt", "true", "yes"),
            ("Custom", "evidence/device.txt", "31", "30"),
            ("GMD", "evidence/gmd-configured.txt", "true", "false"),
        ]:
            files = reports(style)
            files[name] = files[name].replace(before, after)
            self.assertFalse(check(style, files)["ok"])

    def test_firebase_mismatch_stops_but_keeps_matrix(self):
        for key, value in [("github_run_id", "456"), ("device", {}), ("outcome", "FAILURE"),
                           ("execution_count", 2), ("execution_count", True), ("cli_exit_code", 1),
                           ("slot", "R2"), ("execution_id", "matrix-other_execution-1")]:
            files = reports("Firebase")
            files["firebase.json"][key] = value
            result = check("Firebase", files)
            self.assertFalse(result["ok"])
            self.assertEqual(result["matrix_id"], "matrix-abc")
        files = reports("Firebase")
        files["build.json"]["sha256"]["test.apk"] = "invalid"
        self.assertFalse(check("Firebase", files)["ok"])

    def test_malformed_or_ambiguous(self):
        for raw in (b"bad", {}, {LOCAL: b"{}"}):
            self.assertFalse(check("Community", raw)["ok"])
        for body in ("x"*(ev.MAX_FILE + 1), '{"issues":[],"issues":[]}', '["secret"]'):
            files = reports("GMD")
            files[LOCAL] = body
            result = check("GMD", files)
            self.assertFalse(result["ok"])
            self.assertNotIn("secret", json.dumps(result))
        data = io.BytesIO(artifact(reports("Community")))
        with zipfile.ZipFile(data, "a") as z, warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            z.writestr(LOCAL, "{}")
        self.assertFalse(check("Community", data.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
