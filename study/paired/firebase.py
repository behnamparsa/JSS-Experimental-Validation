"""Paired Test Lab checks. The only test submission is the visible workflow step."""
from collections import Counter
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote, urlencode
import zipfile

from verify import expected as reference_cases
from slots import PROJECTS

env = os.environ
out = Path("evidence")
KEY = env["PROJECT_KEY"]
SPEC = PROJECTS[KEY]
EXPECTED = reference_cases(KEY)
N = sum(EXPECTED.values())
DEVICE = {"androidModelId": "MediumPhone.arm", "androidVersionId": SPEC["api"],
          "locale": "en", "orientation": "portrait"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def save(filename, obj):
    out.mkdir(exist_ok=True)
    (out / filename).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def fetch(host, path):
    # No redirects. The short-lived access token never appears in the command line.
    if host not in {"storage.googleapis.com", "testing.googleapis.com", "toolresults.googleapis.com"}:
        raise ValueError("Unexpected service")
    con = http.client.HTTPSConnection(host, timeout=30)
    try:
        con.request("GET", path, headers={"Authorization": "Bearer " + env["CLOUDSDK_AUTH_ACCESS_TOKEN"]})
        response = con.getresponse()
        require(response.status == 200, f"{host} returned HTTP {response.status}")
        return json.load(response)
    finally:
        con.close()


def check():
    project, number, bucket = env["PROJECT"], env["NUMBER"], env["BUCKET"]
    require(re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", project)
            and number.isdigit() and bucket == f"jss-ftl-{number}-andbible-v1", "Check JSS_FTL_CONFIG")
    b = fetch("storage.googleapis.com", "/storage/v1/b/" + bucket)
    require(str(b.get("projectNumber")) == number and
            b["iamConfiguration"].get("publicAccessPrevention") == "enforced", "Check private results bucket")
    model = json.loads(subprocess.check_output([
        "gcloud", "firebase", "test", "android", "models", "describe", "MediumPhone.arm",
        "--project=" + project, "--format=json"], text=True))
    require(model["id"] == "MediumPhone.arm" and model["form"] == "VIRTUAL"
            and SPEC["api"] in map(str, model["supportedVersionIds"])
            and "arm64-v8a" in model["supportedAbis"], "Requested ARM64 device unavailable")
    fetch("toolresults.googleapis.com", f"/toolresults/v1beta3/projects/{project}/histories?pageSize=1")
    print("Firebase sign-in, Test Lab device, Tool Results and private bucket reads passed.")
    if env["SLOT"] == "check":
        print("Connection check only. No app built, no submission and no slot consumed.")
        return
    require(env["SLOT"] in {"R1", "R2", "R3"} and env["GITHUB_RUN_ATTEMPT"] == "1", "Invalid slot")
    pair = Path(env["RUNNER_TEMP"]) / "pair"
    m = json.loads((pair / "manifest.json").read_text())
    expected = dict(source=SPEC["source"], source_sha=SPEC["revision"],
                    variant="debug", controller=env["GITHUB_REPOSITORY"],
                    controller_sha=env["GITHUB_SHA"], run_id=env["GITHUB_RUN_ID"],
                    attempt="1", slot=env["SLOT"], phase="study")
    require(all(m[k] == v for k, v in expected.items()), "APK build identity mismatch")
    for name in ("app.apk", "test.apk"):
        path = pair / name
        require(path.is_file() and not path.is_symlink(), "Missing APK")
        with path.open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == m["sha256"][name], "APK hash mismatch")
        with zipfile.ZipFile(path) as z:
            require("AndroidManifest.xml" in z.namelist(), "Bad APK")
            abis = {s.split("/")[1] for s in z.namelist() if s.startswith("lib/") and s.endswith(".so")}
            require(not abis or "arm64-v8a" in abis, "No ARM64 support")
    save("build.json", {**expected, "sha256": m["sha256"], "cache_hit": m.get("cache_hit"),
                        "image": m.get("image"), "device": DEVICE, "results_dir": env["RESULTS_DIR"]})
    print("Both APKs verified for this run.")


