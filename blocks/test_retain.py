"""Offline fixtures for block registry selection and failure preservation."""
from copy import deepcopy
import json
import unittest

import retain as r


def ts(n):
    return f"2027-01-01T00:00:{n:02d}Z"


def job(jid, name, start, steps, outcome="success"):
    return dict(id=jid, name=name, run_id=17, run_attempt=1, head_sha="a"*40, conclusion=outcome,
                created_at=ts(start-1), started_at=ts(start), completed_at=ts(start+14),
                status="completed", runner_name="PRIVATE", steps=[
                    dict(number=i, name=label, status="completed", conclusion="success",
                         started_at=ts(start+i), completed_at=ts(start+i+1), note="PRIVATE")
                    for i,label in enumerate(steps, 1)])


def sample(style="Community"):
    project = dict(key="example", repo="example/mobile", commit="b"*40, workflow=".github/workflows/test.yml",
                   workflow_blob="c"*40, root=".", module="app", variant="debug", api=29,
                   source=f"https://github.com/example/mobile/blob/{'b'*40}/.github/workflows/test.yml")
    run = dict(id=17, run_attempt=1, workflow_id=87, head_sha="a"*40, run_number=14,
               head_branch="main", event="workflow_dispatch", status="completed", conclusion="success",
               html_url=r.BASE+"/actions/runs/17", path=".github/workflows/Example.yml",
               display_title=f"Block / example / R1 / {style}", name="Sample", logs_url="PRIVATE",
               created_at=ts(0), run_started_at=ts(2), updated_at=ts(59))
    jobs = [job(98,"skipped",1,[],"skipped"), job(100,"build",10,["Build"])]
    names = [f"block-example-R1-{style}-17"]
    if style=="Firebase":
        jobs.extend([job(101,"Example / APKs",13,[r.SOURCE,r.ASSEMBLE,r.APK_CHECK,r.SAVE]),
                     job(102,"Cloud",32,[r.INVOKE,r.CHECK,r.CLOUD_SAVE])])
        names.append("block-cloud-example-R1-17")
    else:
        jobs.append(job(101,"test",13,[r.SOURCE,r.INVOKE,r.CHECK,r.SAVE]))
    artifacts = [dict(id=i+1000, name=name, size_in_bytes=3300, digest=f"sha256:{i+1:064x}",
                      created_at=ts(17+18*i), expires_at=ts(59), expired=False, download_url="PRIVATE",
                      workflow_run=dict(id=17, head_sha="a"*40, head_branch="main",
                                        repository_id=1520753923, head_repository_id=1520753923))
                 for i,name in enumerate(names)]
    return run, jobs, artifacts, project, "R1", style


