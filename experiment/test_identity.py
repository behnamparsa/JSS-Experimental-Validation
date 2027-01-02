"""Offline checks with real Git blobs, modes and relative symlinks."""
from contextlib import chdir
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from identity import git, verify_files


class TestIdentity(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        subprocess.run(["git", "init", "-q"], check=True)
        self.root = Path("app/src/androidTest")
        self.root.mkdir(parents=True)
        self.regular = self.root / "Original.java"
        self.regular.write_text("test source\n")
        self.link = self.root / "java/com/beemdevelopment/aegis/vectors/VaultEntries.java"
        self.target = Path("app/src/test/java/com/beemdevelopment/aegis/vectors/VaultEntries.java")
        for p in (self.link, self.target):
            p.parent.mkdir(parents=True)
        self.target.write_text("fixture\n")
        self.relative = os.path.relpath(self.target, self.link.parent)
        self.link.symlink_to(self.relative)
        git("add", "app")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgSign=false", "commit", "-qm", "Source")
        self.ref = dict(project="aegis", source_root=str(self.root), files=[
            dict(path=str(p), blob_sha=git("rev-parse", "HEAD:" + str(p)))
            for p in (self.regular, self.link)])

    def test_tracked_link_and_target(self):
        self.assertEqual(self.ref["files"][1]["blob_sha"], "f8cf5bbd6eecb4963ed81a72de3953a7eef6b2fe")
        self.assertEqual(verify_files(self.ref), [dict(path=str(self.link), target=str(self.target),
                         target_blob=git("rev-parse", "HEAD:" + str(self.target)))])

    def test_changed_target_even_if_staged(self):
        self.target.write_text("changed")
        git("add", str(self.target))
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_changed_link_text_to_same_target(self):
        self.link.unlink()
        self.link.symlink_to("./" + self.relative)
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_regular_file_in_place_of_link(self):
        self.link.unlink()
        self.link.write_text(self.relative)
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_missing_target(self):
        self.target.unlink()
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_redirected_target_with_identical_bytes(self):
        self.target.unlink()
        self.target.symlink_to(Path.cwd() / "outside")
        Path("outside").write_text("fixture\n")
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_changed_regular_file(self):
        self.regular.write_text("other source")
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_extra_link(self):
        (self.root / "extra").symlink_to("absent")
        with self.assertRaises(ValueError):
            verify_files(self.ref)

    def test_project_without_links(self):
        self.link.unlink()
        self.ref["files"].pop()
        self.ref["project"] = "migration"
        self.assertEqual(verify_files(self.ref), [])


if __name__ == "__main__":
    unittest.main()
