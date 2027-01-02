"""Offline only. Print a redacted review, including any failed or missing evidence.

python3 study/paired/review.py SNAPSHOT.json incoming2/RUN_ID [--controller SHA]
Use the recorder's original snapshot. Never execute or publish artifact contents.
"""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zipfile
import zlib

from archive import REPO, TITLE, WORKFLOW
from slots import resolve
from verify import expected, verify


def require(ok):
    if not ok:
        raise ValueError("Evidence check failed")


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def load_artifact(snapshot, folder, key, name, output):
    record, = (a for a in snapshot["artifacts"] if a["name"] == name)
    path = Path(folder) / (key + ".zip")
    require(type(record["id"]) is int and record["id"] > 0 and not path.is_symlink()
            and 0 < path.stat().st_size == record["size_in_bytes"] <= 32 * 1024**2)
    raw = path.read_bytes()
    require(record["digest"] == "sha256:" + sha256(raw).hexdigest())
    output["artifacts"][key] = dict(id=record["id"], digest=record["digest"])
    data = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(z.infolist()) <= 4096 and len(z.namelist()) == len(set(z.namelist())))
        for info in z.infolist():
            name = info.filename
            if name.endswith(".xml"):
                require(info.file_size <= 10_000_000)
            elif name.removeprefix("evidence/") in {
                "build.json", "instrumentation.json", "cases.json", "firebase.json",
                "device.txt", "abi.txt", "api.txt", "gmd-configured.txt", "managed-images.txt"
            }:
                name = name.removeprefix("evidence/")
                require(info.file_size <= 512_000)
            else:
                continue
            require(name not in data and sum(map(len, data.values())) + info.file_size <= 32 * 1024**2)
            data[name] = z.read(info)
    return data


def doc(files, name):
    obj = json.loads(files[name], object_pairs_hook=unique)
    require(isinstance(obj, dict))
    return obj


def matches(obj, **fields):
    return all(type(obj.get(k)) is type(v) and obj[k] == v for k, v in fields.items())


def check_jobs(snapshot, project, cloud, out):
    build = "Build Aegis" if project == "aegis" else "Build and lint MigrationCodelab"
    required = {"Check slot": ["Check plan, duplicate slots and prerequisites"],
                build: ["Prepare upstream build", "Save build environment",
                        "Build the app" if project == "aegis" else "Build project"],
                "Instrumentation": ["Prepare upstream instrumentation", "Reject stale test outputs",
                                    "Archive instrumentation context and reports"]}
    inv = "Run instrumentation tests"
    if cloud:
        required["Instrumentation"] += ["Build instrumentation APKs", "Record APK provenance", "Transfer the APK pair"]
        required["Firebase Test Lab"] = ["Reserve this repetition once", inv,
                                          "Check matrix identity, case IDs and aggregate outcome",
                                          "Save redacted build and matrix evidence"]
    else:
        required["Instrumentation"] += ["Enable KVM for the emulator", inv, "Check exact method IDs and JUnit verdict"]
    jobs = [j for j in snapshot["jobs"] if j["conclusion"] != "skipped"]
    steps = [(j["name"], s) for j in jobs for s in j["steps"] if s["conclusion"] != "skipped"]
    calls = [s for _, s in steps if s["name"] == inv]
    if len(calls) == 1 and calls[0]["conclusion"] in ("success", "failure", "cancelled", "timed_out"):
        out["invocation"] = calls[0]["conclusion"]
    if Counter(j["name"] for j in jobs) != Counter(required.keys()):
        out["issues"].append("Active jobs differ from the plan.")
    for j in jobs:
        if not matches(j, run_id=out["run_id"], head_sha=out["controller_sha"], run_attempt=1,
                       status="completed", conclusion="success"):
            out["issues"].append("Job failed, incomplete or misidentified.")
            break
    actual = Counter((job, s["name"]) for job, s in steps)
    if (any(actual[job, name] != 1 for job, names in required.items() for name in names)
            or len(calls) != 1 or any(not matches(s, status="completed", conclusion="success") for _, s in steps)):
        out["issues"].append("Missing, duplicate or unsuccessful step.")


