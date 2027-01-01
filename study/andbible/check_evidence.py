"""Check the AndBible evidence ZIP without extracting files or trusting verdicts.

Only study-side scripts are imported. Never execute anything from an artifact.
The caller also checks the Actions conclusion and job/step identities.
"""
from collections import Counter
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile
import zlib
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_ftl import EXPECTED, SKIP

REPOSITORY = "behnamparsa/JSS-Experimental-Validation"
SOURCE = "f2d85453c5801d9464fcd9bad959bd3b418a1fe0"
DEVICE = dict(androidModelId="MediumPhone.arm", androidVersionId="31",
              locale="en", orientation="portrait")
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_FILE = 128 * 1024


def unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate key")
        data[key] = value
    return data


def read(z, name):
    # Android reports use multiple upload paths, Firebase uploads evidence/ alone.
    info = z.getinfo(name)
    if (info.orig_filename != name or info.file_size > MAX_FILE
            or stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
        raise ValueError("Unexpected ZIP member")
    with z.open(info) as f:
        body = f.read(MAX_FILE + 1)
    if len(body) != info.file_size:
        raise ValueError("Member size mismatch")
    text = body.decode("utf-8")
    if name.endswith(".json"):
        obj = json.loads(text, object_pairs_hook=unique)
        if not isinstance(obj, dict):
            raise ValueError("Expected JSON object")
        return obj
    return text


def matches(obj, expected):
    return all(type(obj.get(k)) is type(v) and obj[k] == v for k, v in expected.items())


def check_cache(result, hit, image, firebase=False):
    if hit in ("true", "false", "miss"):
        result["cache_hit"] = hit
    else:
        result["issues"].append("Unrecognized Gradle cache state")
    pattern = r"[0-9.]{1,32}" if firebase else r"ubuntu[0-9]+ [0-9.]{1,32}"
    if isinstance(image, str) and re.fullmatch(pattern, image):
        result["runner_image"] = image
    else:
        result["issues"].append("Missing or unexpected runner image")


def check_cases(result, report, firebase):
    rows = report.get("cases")
    if not isinstance(rows, list) or len(rows) > 64:
        raise ValueError("Expected case list")
    actual, counts, skipped = Counter(), Counter(), []
    for row in rows:
        key, status = row["id"], row["status"]
        if status not in ("passed", "failed", "error", "unknown", "skipped"):
            result["issues"].append("Unsupported case status")
            status = "unknown"
        if firebase and status == "skipped" and key == SKIP.removesuffix("null"):
            key = SKIP
        if key not in EXPECTED and key != SKIP:
            key = "unexpected"
        result["cases"].append({"id": key, "status": status})
        counts[status] += 1
        if status == "skipped":
            skipped.append(key)
        else:
            actual[key] += 1
    result["counts"] = dict(counts)
    result["workload_match"] = actual == EXPECTED and skipped == [SKIP]
    if not result["workload_match"] or report.get("workload_match") is not True:
        result["issues"].append("Case identities, multiplicities or skipped class differ")
    if not matches(report.get("counts", {}), counts) or report.get("counts") != dict(counts):
        result["issues"].append("Inconsistent case counts")
    if counts["failed"] or counts["error"]:
        result["verdict"] = "failed"
    elif result["workload_match"] and counts["passed"] == 20:
        result["verdict"] = "passed"
    elif (firebase and result["workload_match"] and result.get("matrix_outcome") == "SUCCESS"
          and report.get("cli_20_passed_1_skipped") is True and report.get("aggregate_success") is True):
        # Test Lab may omit passing statuses. Preserve unknown on individual rows.
        result["verdict"] = "aggregate_passed"
    if result["verdict"] not in ("passed", "aggregate_passed"):
        result["issues"].append("Failed or unverified test results")


def check_local(z, result, style, slot, rid, sha):
    metadata = unique(line.split("=", 1) for line in read(z, "evidence/run.txt").splitlines())
    task = (":app:emulatorStandardGoogleplayDebugAndroidTest" if style == "GMD"
            else "connectedStandardGooglePlayDebugAndroidTest")
    expected = dict(stage="study", slot=slot, style=style, source="AndBible/and-bible",
                    source_sha=SOURCE, workflow_repository=REPOSITORY, workflow_sha=sha,
                    run_url=f"https://github.com/{REPOSITORY}/actions/runs/{rid}",
                    attempt="1", api_level="31", gradle_task=task,
                    cache_policy="isolated Gradle cache per style")
    if style == "Community":
        expected["abi"] = "x86_64"
    else:
        expected.update(requested_abi="x86_64", system_image_source="aosp", device_profile="Pixel 3")
    if not matches(metadata, expected):
        result["issues"].append("AndBible identity or configuration mismatch")
    check_cache(result, metadata.get("cache_hit"), metadata.get("runner_image"))
    report = read(z, "evidence/cases.json")
    check_cases(result, report, False)
    # If a raw report is present, independently cross-check the executed IDs.
    # Case durations are from the runner, not the invocation step on GitHub.
    xml = [n for n in z.namelist() if n.startswith("app/build/outputs/androidTest-results/")
           and n.endswith(".xml")]
    if xml:
        records = []
        for name in xml:
            content = read(z, name)
            if "<!DOCTYPE" in content or "\0" in content:
                raise ValueError("Unexpected XML")
            root = ET.fromstring(content)
            for case in root.iter("testcase"):
                key = case.attrib['classname']+"#"+case.attrib['name']
                seconds = case.get("time", "")
                records.append((key, case.find("skipped") is not None,
                                float(seconds) if re.fullmatch(r"\d{1,5}(?:\.\d{1,9})?", seconds) else None))
        result["xml_match"] = (Counter(k for k, skip, _ in records if not skip) == EXPECTED and
                               [k for k, skip, _ in records if skip] == [SKIP])
        if not result["xml_match"]:
            result["issues"].append("XML workload mismatch")
        else:
            times = {k:v for k, skip, v in records if not skip}
            for case in result["cases"]:
                if case["id"] in times:
                    case["reported_seconds"] = times[case["id"]]
    if not matches(report, dict(issues=[], verdict="passed", skipped=[SKIP],
                                missing=[], extra_or_repeated=[])):
        result["issues"].append("Android verifier requires review")
    if style == "Custom":
        if read(z, "evidence/device.txt").splitlines()[:4] != [
                "api_level=31", "abi=x86_64", "device_profile=pixel_3",
                "image=system-images;android-31;default;x86_64"]:
            result["issues"].append("Unexpected Custom device")
    if style == "GMD":
        if read(z, "evidence/gmd-configured.txt").strip() != (
                "AndBible GMD: Pixel 3, API 31, aosp, require64Bit=true, animationsDisabled=true"):
            result["issues"].append("Unexpected GMD configuration")


def check_firebase(z, result, slot, rid, sha):
    report = read(z, "firebase.json")
    mid = report.get("matrix_id", "")
    if re.fullmatch(r"matrix-[a-zA-Z0-9_-]{1,64}", mid):
        result["matrix_id"] = mid
    else:
        result["issues"].append("Missing or invalid matrix ID")
    eid = report.get("execution_id", "")
    if mid and re.fullmatch(re.escape(mid) + r"_execution-[a-zA-Z0-9_-]{1,64}", eid):
        result["execution_id"] = eid
    else:
        result["issues"].append("Missing or invalid execution ID")
    if report.get("outcome") in ("SUCCESS", "FAILURE", "INCONCLUSIVE", "SKIPPED", "FLAKY", "ERROR"):
        result["matrix_outcome"] = report["outcome"]
    result["cli_20_passed_1_skipped"] = report.get("cli_20_passed_1_skipped") is True
    result["aggregate_success"] = report.get("aggregate_success") is True
    path = f"results/andbible/v1/{slot}/{rid}-1"
    if not matches(report, dict(github_run_id=rid, slot=slot, results_dir=path,
                                state="FINISHED", execution_count=1, execution_state="FINISHED",
                                device=DEVICE, outcome="SUCCESS", cli_exit_code=0,
                                aggregate_success=True, review="matched", missing=[], extra=[])):
        result["issues"].append("Matrix identity, device or aggregate outcome requires review")
    if "cases" in report:
        check_cases(result, report, True)
        for raw, case in zip(report["cases"], result["cases"]):
            elapsed = raw.get("elapsedTime")
            if isinstance(elapsed,str) and re.fullmatch(r"\d{1,5}(?:\.\d{1,9})?s",elapsed):
                case["reported_seconds"] = float(elapsed[:-1])
    else:
        result["issues"].append("No Test Lab cases")
    build = read(z, "build.json")
    if not matches(build, dict(source="AndBible/and-bible", source_sha=SOURCE,
                               variant="standardGoogleplayDebug", controller=REPOSITORY,
                               controller_sha=sha, run_id=rid, attempt="1", slot=slot,
                               phase="study", device=DEVICE, results_dir=path)):
        result["issues"].append("Firebase build identity mismatch")
    check_cache(result, build.get("cache_hit"), build.get("image"), True)
    hashes = {name: build["sha256"][name] for name in ("app.apk", "test.apk")}
    if all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values()) and len(set(hashes.values())) == 2:
        result["apk_sha256"] = hashes
    else:
        result["issues"].append("Missing or invalid APK hashes")


