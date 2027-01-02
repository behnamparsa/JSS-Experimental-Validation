import csv
import io
import unittest
from unittest.mock import patch
import registry_feed as feed


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.old = ','.join(feed.COLUMNS) + '\n'
        self.row = dict.fromkeys(feed.COLUMNS, 'test')
        self.row.update(source_repository="sample/project", style="Community", phase="study",
                        repetition="R1", include_in_measured_repetitions='true', run_id='100',
                        run_attempt='1', run_conclusion="success", workflow_repository=feed.REPO,
                        event="workflow_dispatch", telemetry_path="data/telemetry/100/attempt-1.json")

    def test_identical_append(self):
        s = feed.append_csv(self.old, self.row)
        self.assertEqual(feed.append_csv(s, self.row), s)
        self.assertEqual(list(csv.DictReader(io.StringIO(s))),[self.row])

    def test_rejections(self):
        s = feed.append_csv(self.old, self.row)
        for diff in [dict(run_id="101",telemetry_path="data/telemetry/101/attempt-1.json"),
                     dict(source_commit='other'),dict(telemetry_path="anything"),
                     dict(run_attempt='2'),dict(run_conclusion="failure"),dict(artifact_id="=A1")]:
            with self.assertRaises(ValueError):
                feed.append_csv(s, {**self.row,**diff})

    def test_publish_both_or_neither(self):
        staged = {}
        def rest(method, path, body=None, expected=(200,)):
            if path.startswith("git/ref"):
                return {"object": {"sha": "a"*40 if method=="GET" else "b"*40}}
            if path.startswith("git/commits/"):
                return {"tree":{"sha":"c"*40}}
            if path=="git/trees":
                staged.update({e["path"]:e["content"] for e in body["tree"]})
                return {"sha":"d"*40}
            if path=="git/commits":
                self.assertEqual(body["parents"],["a"*40])
                return {"sha":"b"*40}
            raise AssertionError(path)

        def read(path, ref):
            if ref=="a"*40:
                return self.old if path==feed.REGISTRY else None
            return staged[path]

        with patch.object(feed, "rest", side_effect=rest) as call, patch.object(feed, "read_text", side_effect=read):
            feed.publish(self.row, {"run_id":"100"})
            self.assertEqual(set(staged), {feed.REGISTRY,self.row["telemetry_path"]})
            self.assertEqual(call.call_args.args, ("PATCH","git/refs/heads/main",{"sha":"b"*40,"force":False}))

    def test_avoid_collision(self):
        with patch.object(feed, "rest", return_value={"object":{"sha":"a"*40}}) as call, \
                patch.object(feed, "read_text", side_effect=[self.old,"already exists"]):
            with self.assertRaises(ValueError):
                feed.publish(self.row,{})
            self.assertEqual(call.call_count, 1)