def device(files, cfg, out):
    aegis = cfg["project"] == "aegis"
    target = "x86_64" if aegis else "x86"
    if cfg["style"] == "GMD":
        settings = unique([line.split("=", 1) for line in files["gmd-configured.txt"].decode().splitlines()])
        require(matches(settings, project=cfg["project"], api_level=cfg["api"], system_image_source="aosp",
                        device="Pixel 3a" if aegis else "Pixel 3", require64Bit=str(aegis).lower(),
                        animationsDisabled="true", runner="com.beemdevelopment.aegis.AegisTestRunner" if aegis
                        else "androidx.test.runner.AndroidJUnitRunner"))
        images = files.get("managed-images.txt", b"").decode()
        abis = set(re.findall(r"(?m)^abi\.type\s*=\s*([^\s]+)", images))
        if abis:
            require(len(abis) == 1 and abis <= ({"x86_64"} if aegis else {"x86", "x86_64"}))
            out["abi"] = abis.pop()
        return
    if cfg["style"] == "Custom":
        require(files["device.txt"].decode().splitlines()[:4] == [
            "api_level=" + cfg["api"], "abi=" + target, "device_profile=" + ("pixel_3a" if aegis else "default"),
            f"image=system-images;android-{cfg['api']};default;{target}"])
    else:
        require(files["abi.txt"].decode().strip() == target and files["api.txt"].decode().strip() == cfg["api"])
    out["abi"] = target


def read_cases(report, project, out, cloud=False):
    baseline, rows = expected(project), report["cases"]
    require(isinstance(rows, list) and len(rows) <= 512)
    actual = Counter()
    for case in rows:
        key, status = case["id"], case["status"]
        require(isinstance(key, str) and isinstance(status, str))
        if status not in ("passed", "failed", "error", "skipped", "unknown"):
            out["issues"].append("Unrecognized case status.")
            status = "unknown"
        if status != "skipped":
            actual[key] += 1
        row = dict(id=key if key in baseline else "unexpected", status=status)
        elapsed = case.get("elapsedTime" if cloud else "reported_seconds")
        if cloud and isinstance(elapsed, str) and re.fullmatch(r"\d{1,6}(?:\.\d{1,9})?s", elapsed):
            row["reported_seconds"] = float(elapsed[:-1])
        if not cloud and type(elapsed) in (int, float) and 0 <= elapsed < 1_000_000:
            row["reported_seconds"] = elapsed
        out["cases"].append(row)
    counts = Counter(r["status"] for r in out["cases"])
    out["counts"] = dict(counts)
    out["workload_match"] = actual == baseline and not counts["skipped"]
    if counts["failed"] or counts["error"]:
        out["verdict"] = "failed"
    elif out["workload_match"] and counts["passed"] == len(baseline):
        out["verdict"] = "passed"
    require(matches(report, workload_match=out["workload_match"], counts=dict(counts)))


def local(files, cfg, out):
    project = cfg["project"]
    with TemporaryDirectory() as directory:
        for i, (name, raw) in enumerate(files.items()):
            if name.endswith(".xml"):
                (Path(directory) / f"{i}.xml").write_bytes(raw)
        parsed = verify(project, Path(directory))
    try:
        claimed = doc(files, "cases.json")
    except (ValueError, KeyError, RecursionError):
        claimed = {}
    # Preserve case outcomes even if XML or the verifier summary is absent.
    read_cases(parsed if parsed["cases"] else claimed, project, out)
    def identities(report):
        return Counter((row["id"], row["status"]) for row in report.get("cases", []))
    out["xml_match"] = bool(parsed["cases"] and not parsed["issues"]
                            and identities(parsed) == identities(claimed)
                            and matches(claimed, project=project, issues=[], counts=parsed["counts"],
                                        workload_match=parsed["workload_match"], verdict=parsed["verdict"]))
    if not out["xml_match"]:
        out["issues"].append("JUnit XML absent or inconsistent with case report.")
    try:
        device(files, cfg, out)
    except (KeyError, ValueError):
        out["issues"].append("Missing or inconsistent emulator settings.")


