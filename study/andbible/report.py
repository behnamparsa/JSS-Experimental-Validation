"""Create review tables from the saved study telemetry without any network requests."""
import json
from hashlib import sha256
from math import ceil
from statistics import median
from xml.sax.saxutils import escape
from compare import analysis, ROOT, REVISION, SOURCE, REPOSITORY, STYLES, PLAN, write_table, seconds


def timeline(rows):
    """Draw real seconds on the same axis for every block and style."""
    colors = ('#5C7FAC','#00746F','#D77D31')
    blocks = sorted(set(r['repetition'] for r in rows))
    limit = ceil(max(r['run_s'] for r in rows)/200)*200
    scale = 720/limit
    height = 151+181*len(blocks)+72
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="{height}" viewBox="0 0 1120 {height}" role="img">',
           '<title>AndBible workflow durations by round and invocation phase, in seconds</title>',
           '<rect width="100%" height="100%" fill="white"/>',
           '<g font-family="DejaVu Sans, Arial, sans-serif">']
    def label(x,y,txt,size=15,bold=False,color='#182E45',align='start'):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}" text-anchor="{align}">{escape(str(txt))}</text>')
    label(30,40,'AndBible workflow duration by execution style',26,True)
    for i,txt in enumerate(('Pre-invocation','Invocation execution window','Post-invocation')):
        x=(30,235,568)[i]
        svg.append(f'<rect x="{x}" y="63" width="17" height="17" rx="2" fill="{colors[i]}"/>')
        label(x+26,77,txt)
    label(1080,77,'Seconds',15,True,align='end')
    for i in range(6):
        x=200+i*144
        label(x,112,int(limit*i/5),14,False,'#516477','middle')
    label(1053,112,'Total',14,True,align='end')
    for i,block in enumerate(blocks):
        top=126+i*181
        group={r['style']:r for r in rows if r['repetition']==block}
        hits={r['cache_hit'] for r in group.values()}
        status='Gradle cache miss' if hits=={'miss'} else 'Gradle cache hit' if hits=={'true'} else 'Mixed cache states'
        svg.append(f'<rect x="24" y="{top}" width="1072" height="27" rx="5" fill="#EBF0F6"/>')
        label(38,top+19,block+'    /    '+status,15,True)
        for v in range(6):
            x=200+144*v
            svg.append(f'<path d="M{x} {top+28}v140" stroke="#D7DFE7"/>')
        for j,name in enumerate(STYLES):
            if name not in group:
                continue
            r=group[name]
            y=top+38+35*j
            label(38,y+15,'Firebase' if name=='Third-Party' else name)
            x=200
            for key,color in zip(('pre_s','window_s','post_s'),colors):
                duration=r[key]
                w=scale*duration
                svg.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="22" fill="{color}"><title>{key} = {duration}</title></rect>')
                if w>=47:
                    label(x+w/2,y+16,duration,14,True,'#FFFFFF','middle')
                x+=w
            label(1053,y+16,r['run_s'],16,True,align='end')
    label(30,height-54,'Firebase assembles APKs before invocation. The other styles build inside the invocation step.',16,True)
    label(30,height-26,'All bars use the same scale. The invocation window includes setup or remote processing and does not isolate test code.',15)
    (ROOT/'timeline.svg').write_text('\n'.join(svg+['</g>','</svg>','']),encoding='utf-8')


def details(rows):
    cases, jobs, steps = [], [], []
    images = json.loads((ROOT/'runner_images.json').read_text())
    for r in rows:
        rid = r['run_id']
        key = {k: r[k] for k in ('order','run_id','style','repetition')}
        record = json.loads((ROOT / 'telemetry' / f'{rid}.json').read_text())
        evidence = json.loads((ROOT / 'evidence' / f'{rid}.json').read_text())
        for c in evidence['cases']:
            cases.append(dict(**key, **c))
        for idx, j in enumerate(sorted(record['jobs'],key=lambda x: x['started_at'])):
            job = dict(**key,job_id=j['id'],job_name=j['name'])
            image = images[str(j['id'])]
            if idx == 0 and image['version'] != evidence['runner_image'].split()[-1]:
                raise ValueError('Runner evidence disagrees with job log')
            jobs.append(dict(**job,runner_os=image['os'],runner_image=image['version'],
                             started_at=j['started_at'],completed_at=j['completed_at'],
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
            '![Elapsed seconds by round and execution style](timeline.svg)','',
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
        page.extend(['','## Round-by-round results','',
                     'Each row shows end-to-end workflow time in seconds. Cache states come from the study runs. Round and cache state change together, so these differences cannot be attributed to caching alone.',
                     '', '| Style | R1 | R2 | R3 |','| --- | ---: | ---: | ---: |'])
        for style in STYLES:
            values = [str(r['run_s']) for r in rows if r['style']==style]
            page.append('| '+style+' | '+' | '.join(values)+' |')
        page.extend(['','All 12 workflow runs completed successfully on their first attempts. Each matched the same 20 executed method IDs and one skipped class. The three Firebase runs used distinct matrix IDs. Individual unknown statuses are retained even when the matrix reports a pass.'])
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
    page.extend(['','## Environment checks','',
                 'The [runner image inventory](runner_images.json) transcribes the Image and Version fields in the Runner Image group of each GitHub job log. The values for the first job of each run also match its uploaded evidence.'])
    versions = sorted(set(r['runner_image'].split()[-1] for r in rows))
    for version in versions:
        names = [r['style']+' '+r['repetition'] for r in rows if r['runner_image'].split()[-1]==version]
        page.append(f'\n- `{version}` for '+', '.join(names))
    page.append('\nRunner scheduling and runner versions may affect elapsed time. Keep all observations and inspect the timestamps alongside the runner versions.')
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
    timeline(records)
    summary(records)
    with (ROOT/'SHA256SUMS').open('w',encoding='utf-8') as f:
        for p in sorted(ROOT.rglob('*')):
            if p.is_file() and p.name!='SHA256SUMS':
                print(sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(ROOT).as_posix(),file=f)