def review(artifact_bytes, *, style, slot, run_id, workflow_sha, source_sha):
    """Return a redacted, JSON-safe snapshot even for failed or missing evidence."""
    result = dict(ok=False, issues=[], cache_hit="", runner_image="", matrix_id="",
                  verdict="unverified", counts={}, cases=[], workload_match=False)
    try:
        if not (source_sha == SOURCE and style in ("Community", "Custom", "GMD", "Firebase")
                and slot in ("R1", "R2", "R3") and type(run_id) is int and run_id > 0
                and re.fullmatch("[a-f0-9]{40}", workflow_sha)
                and isinstance(artifact_bytes, bytes) and len(artifact_bytes) <= MAX_ARCHIVE):
            raise ValueError("Wrong request")
        with zipfile.ZipFile(io.BytesIO(artifact_bytes)) as z:
            names = z.namelist()
            if len(names) > 4096 or len(set(names)) != len(names):
                raise ValueError("Duplicate or excessive ZIP members")
            if style == "Firebase":
                check_firebase(z, result, slot, str(run_id), workflow_sha)
            else:
                check_local(z, result, style, slot, str(run_id), workflow_sha)
        result["ok"] = not result["issues"]
    except (zipfile.BadZipFile, zlib.error, ET.ParseError, EOFError, OSError, KeyError, ValueError,
            TypeError, RuntimeError, AttributeError, OverflowError, IndexError):
        # Exception messages can contain untrusted data.
        result["issues"].append("Missing, malformed or oversized AndBible evidence")
    return result
