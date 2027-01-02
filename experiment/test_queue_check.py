import unittest
from queue_check import STYLES, check


def run(n, p="aegis", status="pending", style="GMD", label="R1"):
    return dict(id=n, event="workflow_dispatch", status=status, run_attempt=1, conclusion="success" if
                status=="completed" else None, display_title=f"Upstream / {p} / {label} / {style}")


class QueueTest(unittest.TestCase):
    def test_full_and_near_full(self):
        runs=[run(n) for n in range(12)]
        self.assertEqual(check(runs)["decision"], "hold")
        self.assertEqual(check(runs[:9], "migration", "R1")["decision"], "hold")
        self.assertEqual(check(runs[:8], "migration", "R1")["decision"], "fits")

    def test_three_projects_and_running(self):
        runs=[run(n,p,"in_progress") for n,p in enumerate(("a","b","c"))]
        self.assertEqual(check(runs, "d", "R1")["decision"], "hold")
        self.assertEqual(check(runs, "a", "R2")["decision"], "hold")
        self.assertEqual(check(runs)["running"],3)

    def test_unknown_and_pilot(self):
        a=run(1)
        a["display_title"]="JSS / aegis / R1 / GMD"
        self.assertEqual(check([a])["by_project"], {"aegis":1})
        a["display_title"]="Initializing"
        self.assertEqual(check([a], "migration", "R1")["decision"], "hold")
        a["event"]="workflow_run"
        self.assertEqual(check([a])["outstanding"],0)

    def test_verified_predecessor(self):
        runs=[run(n,"a","completed",style) for n,style in enumerate(sorted(STYLES))]
        reviewed=[dict(project="a",repetition="R1",run_id=str(n),style=style,excluded="False",all_verified="True")
                  for n,style in enumerate(sorted(STYLES))]
        self.assertEqual(check(runs,"a","R1")["decision"],"hold")
        self.assertEqual(check(runs,"a","R2")["decision"],"hold")
        self.assertEqual(check(runs,"a","R2",reviewed)["decision"],"fits")
        self.assertEqual(check(runs,"a","R3",reviewed)["decision"],"hold")
        reviewed[0]["all_verified"]="False"
        self.assertEqual(check(runs,"a","R2",reviewed)["decision"],"hold")
        reviewed[0]["all_verified"]="True"
        runs[0]["conclusion"]="failure"
        self.assertEqual(check(runs,"a","R2",reviewed)["decision"],"hold")

    def test_same_round_exists(self):
        self.assertEqual(check([run(1,"a","completed")],"a","R1")["decision"],"hold")
