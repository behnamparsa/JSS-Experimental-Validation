"""Offline 12-slot campaign. All files, including CSV outputs, live in a temp directory."""
import contextlib
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as c
from test_evidence import artifact, reports, SHA, PATH

CACHE = "Cache Gradle dependencies within this style"


def synthetic(i):
    style, slot = c.PLAN[i]
    n = 10 * (int(slot[-1]) - 1)
    rid = 1000 + i
    def t(s):
        return f"2027-01-01T{i:02d}:{s // 60:02d}:{s % 60:02d}Z"

    def job(name, begin, end, specs):
        steps = [dict(name=label, number=j, started_at=t(a), completed_at=t(b),
                      status="completed", conclusion="success")
                 for j, (label, a, b) in enumerate(specs, 1)]
        return dict(name=name, id=10*rid + begin, run_id=rid, run_attempt=1,
                    head_sha=c.REVISION, status="completed", conclusion="success",
                    started_at=t(begin), completed_at=t(end), steps=steps)

    files = reports(style)
    if style == "Firebase":
        jobs = [job("Build AndBible APKs", 5, 55, [(CACHE, 9, 12), (c.BUILD, 20, 45),
                                                  ("Post " + CACHE, 49, 54)]),
                job("Firebase Test Lab / AndBible / API 31", 65, 115+n, [(c.END, 80, 100+n)])]
        folder = PATH.replace("R1/123", f"{slot}/{rid}")
        files["build.json"].update(controller_sha=c.REVISION, run_id=str(rid), slot=slot,
                                   results_dir=folder)
        files["firebase.json"].update(github_run_id=str(rid), slot=slot, results_dir=folder,
                                      matrix_id=f"matrix-{rid}", execution_id=f"matrix-{rid}_execution-1")
    else:
        jobs = [job(f"AndBible / {style} / API 31", 5, 115+n, [
            (CACHE, 9, 12), (c.KVM, 20, 22), (c.END, 30, 100+n), ("Post " + CACHE, 103+n, 108+n)])]
        files["evidence/run.txt"] = (files["evidence/run.txt"].replace(SHA, c.REVISION)
                                     .replace("/123", f"/{rid}").replace("slot=R1", "slot=" + slot))
    raw = artifact(files)
    wf = f".github/workflows/andbible-study-{style.lower()}.yml"
    run = dict(id=rid, display_title=f"AndBible / {style} / {slot}", path=wf,
               head_sha=c.REVISION, head_branch="main", event="workflow_dispatch", run_attempt=1,
               status="completed", conclusion="success", run_started_at=t(0), updated_at=t(120+n))
    registry = dict(workflow_repository=c.REPOSITORY, source_commit=c.SOURCE, phase="study",
                    run_id=str(rid), style=c.LABELS[style], repetition=slot, artifact_id=rid+5000,
                    workflow_path=wf, workflow_commit=c.REVISION, run_attempt=1)
    item = dict(name=f"andbible-{style.lower()}-{slot}-{rid}", id=rid+5000,
                size_in_bytes=len(raw), digest="sha256:" + sha256(raw).hexdigest())
    return dict(run=run, jobs=jobs, registry=registry, artifacts=[item]), raw


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        root = patch.object(c, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        (self.root/"telemetry").mkdir()

    def add(self, i):
        record, raw = synthetic(i)
        snapshot = self.root / "telemetry" / f"{record['run']['id']}.json"
        snapshot.write_text(json.dumps(record))
        archive = self.root / "report.zip"
        archive.write_bytes(raw)
        c.attach(snapshot, archive)
        return snapshot, archive

    def analyze(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return c.analysis(latest=True)

    def test_campaign(self):
        for i in range(12):
            self.add(i)
        rows = self.analyze()
        self.assertEqual(len(rows), 12)
        self.assertEqual([r["order"] for r in rows], list(range(1, 13)))
        for row in rows:
            self.assertEqual(row["before_job_s"] + row["job_s"] + row["after_job_s"], row["run_s"])
            self.assertEqual(row["pre_s"] + row["window_s"] + row["post_s"], row["run_s"])
            self.assertEqual((row["cache_restore_s"], row["cache_save_s"]), (3, 5))
        self.assertEqual((rows[0]["window_s"], rows[0]["implementation_s"]), (70, 80))
        self.assertEqual([rows[2][k] for k in ("build_job_s","handoff_s","remote_job_s",
                                              "assembly_s","window_s","implementation_s")],
                         [50, 10, 50, 25, 20, 80])
        with (self.root/"summary.csv").open() as f:
            summary = {s["style"]: s for s in csv.DictReader(f)}
        self.assertEqual(set(summary), {"Community", "GMD", "Custom", "Third-Party"})
        self.assertEqual({r["n"] for r in summary.values()}, {"3"})
        self.assertEqual(float(summary["Community"]["median_window_pct"]), 61.54)
        self.assertEqual(int(summary["Third-Party"]["median_window_s"]), 30)
        (self.root/"telemetry"/"1011.json").unlink()
        self.assertEqual(len(self.analyze()), 11)
        self.assertFalse((self.root/"summary.csv").exists())

    def test_reject_corrupt_zip_and_unverified_timing(self):
        snapshot, archive = self.add(0)
        archive.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            c.attach(snapshot, archive)
        (self.root/"evidence"/snapshot.name).unlink()
        with self.assertRaises(ValueError):
            self.analyze()
        self.assertTrue((self.root/"timing.csv").is_file())
        self.assertFalse((self.root/"summary.csv").exists())

    def test_duplicate_or_missing_slots_and_reruns(self):
        snapshot, _ = self.add(1)
        with self.assertRaises(ValueError):
            self.analyze()
        first, _ = self.add(0)
        duplicate = snapshot.with_name("9999.json")
        duplicate.write_text(snapshot.read_text())
        with self.assertRaises(ValueError):
            self.analyze()
        duplicate.unlink()
        obj = json.loads(first.read_text())
        obj["run"]["run_attempt"] = 2
        with self.assertRaises(ValueError):
            c.measure(obj)

    def test_bad_boundaries(self):
        for change in ({"started_at":"2027-01-01T02:01:00Z"}, {"conclusion":"failure"},
                       {"status":"in_progress"}, {"conclusion":"skipped"}):
            obj, _ = synthetic(2)
            obj["jobs"][1]["steps"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                c.get_times(obj["run"], obj["jobs"], True)


if __name__ == "__main__":
    unittest.main()
