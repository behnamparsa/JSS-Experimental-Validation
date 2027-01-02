"""Check source YAML bytes, full job structure and the exact Community invocation. Requires PyYAML."""
import difflib
import json
from pathlib import Path
import subprocess
import sys
import yaml

root = Path(__file__).resolve().parents[1]
workflow_dir = root / ".github/workflows"
metadata_dir = root / "experiment/upstream"


def verify(project, sourcefile):
    meta = json.loads((metadata_dir / (project+".json")).read_text())
    original = Path(sourcefile)
    if subprocess.check_output(["git","hash-object","--no-filters",str(original)], text=True).strip() != meta["workflow_blob"]:
        raise ValueError("Expected upstream workflow at " + meta["workflow_url"])
    original_text = original.read_text(encoding="utf-8")
    baseline = yaml.load(original_text, Loader=yaml.BaseLoader)
    original_jobs = baseline["jobs"]
    for style in ("Community","Custom","GMD","Firebase"):
        name = f"{project}-{style}.yml"
        adjusted = (workflow_dir/name).read_text(encoding="utf-8")
        patch = "".join(difflib.unified_diff(original_text.splitlines(True), adjusted.splitlines(True),
                        fromfile=meta["workflow"]+"@"+meta["commit"],tofile=".github/workflows/"+name))
        assert patch == (metadata_dir/(name+".diff")).read_text(encoding="utf-8"), name
        variant = yaml.load(adjusted, Loader=yaml.BaseLoader)
        jobs = variant["jobs"]
        assert variant.get("env") == baseline.get("env")
        assert list(jobs) == list(original_jobs) == ["build","test"]
        for job in jobs:
            current = dict(jobs[job])
            if project == "MigrationCodelab" and style == "GMD" and job == "test":
                current["strategy"] = dict(current["strategy"])
                assert current["strategy"].pop("fail-fast") == "false"
            assert {k:v for k,v in current.items() if k not in ("steps","env","if")} == {
                k:v for k,v in original_jobs[job].items() if k!="steps"}
            original_steps = original_jobs[job]["steps"]
            steps = current["steps"]
            prefix = original_steps if job == "build" else original_steps[:next(
                i for i,st in enumerate(original_steps) if st.get("name") in ("Tests","Run instrumentation tests"))]
            if style == "Firebase":
                prefix = [s for s in prefix if s.get("name") != "Enable KVM group perms"]
            if job == "build":
                assert len(steps) == len(prefix)
            for reference, changed in zip(prefix, steps, strict=False):
                if reference.get("uses","").startswith("actions/checkout@"):
                    assert changed["uses"] == reference["uses"]
                    assert changed["with"] == {"ref": meta["commit"],"repository": meta["upstream"],"persist-credentials":"false"}
                else:
                    assert reference == changed, (name, job, reference)
            assert len(steps) >= len(prefix)
        original_test = next(s for s in original_jobs["test"]["steps"] if s.get("name") in ("Tests","Run instrumentation tests"))
        if style == "Community":
            assert original_test in jobs["test"]["steps"]
        if style == "Firebase":
            assert "Build instrumentation APKs" in adjusted and "id-token" not in adjusted
        print(name, "verified")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Pass the unmodified MigrationCodelab.yaml and build-app-workflow.yaml in that order.")
    for name, path in zip(("MigrationCodelab", "Aegis"), sys.argv[1:]):
        verify(name, path)
