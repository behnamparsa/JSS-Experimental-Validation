"""Check batch boundaries, individual admissions and registry consistency."""
import unittest
import json
from admission import HERE, index, next_runs, progress, schedule, study_slot

PLAN = json.loads((HERE/"plan.json").read_text())
HEADER = "block,project,slot,style,run_id,workflow_result,retained\n"
REG = "run_id,source_repository,source_commit,repetition,style,run_attempt,run_conclusion,include_in_measured_repetitions,telemetry_path\n"

def run(cell, i, end=True):
    k, slot, s = cell
    filename = "andbible-study-firebase" if s=="Firebase" else PLAN[k]["name"]+"-"+s
    return dict(id=i,display_title="Blocks / "+" / ".join(cell),head_branch="main",
                status="completed" if end else "pending",conclusion="failure" if end else None,
                run_attempt=1,event="workflow_dispatch",actor={"id":66279475},
                path=".github/workflows/"+filename+".yml")

class Admission(unittest.TestCase):
    def test_mixed_title_history(self):
        for _, _, cells in schedule(PLAN):
            for cell in cells:
                for prefix in ("Blocks / ", ""):
                    self.assertEqual(study_slot(prefix + " / ".join(cell)), cell)
        _, _, cells = next(schedule(PLAN))
        old = run(cells[0], 101)
        current = dict(old, id=102, display_title=" / ".join(cells[0]))
        self.assertEqual(next_runs(PLAN, HEADER, REG, [current])["wait_for"], ["102"])
        with self.assertRaisesRegex(ValueError, "repeated dispatch"):
            next_runs(PLAN, HEADER, REG, [old, current])
        data = HEADER + "1," + ",".join(cells[0]) + ",102,failure,false\n"
        self.assertEqual(next_runs(PLAN, data, REG, [current])["candidates"], cells[1:])
        for bad in ("Blocks / Blocks / " + current["display_title"], "invalid",
                    "persiancalendar / R4 / Custom", "twire / R1 / Unknown"):
            with self.assertRaises(ValueError):
                next_runs(PLAN, HEADER, REG, [dict(current, display_title=bad)])
        with self.assertRaisesRegex(ValueError, "provenance"):
            next_runs(PLAN, HEADER, REG, [dict(current, path=run(cells[1], 200)["path"])])

    def test_shared_launcher(self):
        _, _, cells = next(schedule(PLAN))
        item = run(("persiancalendar", "R1", "Firebase"), 301)
        for title in ("persiancalendar / check / Firebase", "Blocks / twire / check / Firebase",
                      "Upstream / migration / R1 / Firebase", "AndBible / Firebase / R1"):
            skipped = dict(item, display_title=title)
            self.assertEqual(next_runs(PLAN, HEADER, REG, [skipped])["candidates"], cells)
        with self.assertRaises(ValueError):
            next_runs(PLAN, HEADER, REG, [dict(item, display_title="JSS - Firebase")])

    def test_full_series(self):
        data, runs = HEADER, []
        for b, key, cells in schedule(PLAN):
            answer = next_runs(PLAN, data, REG, runs)
            self.assertEqual((b,key,cells), (answer["block"], answer["project"], answer["candidates"]))
            self.assertLessEqual(len(cells), 12)
            self.assertEqual({c[0] for c in cells}, {key})
            self.assertEqual(len(cells), len(PLAN[key]["styles"]) * 3)
            for i, rep in enumerate(("R1", "R2", "R3")):
                expected = ["Firebase" if s == "Third-Party" else s for s in PLAN[key]["orders"][i]]
                self.assertEqual([s for _, r, s in cells if r == rep],
                                 [s for s in expected if s in PLAN[key]["styles"]])
            for cell in cells:
                rid = len(runs)+1
                runs.append(run(cell, rid))
                data += str(b)+","+",".join(cell)+f",{rid},failure,false\n"
        self.assertEqual(len(runs), 204)
        self.assertEqual(len({r["id"] for r in runs}), len(runs))
        self.assertTrue(next_runs(PLAN, data, REG, runs)["all_planned_attempts_archived"])
        self.assertEqual(progress(PLAN,data).count("[failure]"),len(runs))

    def test_project_barrier(self):
        (block, first, cells), (_, second, more) = list(schedule(PLAN))[:2]
        runs = [run(cell, 200 + i) for i, cell in enumerate(cells)]
        rows = [f"{block}," + ",".join(cell) + f",{200+i},failure,false\n" for i, cell in enumerate(cells)]
        partial = HEADER + "".join(rows[:-1])
        self.assertEqual(next_runs(PLAN, partial, REG, runs[:-1])["candidates"], [cells[-1]])
        for state in ("queued", "in_progress", "completed"):
            runs[-1]["status"] = state
            result = next_runs(PLAN, partial, REG, runs)
            self.assertEqual(result["project"], first)
            self.assertFalse(result["candidates"])
        complete = partial + rows[-1]
        recorder = dict(id=500, display_title="Record project block telemetry", status="in_progress")
        self.assertFalse(next_runs(PLAN, complete, REG, runs+[recorder])["candidates"])
        self.assertEqual(next_runs(PLAN, complete, REG, runs)["candidates"], more)
        with self.assertRaisesRegex(ValueError, "multiple projects"):
            next_runs(PLAN, partial, REG, runs+[run(more[0], 300, False)])

    def test_handoff_from_interleaved_history(self):
        # One later-ranked project had already started when the policy changed.
        (_, first, cells), (_, second, more) = list(schedule(PLAN))[:2]
        result = next_runs(PLAN, HEADER, REG, [run(more[0], 77, False)])
        self.assertEqual(result["project"], second)
        self.assertEqual(result["wait_for"], ["77"])
        self.assertFalse(result["candidates"])

    def test_live_or_late_recorder(self):
        _,_,cells = next(schedule(PLAN))
        for status in [True, False]:
            self.assertFalse(next_runs(PLAN, HEADER, REG, [run(cells[0], 77, status)])["candidates"])
        a = run(cells[0], 77, False)
        a["display_title"]="Blocks / persiancalendar / check / Firebase"
        self.assertFalse(next_runs(PLAN, HEADER, REG, [a])["candidates"])
        a["status"]="completed"
        self.assertEqual(next_runs(PLAN, HEADER, REG, [a])["candidates"],cells)

    def test_no_duplicate_and_no_missing_pages(self):
        _,_,cells = next(schedule(PLAN))
        item = run(cells[0], 101)
        data = HEADER+"1,"+",".join(cells[0])+",101,failure,false\n"
        for group in ([], [item,item], [item,run(cells[0],102)], [dict(item,run_attempt=2)]):
            with self.assertRaises(ValueError):
                next_runs(PLAN, data, REG, group)
        self.assertEqual(next_runs(PLAN, data, REG, [item])["candidates"],cells[1:])

    def test_registry_match(self):
        k = "persiancalendar"
        p = PLAN[k]
        data = HEADER+"1,persiancalendar,R1,Firebase,22,success,true\n"
        record = f"22,{p['repo']},{p['commit']},R1,Third-Party,1,success,true,data/telemetry/22/attempt-1.json\n"
        self.assertEqual(len(index(PLAN,data,REG+record)),1)
        for registry in (REG,REG+record.replace("R1","R3")):
            with self.assertRaises(ValueError):
                index(PLAN,data,registry)

if __name__ == "__main__":
    unittest.main()
