"""Read-only planning and reconciliation. No API writes, no automatic retries."""
import csv
import io
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROUNDS = ("R1", "R2", "R3")
STYLES = ("Community", "Custom", "GMD", "Firebase")
REPO = "behnamparsa/JSS-Experimental-Validation"


def require(check, message):
    if not check:
        raise ValueError(message)


def schedule(plan):
    """Each batch contains all three rounds for a single project, in plan order."""
    for p in sorted(plan.values(), key=lambda item: item["rank"]):
        key, styles = p["key"], p["styles"]
        require(key in plan and p == plan[key], "Project key mismatch")
        require(0 < len(styles) <= 4 and set(styles) <= set(STYLES)
                and len(styles) == len(set(styles)), "Unexpected styles")
        require(len(p["orders"]) == len(ROUNDS), "Expected three rounds")
        cells = []
        for slot, source in zip(ROUNDS, p["orders"]):
            order = ["Firebase" if x == "Third-Party" else x for x in source]
            require(sorted(order) in (sorted(STYLES), sorted(styles)),
                    "Missing or repeated style in order")
            cells.extend((key, slot, s) for s in order if s in styles)
        yield p["block"], key, cells


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def study_slot(title):
    """Map both generations of Actions titles to the same measurement."""
    match = re.fullmatch(r"(?:Blocks / )?([a-z0-9]+) / (R[123]) / (Community|Custom|GMD|Firebase)", title)
    return match.groups() if match else None


def correction_slot(title):
    """A post-fix run links to the original attempt without becoming another primary slot."""
    m = re.fullmatch(r"([a-z0-9]+) / (R1)-fix([1-9][0-9]*)-([1-9][0-9]{0,19}) / (Community|Custom|GMD)", title)
    if m:
        key, slot, revision, original, style = m.groups()
        return (key, slot, style), original, int(revision)
    return None


def index(plan, data, registry=None):
    known = {cell for _, _, cells in schedule(plan) for cell in cells}
    by_id = {} if registry is None else {r["run_id"]:r for r in rows(registry)}
    seen, ids = {}, set()
    for r in rows(data):
        cell = r["project"], r["slot"], r["style"]
        rid = r["run_id"]
        require(rid.isdigit() and rid not in ids and cell in known and cell not in seen,
                f"Unknown or duplicate slot or ID {cell} {rid}")
        p = plan[cell[0]]
        require(int(r["block"]) == p["block"], "Mismatched block")
        kept = r["retained"] == "true"
        require(r["retained"] in {"true", "false"} and (not kept or r["workflow_result"] == "success"),
                "Invalid inclusion flag")
        if registry is not None:
            require(kept == (rid in by_id), "Registry and audit disagree for " + rid)
            if kept:
                entry = by_id[rid]
                style = "Third-Party" if cell[2] == "Firebase" else cell[2]
                require([entry[k] for k in ("source_repository","source_commit","repetition","style",
                       "run_attempt","run_conclusion","include_in_measured_repetitions","telemetry_path")] ==
                       [p["repo"],p["commit"],cell[1],style,"1","success","true",
                        f"data/telemetry/{rid}/attempt-1.json"], "Registry mismatch for " + rid)
        seen[cell] = r
        ids.add(rid)
    return seen


