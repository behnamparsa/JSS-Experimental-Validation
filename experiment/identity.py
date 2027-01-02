"""Check the exact reviewed revision and instrumented-test tree in the upstream checkout."""
import json
import os
from pathlib import Path
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check():
    key = os.environ["PROJECT_KEY"]
    project = {"migration": "MigrationCodelab", "aegis": "Aegis"}[key]
    ref = json.loads((Path(__file__).parent/"upstream"/(project+".json")).read_text())
    root = ref["source_root"]
    tree = git("rev-parse", "HEAD:" + root)
    if git("rev-parse", "HEAD") != ref["commit"] or tree != ref["test_tree_sha"]:
        raise ValueError("Unexpected application revision or Android test tree")
    if git("rev-parse", "HEAD:" + ref["workflow"]) != ref["workflow_blob"]:
        raise ValueError("Unexpected upstream workflow")
    files = sorted(p.as_posix() for p in Path(root).rglob("*") if p.is_file())
    if files != sorted(row["path"] for row in ref["files"]):
        raise ValueError("Unexpected file set in androidTest")
    for row in ref["files"]:
        p = Path(row["path"])
        if p.is_symlink() or git("hash-object", "--no-filters", str(p)) != row["blob_sha"]:
            raise ValueError("Changed test file " + str(p))
    receipt = dict(project=key, source=ref["upstream"], revision=ref["commit"],
                   original_workflow=ref["workflow_blob"], test_tree=tree,
                   file_count=len(files), files_identical=True, runner_image=os.environ.get("ImageVersion"),
                   run_id=os.environ["GITHUB_RUN_ID"], controller_sha=os.environ["GITHUB_SHA"],
                   api=os.environ["API_LEVEL"], repetition=os.environ["SLOT"],
                   attempt=os.environ["GITHUB_RUN_ATTEMPT"])
    print(json.dumps(receipt))
    Path("evidence").mkdir(exist_ok=True)
    Path("evidence/identity.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    check()
