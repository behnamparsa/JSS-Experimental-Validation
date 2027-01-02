"""Verify the pinned upstream checkout, including the test directories and workflow."""
import json, os, subprocess, sys
from pathlib import Path

def git(*args):
    return subprocess.check_output(["git", *args],text=True).strip()

def check():
    env=os.environ
    root=Path(__file__).resolve().parent
    key=env["PROJECT_KEY"]
    e=json.loads((root/"plan.json").read_text())[key]
    ref=json.loads((root/"provenance"/(key+".json")).read_text())
    assert e["repo"]==ref["repo"] and git("rev-parse","HEAD")==ref["commit"]==e["commit"]
    assert git("rev-parse","HEAD:"+e["workflow"])==e["workflow_blob"]==ref["workflow_blob"]
    assert e["api"]==int(env["API_LEVEL"]) and env["SLOT"] in ("R1","R2","R3")
    assert env["GITHUB_RUN_ATTEMPT"]=="1" and env["GITHUB_REPOSITORY"]=="behnamparsa/JSS-Experimental-Validation"
    assert ref["roots"] and ref["files"]
    for path,sha in ref["roots"].items():
        assert git("rev-parse","HEAD:"+path)==sha, path
        assert not git("status","--porcelain","--untracked-files=all","--",path), path
    for name,blob in ref["files"].items():
        p=Path(name)
        assert p.is_file() and p.resolve().is_relative_to(Path.cwd()), name
        if p.is_symlink():
            assert git("rev-parse","HEAD:"+name)==blob
            assert not git("status","--porcelain","--",name)
            target=str(p.resolve().relative_to(Path.cwd()))
            assert git("hash-object","--no-filters",target)==git("rev-parse","HEAD:"+target)
        else:
            assert git("hash-object","--no-filters",name)==blob, name
    submodules=git("submodule","status","--recursive").splitlines() if Path(".gitmodules").exists() else []
    assert not any(s.startswith(("+","U")) for s in submodules)
    receipt=dict(project=key,source=e["repo"],revision=e["commit"],original_workflow=e["workflow_blob"],
                 api=env["API_LEVEL"],run_id=env["GITHUB_RUN_ID"],controller_sha=env["GITHUB_SHA"],
                 repetition=env["SLOT"],attempt=env["GITHUB_RUN_ATTEMPT"],style=env["STYLE"],
                 test_trees=ref["roots"],file_count=len(ref["files"]),files_identical=True,
                 submodules=[s.split()[:2] for s in submodules],runner_image=env.get("ImageVersion"))
    out=Path("evidence")
    out.mkdir(exist_ok=True)
    (out/"identity.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt))

if __name__=="__main__":
    check()