def next_runs(plan, data, registry, runs):
    """Supply all Actions runs since the first block, across all pages, newest first."""
    seen = index(plan, data, registry)
    known = {cell for _, _, cells in schedule(plan) for cell in cells}
    local_paths = {f".github/workflows/{p['name']}-{s}.yml" for p in plan.values()
                   for s in p["styles"] if s != "Firebase"}
    pending, found, recent = [], {}, set()
    corrections = set()
    registered = {r["run_id"] for r in rows(registry)} if registry else set()
    for r in runs:
        title, rid = r["display_title"], str(r["id"])
        require(rid not in recent, "Inconsistent API pagination")
        recent.add(rid)
        fix = correction_slot(title)
        cell = fix[0] if fix else study_slot(title)
        if cell is None:
            # A malformed measurement must never be offered as an unused slot.
            if not re.fullmatch(r"(?:Blocks / )?[a-z0-9]+ / check / Firebase", title):
                shared = r.get("path") == ".github/workflows/andbible-study-firebase.yml"
                require(not title.startswith("Blocks / ") and title.partition(" / ")[0] not in plan
                        and r.get("path") not in local_paths
                        and (not shared or title.startswith(("AndBible / ", "Upstream / "))),
                        "Unrecognized study title " + title)
            if r["status"] != "completed":
                pending.append(rid)
            continue
        require(cell in known and (fix or cell not in found), "Unknown or repeated dispatch " + title)
        p = plan[cell[0]]
        wf = "andbible-study-firebase" if cell[2] == "Firebase" else p["name"]+"-"+cell[2]
        require(r["head_branch"] == "main" and r["event"] == "workflow_dispatch" and r["run_attempt"] == 1
                and r["path"] == ".github/workflows/"+wf+".yml" and r["actor"]["id"] == 66279475,
                "Check workflow provenance " + rid)
        if fix:
            original = seen.get(cell, {})
            require(fix not in corrections and rid not in registered and
                    original.get("run_id") == fix[1] and original["retained"] == "false",
                    "Invalid or repeated correction " + title)
            corrections.add(fix)
            if r["status"] != "completed":
                pending.append(rid)
            continue
        found[cell] = rid
        if cell in seen:
            require(seen[cell]["run_id"] == rid and r["status"] == "completed" and
                    r["conclusion"] == seen[cell]["workflow_result"], "Review ID or outcome " + rid)
        else:
            pending.append(rid)
    require(set(seen) <= set(found), "Incomplete Actions inventory")
    # An already-dispatched project takes precedence while its last audits arrive.
    # This also handles projects that were partly completed under the earlier queue.
    active = {cell[0] for cell in found.keys() - seen.keys()}
    require(len(active) <= 1, "Unarchived runs span multiple projects")
    for block, key, cells in schedule(plan):
        if (active and key not in active) or all(c in seen for c in cells):
            continue
        todo = [c for c in cells if c not in found]
        return dict(block=block, project=key, recorded=sum(c in seen for c in cells),
                    reserved=sum(c in found for c in cells), planned=len(cells),
                    wait_for=pending, candidates=[] if pending else todo)
    return dict(all_planned_attempts_archived=not pending, wait_for=pending, candidates=[])


def progress(plan, data):
    seen = index(plan, data)
    retained = sum(r["retained"] == "true" for r in seen.values())
    finished = sum(all(cell in seen for cell in cells) for _, _, cells in schedule(plan))
    lines = ["# Instrumentation runs by project", "",
             f"**{finished} of {len(plan)} projects complete** · "
             f"{len(seen)} of {sum(len(c) for _, _, c in schedule(plan))} attempts archived", "",
             f"{retained} retained · {len(seen)-retained} excluded", "",
             "Each link opens a first attempt on GitHub. A dash means no audit has arrived yet. "
             "Check [Actions](https://github.com/"+REPO+"/actions) before interpreting a dash. "
             "An excluded attempt still counts toward the three planned repetitions.", "",
             "[Audit index](run_index.csv) · [Study registry](../run_registry.csv) · "
             "[Workflow sources and parameters](../../blocks/plan.json) · [Source differences](../../blocks/provenance)", "",
             "| Block | Project | API | Style | R1 | R2 | R3 |",
             "|---:|---|---:|---|---|---|---|"]
    for p in sorted(plan.values(), key=lambda p:p["rank"]):
        for style in p["styles"]:
            values = []
            for slot in ROUNDS:
                r = seen.get((p["key"],slot,style))
                if not r:
                    values.append("—")
                    continue
                label = "retained" if r["retained"] == "true" else (
                    "excluded" if r["workflow_result"] == "success" else r["workflow_result"])
                values.append(f"[{label}](https://github.com/{REPO}/actions/runs/{r['run_id']})")
            lines.append(f"| {p['block']} | [{p['name']}]({p['source']}) | {p['api']} | {style} | "
                         + " | ".join(values) + " |")
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    print(json.dumps(next_runs(payload.get("plan") or json.loads((HERE/"plan.json").read_text()),
                               payload["index"], payload["registry"], payload["runs"]), indent=2))
