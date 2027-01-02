"""Check the exact reviewed revision and instrumented-test tree in the upstream checkout."""
import json
import os
from pathlib import Path
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def verify_files(ref):
    """Verify tracked link text separately from the bytes Gradle reads through it."""
    root = Path(ref["source_root"])
    shared = Path("app/src/test")
    # Aegis links three Android test fixtures to its ordinary test sources.
    # Derive the expected modes and target hashes from the already pinned HEAD.
    listing = git("ls-tree", "-rz", "HEAD", "--", str(root), str(shared))
    entries = {}
    for row in listing.split("\0"):
        if row:
            meta, name = row.split("\t", 1)
            mode, kind, blob = meta.split()
            if kind == "blob":
                entries[Path(name)] = (mode, blob)
    expected = {Path(row["path"]): row["blob_sha"] for row in ref["files"]}
    actual = {p for p in root.rglob("*") if p.is_symlink() or p.is_file()}
    if actual != set(expected):
        raise ValueError("Unexpected file set in androidTest")
    links = []
    for p, digest in expected.items():
        mode, blob = entries.get(p, (None, None))
        if blob != digest or p.parent.resolve() != Path.cwd() / p.parent:
            raise ValueError("Unexpected tracked test path " + str(p))
        if mode == "120000":
            if ref["project"] != "aegis" or not p.is_symlink():
                raise ValueError("Missing or unexpected test link " + str(p))
            raw = os.readlink(p)
            # Git stores the relative path in a symlink blob, without a newline.
            link_hash = subprocess.check_output(
                ["git", "hash-object", "--stdin"], input=os.fsencode(raw)).decode().strip()
            target = Path(os.path.normpath(p.parent / raw))
            target_mode, target_hash = entries.get(target, (None, None))
            if (link_hash != digest or not target.is_relative_to(shared)
                    or target_mode not in ("100644", "100755") or not p.is_file()
                    or p.resolve() != Path.cwd() / target
                    or git("hash-object", "--no-filters", str(target)) != target_hash):
                raise ValueError("Changed test link or fixture " + str(p))
            links.append(dict(path=str(p), target=str(target), target_blob=target_hash))
        elif (mode not in ("100644", "100755") or p.is_symlink()
              or git("hash-object", "--no-filters", str(p)) != digest):
            raise ValueError("Changed test file " + str(p))
    return links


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
    links = verify_files(ref)
    receipt = dict(project=key, source=ref["upstream"], revision=ref["commit"],
                   original_workflow=ref["workflow_blob"], test_tree=tree,
                   file_count=len(ref["files"]), files_identical=True, linked_fixtures=links,
                   runner_image=os.environ.get("ImageVersion"),
                   run_id=os.environ["GITHUB_RUN_ID"], controller_sha=os.environ["GITHUB_SHA"],
                   api=os.environ["API_LEVEL"], repetition=os.environ["SLOT"],
                   attempt=os.environ["GITHUB_RUN_ATTEMPT"])
    print(json.dumps(receipt))
    Path("evidence").mkdir(exist_ok=True)
    Path("evidence/identity.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    check()