def firebase(files, cfg, out):
    report = doc(files, "firebase.json")
    mid, rid, key, slot = report["matrix_id"], str(out["run_id"]), cfg["project"], cfg["slot"]
    dest = f"results/{key}/v1/{slot}/{rid}-1"
    require(re.fullmatch(r"matrix-[\w-]{1,64}", mid, re.ASCII)
            and matches(report, project_key=key, github_run_id=rid, slot=slot, results_dir=dest))
    out["matrix_id"] = mid
    if report.get("outcome") in ("SUCCESS", "FAILURE", "ERROR", "FLAKY", "INCONCLUSIVE", "SKIPPED"):
        out["matrix_outcome"] = report["outcome"]
    if "cases" in report:
        read_cases(report, key, out, cloud=True)
    device_id = dict(androidModelId="MediumPhone.arm", androidVersionId=cfg["api"], locale="en", orientation="portrait")
    build = doc(files, "build.json")
    require(matches(build, source=cfg["source"], source_sha=cfg["revision"], controller=REPO,
                    controller_sha=out["controller_sha"], run_id=rid, slot=slot, attempt="1", phase="study",
                    variant="debug", cache_hit=out["test_cache_hit"], image=out["runner_image"],
                    results_dir=dest, device=device_id))
    hashes = {f: build["sha256"][f] for f in ("app.apk", "test.apk")}
    require(len(set(hashes.values())) == 2 and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values()))
    out["apk_sha256"] = hashes
    require(matches(report, state="FINISHED", execution_state="FINISHED", execution_count=1, device=device_id)
            and re.fullmatch(re.escape(mid) + r"_execution-[\w-]{1,64}", report["execution_id"], re.ASCII))
    out.update(abi="arm64-v8a", execution_id=report["execution_id"])
    if report.get("outcome") == "FAILURE":
        out["verdict"] = "failed"
    require(matches(report, outcome="SUCCESS", cli_exit_code=0, aggregate_success=True, review="matched"))
    if out["workload_match"] and out["verdict"] == "unverified" and report.get("cli_pass_total_matches") is True:
        out["verdict"] = "aggregate_passed"


def review(snapshot, folder, controller_sha=None):
    """Return one sanitized record per run ID, including unsuccessful attempts."""
    run = snapshot["run"]
    project, slot, style = TITLE.fullmatch(run["display_title"]).groups()
    cfg = resolve(f"{project} / {slot} / {style}")
    rid, sha, cloud = run["id"], run["head_sha"], style == "Firebase"
    require(type(rid) is int and rid > 0 and re.fullmatch("[0-9a-f]{40}", sha))
    label = "Third-Party" if cloud else style
    out = dict(run_id=rid, project=project, style=label, repetition=slot, controller_sha=sha,
               source_sha=cfg["revision"], api=cfg["api"], invocation="missing", issues=[], artifacts={},
               workload_match=False, verdict="unverified", counts={}, cases=[], xml_match=None,
               build_cache_hit="", test_cache_hit="", matrix_id="", runner_image="", build_runner_image="", abi="")
    if not (matches(snapshot, project=project, repetition=slot, style=label)
            and matches(run, status="completed", path=WORKFLOW, head_branch="main",
                        event="workflow_dispatch", run_attempt=1) and (controller_sha is None or sha == controller_sha)):
        out["issues"].append("Unexpected dispatch or controller revision.")
    out["run_conclusion"] = run["conclusion"] if run["conclusion"] in (
        "success", "failure", "timed_out", "cancelled", "action_required", "neutral", "skipped", "stale"
    ) else "unknown"
    if out["run_conclusion"] != "success":
        out["issues"].append("Workflow did not succeed.")
    check_jobs(snapshot, project, cloud, out)
    names = {"build": f"build-context-{rid}", "test": f"{project}-{style}-{slot}-{rid}"}
    if cloud:
        names["cloud"] = f"{project}-matrix-{slot}-{rid}"
    for key, name in names.items():
        try:
            files = load_artifact(snapshot, folder, key, name, out)
            if key == "cloud":
                firebase(files, cfg, out)
                continue
            role = "build" if key == "build" else "instrumentation"
            try:
                context = doc(files, role + ".json")
            except (KeyError, ValueError, RecursionError):
                context = {}
            if (matches(context, **cfg, workflow_sha=sha, run_id=str(rid), role=role, attempt="1")
                    and context.get("cache_hit") in ("true", "false", "miss")
                    and re.fullmatch(r"[0-9.]{1,32}", context.get("runner_image") or "")):
                out[key + "_cache_hit"] = context["cache_hit"]
                out["build_runner_image" if key == "build" else "runner_image"] = context["runner_image"]
            else:
                out["issues"].append(f"Unexpected {key} context.")
            if key == "test" and not cloud:
                local(files, cfg, out)
        except (ValueError, KeyError, TypeError, RuntimeError, OSError, EOFError, IndexError, AttributeError,
                zipfile.BadZipFile, zlib.error):
            out["issues"].append(f"Missing or invalid {key} evidence.")
    if not out["workload_match"] or out["verdict"] not in ("passed", "aggregate_passed"):
        out["issues"].append("Workload or test result needs review.")
    out["ok"] = not out["issues"]
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--controller")
    args = parser.parse_args()
    result = review(json.loads(args.snapshot.read_text(encoding="utf-8")), args.folder, args.controller)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