def cases(project, step):
    names = [quote(step[key], safe="") for key in ("historyId", "executionId", "stepId")]
    h, e, s = names
    base = f"/toolresults/v1beta3/projects/{project}/histories/{h}/executions/{e}/steps/{s}/testCases"
    rows, token = [], ""
    for _ in range(10):
        response = fetch("toolresults.googleapis.com", base + ("?" + urlencode({"pageToken": token}) if token else ""))
        for case in response.get("testCases", []):
            ref = case.get("testCaseReference", {})
            key = (ref.get("className") or "") + "#" + (ref.get("name") or "")
            rows.append(dict(id=key, status=(case.get("status") or "unknown").lower(),
                             elapsedTime=case.get("elapsedTime")))
        token = response.get("nextPageToken")
        if not token:
            return rows
    raise ValueError("Unexpected pagination")


def review():
    project, number = env["PROJECT"], env["NUMBER"]
    log = (Path(env["RUNNER_TEMP"]) / "ftl.log").read_text(errors="replace")
    plain = re.sub(r"\x1b\[[0-9;]*m", "", log)
    ids = set(re.findall(r"\bmatrix-[A-Za-z0-9_-]+\b", plain))
    require(len(ids) == 1, "Check the Test Lab history for this run before any further submission")
    mid = ids.pop()
    report = dict(project_key=KEY, matrix_id=mid, github_run_id=env["GITHUB_RUN_ID"], slot=env["SLOT"],
                  results_dir=env["RESULTS_DIR"], cli_exit_code=int(env["TEST_RC"]),
                  review="pending", include_in_measured_repetitions=False)
    save("firebase.json", report)
    matrix = fetch("testing.googleapis.com", f"/v1/projects/{project}/testMatrices/{mid}")
    require(matrix.get("testMatrixId") == mid and str(matrix.get("projectId")) in {project, number}
            and "androidInstrumentationTest" in matrix.get("testSpecification", {}), "Wrong matrix")
    uri = matrix["resultStorage"]["googleCloudStorage"]["gcsPath"].rstrip("/")
    require(uri == "gs://" + env["BUCKET"] + "/" + env["RESULTS_DIR"], "Unexpected results path")
    executions = matrix.get("testExecutions", [])
    report.update(state=matrix.get("state"), outcome=matrix.get("outcomeSummary"),
                  timestamp=matrix.get("timestamp"), execution_count=len(executions))
    save("firebase.json", report)
    require(len(executions) == 1, "Inspect execution count")
    ex = executions[0]
    device = ex["environment"]["androidDevice"]
    require(all(str(device.get(k)) == v for k, v in DEVICE.items()), "Unexpected device")
    step = ex["toolResultsStep"]
    require(str(step.get("projectId", project)) in {project, number}, "Unexpected results project")
    report.update(device=DEVICE, execution_id=ex["id"], execution_state=ex["state"],
                  result_ids={k: step[k] for k in ("historyId","executionId","stepId")})
    save("firebase.json", report)
    for delay in (0, 3, 8, 15):
        time.sleep(delay)
        rows = cases(project, step)
        if len(rows) >= N:
            break
    # A missing/unknown status cannot be treated as a missing method or an individual pass.
    executed = Counter(r["id"] for r in rows if r["status"] != "skipped")
    ignored = [r["id"] for r in rows if r["status"] == "skipped"]
    matched = executed == EXPECTED and not ignored
    counts = Counter(r["status"] for r in rows)
    cli_match = bool(re.search(rf"\b{N} test cases passed\b", plain))
    clean = (report["state"] == "FINISHED" and report["outcome"] == "SUCCESS"
             and ex["state"] == "FINISHED" and report["cli_exit_code"] == 0
             and not set(counts).difference({"passed", "unknown", "skipped"})
             and (cli_match or counts["passed"] == N))
    report.update(cases=rows, counts=counts, workload_match=matched,
                  missing=list((EXPECTED - executed).elements()), extra=list((executed - EXPECTED).elements()),
                  cli_pass_total_matches=cli_match, aggregate_success=clean,
                  review="matched" if matched and clean else "review_required")
    save("firebase.json", report)
    summary = (f"**{mid}** · {report['outcome']} · matching workload **{matched}** · "
               f"{sum(executed.values())} non-skipped · {len(ignored)} skipped · "
               f"{counts['unknown']} unknown individual statuses.\n")
    print(summary)
    with open(env["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write(summary)
    require(matched and clean, "Review the existing matrix and evidence. Retain failed outcomes.")


if __name__ == "__main__":
    try:
        {"check": check, "review": review}[sys.argv[1]]()
    except (ValueError, KeyError, OSError, TypeError, zipfile.BadZipFile, http.client.HTTPException,
            subprocess.CalledProcessError) as exc:
        sys.exit(f"Review required. {exc}")