class RetainTests(unittest.TestCase):
    def reject(self, args):
        row, telemetry, audit = r.make_record(*args)
        self.assertIsNone(row)
        self.assertIsNone(telemetry)
        self.assertFalse(audit["include_in_measured_repetitions"])
        self.assertTrue(audit["issues"])
        self.assertEqual(len(audit["jobs"]),len(args[1]))
        self.assertNotIn("PRIVATE",json.dumps(audit))

    def test_layout_and_timing(self):
        for style in ("Community", "Custom", "GMD", "Firebase"):
            with self.subTest(style=style):
                args = sample(style)
                old = deepcopy(args)
                row, t, audit = r.make_record(*args)
                self.assertEqual(args,old)
                self.assertEqual(audit["issues"],[])
                self.assertEqual(len(row),19)
                self.assertEqual(list(row), r.FIELDS)
                self.assertTrue(all(type(v) is str for v in row.values()))
                self.assertEqual(row["include_in_measured_repetitions"],"true")
                self.assertTrue(t["include_in_measured_repetitions"])
                self.assertFalse(t["test_report"]["artifact_contents_reviewed_by_collector"])
                self.assertNotIn("PRIVATE",json.dumps([t,audit]))
                cloud = style=="Firebase"
                self.assertEqual(row["style"],"Third-Party" if cloud else style)
                self.assertEqual(row["job_id"],"100|101|102" if cloud else "100|101")
                self.assertEqual(row["artifact_id"],"1000|1001" if cloud else "1000")
                self.assertEqual(t["timing"]["run_s"],57)
                self.assertEqual(t["timing"]["before_job_s"],8)
                self.assertEqual(t["timing"]["job_s"],36 if cloud else 17)
                self.assertEqual(t["instrumentation"]["job_ids"],[101,102] if cloud else [101])
                api = t["instrumentation"]["by_api"]["29"]
                self.assertEqual(api["api_job_span_s"],33 if cloud else 14)
                self.assertEqual(api["handoff_s"],5 if cloud else None)
                self.assertEqual(api["invocation_start"]["job_id"],102 if cloud else 101)
                for total, pre, post in [(57,"pre_s","post_s"), (14,"within_job_pre_s","within_job_post_s"),
                                          (api["api_job_span_s"],"api_job_pre_s","api_job_post_s")]:
                    self.assertEqual(api[pre]+api["window_s"]+api[post],total)

    def test_failed_audit_and_empty_execution(self):
        args = sample()
        args[0]["conclusion"]="failure"
        args[1][-1]["conclusion"]="failure"
        args[1][-1]["steps"][1]["conclusion"]="failure"
        self.reject(args)
        audit = r.make_record(*args)[2]
        self.assertEqual(audit["jobs"][-1]["steps"][1]["conclusion"],"failure")
        self.assertEqual(audit["timing"]["by_api"]["29"]["window_s"],1)
        args[1].clear()
        args[2].clear()
        self.reject(args)
        timing = r.make_record(*args)[2]["timing"]
        self.assertIsNone(timing["job_s"])
        self.assertEqual(timing["run_s"],57)

    def test_job_identity_and_bounds(self):
        for change in ({"run_id":18},{"run_attempt":2},{"id":100},{"head_sha":"b"*40},{"name":"build"},
                       {"status":"in_progress"},{"conclusion":"failure"},{"started_at":ts(0)},
                       {"completed_at":ts(11)},{"created_at":ts(55)},{"steps":[]}):
            args = sample()
            args[1][-1].update(change)
            self.reject(args)
        args = sample("Firebase")
        args[1][-1]["started_at"] = ts(23)
        args[1][-1]["created_at"] = ts(22)
        self.reject(args)

    def test_metadata_and_source(self):
        for change in ({"run_attempt":2},{"run_attempt":True},{"event":"push"},{"head_branch":"other"},
                       {"html_url":"https://example.org"},{"created_at":ts(5)},{"updated_at":"bad"}):
            args = sample()
            args[0].update(change)
            self.reject(args)
        for change in ({"api":True},{"workflow_blob":"bad"},{"repo":"other/name"},{"commit":"c"*40}):
            args = sample()
            args[3].update(change)
            self.reject(args)

    def test_mandatory_step_order_and_verdict(self):
        for style in ("Community","Firebase"):
            for index in range(2,len(sample(style)[1])):
                for number in range(len(sample(style)[1][index]["steps"])):
                    for mode in ("failure","skipped","absent","duplicate","early","out-of-order","missing-time"):
                        args = sample(style)
                        steps = args[1][index]["steps"]
                        step = steps[number]
                        if mode=="absent":
                            steps.pop(number)
                        elif mode=="duplicate":
                            steps.append(dict(step,number=11,started_at=ts(44),completed_at=ts(45)))
                        elif mode=="early":
                            step["started_at"]=ts(0)
                        elif mode=="out-of-order":
                            steps[0]["name"],steps[1]["name"]=steps[1]["name"],steps[0]["name"]
                        elif mode=="missing-time":
                            step["completed_at"]=None
                        else:
                            step["conclusion"]=mode
                        with self.subTest(style=style,job=index,step=number,mode=mode):
                            self.reject(args)
        args = sample()
        args[1].append(job(104,"another",42,[r.INVOKE]))
        self.reject(args)

    def test_artifacts(self):
        for change in ({"expired":True},{"name":"wrong"},{"size_in_bytes":0},{"digest":"invalid"},
                       {"size_in_bytes":40*1024**2},{"id":1000},{"created_at":ts(0)},{"expires_at":ts(1)},
                       {"workflow_run":{"id":14}}):
            args = sample("Firebase")
            args[2][-1].update(change)
            self.reject(args)
        args = sample()
        args[2].clear()
        self.reject(args)
        args = sample()
        args[2].append(dict(args[2][0],id=2000))
        self.reject(args)

    def test_optional_build(self):
        args = sample()
        args[1].pop(1)
        self.assertEqual(r.make_record(*args)[0]["job_id"],"101")
        args = sample()
        args[1][1]["conclusion"]="failure"
        self.reject(args)
