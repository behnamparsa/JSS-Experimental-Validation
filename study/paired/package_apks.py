import hashlib, json, os, shutil
from pathlib import Path
root = Path(os.environ["ROOT"]) / "app/build/outputs/apk"
files = {"app.apk": [], "test.apk": []}
for p in root.rglob("*.apk"):
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise SystemExit("Unexpected APK path")
    is_test = ("androidtest" in [x.lower() for x in p.relative_to(root).parts]
               or p.name.lower().endswith("-androidtest.apk"))
    files["test.apk" if is_test else "app.apk"].append(p)
if any(len(v) != 1 for v in files.values()):
    raise SystemExit(f"Expected one app APK and one instrumentation APK. Found {files}")
out = Path(os.environ["RUNNER_TEMP"]) / "ftl-apks"
out.mkdir()
env = os.environ
manifest = dict(phase="study", slot=env["SLOT"], source=env["UPSTREAM"],
                source_sha=env["REVISION"], variant="debug",
                controller=env["GITHUB_REPOSITORY"], controller_sha=env["GITHUB_SHA"],
                run_id=env["GITHUB_RUN_ID"], attempt=env["GITHUB_RUN_ATTEMPT"],
                cache_hit=env.get("CACHE_HIT") or "miss", image=env.get("ImageVersion"),
                sha256={}, paths={})
for name, (p,) in files.items():
    dest = out / name
    shutil.copyfile(p, dest)
    manifest["paths"][name] = str(p)
    with dest.open("rb") as fh:
        manifest["sha256"][name] = hashlib.file_digest(fh, "sha256").hexdigest()
result = json.dumps(manifest, indent=2)
print(result)
(out / "manifest.json").write_text(result + "\n", encoding="utf-8")
