"""Package one upstream debug pair on a runner without cloud permissions."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

PLAN = json.loads(Path(__file__).with_name("plan.json").read_text(encoding="utf-8"))
APIS = {k: (str(v["api"]),) for k,v in PLAN.items()}
SERIES = "blocks-v1"
REPO = "behnamparsa/JSS-Experimental-Validation"


def identity():
    """Recompute this identity independently on the trusted Test Lab runner."""
    env = os.environ
    project, api, slot = env["PROJECT_KEY"], env["API_LEVEL"], env["SLOT"]
    if (api not in APIS[project] or slot not in ("R1", "R2", "R3") or env["GITHUB_RUN_ATTEMPT"] != "1"
            or env["GITHUB_REPOSITORY"] != REPO or not re.fullmatch(r"[a-f0-9]{40}", env["GITHUB_SHA"])
            or not re.fullmatch(r"[1-9][0-9]*", env["GITHUB_RUN_ID"])):
        raise ValueError("Unexpected project, device or dispatch")
    spec = PLAN[project]
    return dict(project_key=project, api_level=api, series=SERIES, phase="study", slot=slot,
                source=spec["repo"], source_sha=spec["commit"], variant=spec["variant"],
                controller=REPO, controller_sha=env["GITHUB_SHA"], run_id=env["GITHUB_RUN_ID"], attempt="1")


def package():
    env = os.environ
    manifest = identity()
    if (env["UPSTREAM"], env["REVISION"]) != (manifest["source"], manifest["source_sha"]):
        raise ValueError("Unexpected source revision")
    root = Path(env["ROOT"]) / env["TEST_MODULE"] / "build/outputs/apk"
    if not root.resolve().is_relative_to(Path.cwd().resolve()) or root.is_symlink():
        raise ValueError("Unexpected APK directory")
    files = {"app.apk": [], "test.apk": []}
    for p in root.rglob("*.apk"):
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError("Unexpected APK path")
        parts = [s.lower() for s in p.relative_to(root).parts]
        variant = manifest["variant"].lower()
        if variant not in "".join(parts[:-1]) and variant not in p.name.lower().replace("-",""):
            continue
        is_test = "androidtest" in parts or p.name.lower().endswith("-androidtest.apk")
        files["test.apk" if is_test else "app.apk"].append(p)
    if any(len(v) != 1 for v in files.values()):
        raise ValueError("Expected one app APK and one instrumentation APK")
    out = Path(env["RUNNER_TEMP"]) / "ftl-apks"
    out.mkdir()
    # Upstream actions may not expose an explicit cache status.
    manifest.update(cache_hit=env.get("CACHE_HIT") or "unreported", image=env.get("ImageVersion"),
                    sha256={}, paths={})
    for name, (p,) in files.items():
        dest = out / name
        shutil.copyfile(p, dest)
        manifest["paths"][name] = str(p)
        with dest.open("rb") as fh:
            manifest["sha256"][name] = hashlib.file_digest(fh, "sha256").hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Recorded one debug APK pair for API", manifest["api_level"])


if __name__ == "__main__":
    package()
