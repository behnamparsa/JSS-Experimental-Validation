"""Create review tables from the saved study telemetry without any network requests."""
import json
from hashlib import sha256
from statistics import median
from compare import analysis, ROOT, REVISION, SOURCE, REPOSITORY, STYLES, PLAN, write_table, seconds


def details(rows):
    cases, jobs, steps = [], [], []
    for r in rows:
        rid = r['run_id']
        key = {k: r[k] for k in ('order','run_id','style','repetition')}
        record = json.loads((ROOT / 'telemetry' / f'{rid}.json').read_text())
        evidence = json.loads((ROOT / 'evidence' / f'{rid}.json').read_text())
        for c in evidence['cases']:
            cases.append(dict(**key, **c))
        for j in sorted(record['jobs'],key=lambda x: x['started_at']):
            job = dict(**key,job_id=j['id'],job_name=j['name'])
            jobs.append(dict(**job,started_at=j['started_at'],completed_at=j['completed_at'],
                             duration_s=seconds(j['started_at'],j['completed_at']),conclusion=j['conclusion']))
            for s in j['steps']:
                duration = seconds(s['started_at'],s['completed_at']) if s['started_at'] and s['completed_at'] else None
                steps.append(dict(**job,number=s['number'],name=s['name'],conclusion=s['conclusion'],
                                  started_at=s['started_at'],completed_at=s['completed_at'],duration_s=duration))
    for name, data in [('cases.csv',cases),('jobs.csv',jobs),('steps.csv',steps)]:
        write_table(name,data)
    write_table('inclusion.csv', [dict(run_id=r['run_id'],style=r['style'],repetition=r['repetition'],
                technical_review=r['review'],in_andbible_comparison=r['review']=='matched',
                in_historical_dataset=False, pooled_inference='pending study review') for r in rows])


def summary(rows):
    page = ['# AndBible controlled measurements','',
            f'**{len(rows)} of 12** planned first attempts recorded. Four configurations of one Android project, three technical repetitions each.',
            '',
            f'[AndBible source](https://github.com/AndBible/and-bible/tree/{SOURCE}) · '
            f'[Frozen workflows](https://github.com/{REPOSITORY}/tree/{REVISION}/.github/workflows) · '
            f'[Study protocol](https://github.com/{REPOSITORY}/blob/{REVISION}/study/andbible/README.md)',
            '',
            'The four implementations target API 31 and the same 20 executed methods and one skipped class. '
            'The GitHub emulators target x86_64. Firebase uses ARM64. The upstream parallel unit-test job needs private configuration and is omitted for every style. '
            'These durations describe the instrumentation workflows in this experiment. They cannot estimate differences across repositories or between historical triggers.',
            '',
            '## Recorded runs','',
            'All durations are seconds. The run link opens the exact GitHub Actions attempt. An exact Gradle cache hit is shown as true. A false value can indicate a partial restoration. A miss means no exact hit was reported.',
            '',
            '| Order | Block | Style | Run | Cache | Workflow | Job interval | Pre | Window | Post | Implementation |',
            '| ---: | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for r in rows:
        url=f'https://github.com/{REPOSITORY}/actions/runs/{r["run_id"]}/attempts/1'
        page.append(f'| {r["order"]} | {r["repetition"]} | {r["style"]} | [{r["run_id"]}]({url}) | {r["cache_hit"]} | '
                    + ' | '.join(str(r[x]) for x in ('run_s','job_s','pre_s','window_s','post_s','implementation_s'))+' |')
    if len(rows)==len(PLAN):
        page.extend(['','## Within-project comparison','',
                     'Each cell gives the median and observed range of three repetitions. Percentages are medians of the within-run shares. '
                     'The first repetition may spend time populating its cache. Review each block before interpreting the medians. '
                     'Medians of components need not add up to the median run duration.',
                     '',
                     '| Style | Workflow | Job interval | Invocation window | Implementation | Window share |',
                     '| --- | ---: | ---: | ---: | ---: | ---: |'])
        for style in STYLES:
            part = [row for row in rows if row['style']==style]
            cell=[]
            for key in ('run_s','job_s','window_s','implementation_s'):
                v=[r[key] for r in part]
                cell.append(f'{median(v)} ({min(v)}–{max(v)})')
            page.append('| '+style+' | '+' | '.join(cell)+f' | {median(r["window_pct"] for r in part):.1f}% |')
    page.extend(['','## How to read the timings','',
        '- **Workflow** runs from GitHub’s `run_started_at` to the completed run’s `updated_at`. The job and step decompositions each reconcile to this interval for every row.',
        '- **Job interval** spans the earliest start and latest finish of the assigned jobs. Both Firebase jobs count, including the handoff.',
        '- **Invocation window** is the elapsed time in `Run instrumentation tests`. For the three local emulators this includes provisioning and Gradle work. Firebase builds the APKs earlier. Its invocation includes upload, queueing, device execution and result processing.',
        '- **Implementation** spans the first style-specific preparation step through completion of the invocation. It starts at KVM setup or APK assembly. For Firebase it includes artifact transfer, any cache save in the build job, the handoff and authentication. It overlaps the other intervals. None of these metrics isolates time spent running test methods.',
        '','## Evidence and reproduction','',
        'The [registry](run_registry.csv) links to run and job IDs. Its raw exporter flags default to false. '
        'The separate [inclusion log](inclusion.csv) identifies verified attempts used in this within-project comparison. '
        'The [timings](timing.csv) record technical validation, distinct from inclusion. '
        'See [jobs](jobs.csv), [steps](steps.csv), [case IDs](cases.csv), [GitHub snapshots](telemetry/) and [workload checks](evidence/). '
        'Firebase can report an aggregate pass while individual statuses are unknown. The case list retains those unknowns. '
        'Pilots and the Firebase connection check are excluded. The repository contains structured evidence and artifact digests. It omits APKs, credentials and raw logs.',
        '',
        'Run from the repository root with Python 3.11 or later. The scripts work offline on these snapshots.',
        '',
        '```bash','python3 -m unittest discover -s study/andbible','python3 study/andbible/report.py','```',''])
    (ROOT/'README.md').write_text('\n'.join(page),encoding='utf-8')


if __name__ == '__main__':
    records=analysis(latest=True)
    details(records)
    summary(records)
    with (ROOT/'SHA256SUMS').open('w',encoding='utf-8') as f:
        for p in sorted(ROOT.rglob('*')):
            if p.is_file() and p.name!='SHA256SUMS':
                print(sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(ROOT).as_posix(),file=f)
