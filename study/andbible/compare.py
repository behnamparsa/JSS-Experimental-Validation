#!/usr/bin/env python3
"""Rebuild the AndBible comparison offline. Run from the repository root."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from check_evidence import review, check_cases, MAX_ARCHIVE, SOURCE, REPOSITORY
from export_run import ROOT

REVISION = '9c293ca987cde8bb551298ac1d90ba596aa4814b'
BLOCKS = [('Community','GMD','Firebase','Custom'), ('GMD','Firebase','Custom','Community'),
          ('Firebase','Community','Custom','GMD')]
PLAN = [(style, f'R{i}') for i, block in enumerate(BLOCKS, 1) for style in block]
LABELS = {'Firebase':'Third-Party', 'Community':'Community', 'Custom':'Custom', 'GMD':'GMD'}
STYLES = [LABELS[s] for s in BLOCKS[0]]
END = 'Run instrumentation tests'
KVM = 'Enable KVM for the emulator'
BUILD = 'Build the same debug variant and its full instrumentation suite'
COLUMNS = ('run_s','before_job_s','job_s','after_job_s','pre_s','window_s','post_s',
           'implementation_s','cache_restore_s','cache_save_s','handoff_s','assembly_s')


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def seconds(left, right):
    return int((datetime.fromisoformat(right.replace('Z', '+00:00')) -
                datetime.fromisoformat(left.replace('Z', '+00:00'))).total_seconds())


def attach(snapshot, archive):
    """Check a downloaded ZIP and store only the structured evidence for review."""
    obj = json.loads(snapshot.read_text())
    run = obj['run']
    title, style, slot = run['display_title'].split(' / ')
    selected = [a for a in obj['artifacts'] if str(a['id']) == str(obj['registry']['artifact_id'])]
    if len(selected) != 1 or not archive.is_file():
        print('Evidence unavailable. Review the telemetry before proceeding.')
        return
    require(archive.stat().st_size <= MAX_ARCHIVE,'Evidence archive too large')
    blob = archive.read_bytes()
    digest = 'sha256:' + sha256(blob).hexdigest()
    require(digest == selected[0]['digest'] and len(blob) == selected[0]['size_in_bytes'],
            'Evidence artifact digest/size mismatch')
    check = review(blob, style=style, slot=slot, run_id=run['id'],
                   workflow_sha=run['head_sha'], source_sha=SOURCE)
    check.update(run_id=run['id'], artifact_digest=digest, artifact_id=selected[0]['id'])
    dest = ROOT/'evidence'/snapshot.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        require(json.loads(dest.read_text()) == check, 'Conflicting evidence')
    else:
        dest.write_text(json.dumps(check, indent=2) + '\n')


def get_times(run, jobs, firebase):
    """Compute the study's elapsed times and a supplementary implementation interval."""
    ordered = sorted(jobs, key=lambda job: job['started_at'])
    require(len(ordered) == (2 if firebase else 1), 'Unexpected job count')
    steps = [s for j in ordered for s in j['steps'] if s['conclusion'] != 'skipped']
    def step(name):
        match = [s for s in steps if s['name'] == name]
        require(len(match)==1, 'Expected exactly one step named ' + name)
        return match[0]
    def duration(s):
        return seconds(s['started_at'],s['completed_at'])
    start, end = run['run_started_at'], run['updated_at']
    first = ordered[0]['started_at']
    last = max(job['completed_at'] for job in ordered)
    test = step(END)
    prep = step(BUILD if firebase else KVM)
    restore = step('Cache Gradle dependencies within this style')
    saves = [s for s in steps if s['name']=='Post Cache Gradle dependencies within this style']
    require(all(s['status']=='completed' and s['conclusion']=='success' for s in steps),
            'A step is incomplete or failed')
    require(prep in ordered[0]['steps'] and test in ordered[-1]['steps'] and
            restore in ordered[0]['steps'] and seconds(restore['completed_at'],prep['started_at'])>=0
            and seconds(prep['completed_at'],test['started_at'])>=0, 'Unexpected step order or job')
    for job in ordered:
        for s in job['steps']:
            if s['conclusion']!='skipped':
                require(duration(s)>=0 and seconds(job['started_at'],s['started_at'])>=0 and
                        seconds(s['completed_at'],job['completed_at'])>=0, 'Step outside job interval')
    finish = test['completed_at']
    # Assembly and the remote device invocation are assigned to the same style.
    # Job, step and implementation intervals overlap and must never be added together.
    result = dict(run_s=seconds(start,end), before_job_s=seconds(start,first),
                  job_s=seconds(first,last), after_job_s=seconds(last,end),
                  pre_s=seconds(start,test['started_at']), window_s=duration(test),
                  post_s=seconds(finish,end), implementation_s=seconds(prep['started_at'],finish),
                  cache_restore_s=duration(restore), cache_save_s=sum(map(duration, saves)),
                  handoff_s=seconds(ordered[0]['completed_at'],ordered[1]['started_at']) if firebase else 0,
                  assembly_s=duration(prep) if firebase else None)
    if firebase:
        result['remote_job_s']=duration(ordered[1])
        result['build_job_s']=duration(ordered[0])
        require(result['build_job_s'] + result['handoff_s'] + result['remote_job_s']==result['job_s'],
                'Nonadditive Firebase jobs')
    for keys in [('before_job_s','job_s','after_job_s'),('pre_s','window_s','post_s')]:
        require(sum(result[k] for k in keys)==result['run_s'],'Nonadditive timeline')
    require(min(x for x in result.values() if x is not None)>=0 and
            0 < result['window_s'] <= result['implementation_s'] <= result['job_s'] <= result['run_s'],
            'Invalid timing boundary. Inspect the GitHub timestamps.')
    result['window_pct'] = round(100*result['window_s']/result['run_s'], 2)
    return result


def measure(obj):
    run, jobs, reg = obj['run'], obj['jobs'], obj['registry']
    rid = run['id']
    project, style, rep = run['display_title'].split(' / ')
    require(project == 'AndBible' and (style,rep) in PLAN, 'Unexpected workflow title')
    wf = '.github/workflows/andbible-study-'+style.lower()+'.yml'
    require(run['path'] == wf and run['head_sha']==REVISION and run['head_branch']=='main'
            and run['event']=='workflow_dispatch' and run['run_attempt']==1
            and run['status']=='completed' and reg['workflow_repository']==REPOSITORY
            and reg['source_commit']==SOURCE and str(rid)==reg['run_id']
            and reg['style']==LABELS[style] and reg['repetition']==rep and reg['phase']=='study',
            'Run or registry identity mismatch')
    firebase = style == 'Firebase'
    dest = ROOT/'evidence'/f'{rid}.json'
    ev = json.loads(dest.read_text()) if dest.is_file() else {}
    items = [a for a in obj['artifacts'] if a['name']==f'andbible-{style.lower()}-{rep}-{rid}']
    if ev:
        require(len(items)==1 and items[0]['digest']==ev['artifact_digest']
                and items[0]['id']==ev['artifact_id'] and ev['run_id']==rid,
                'Unlinked evidence')
    row = dict(order=PLAN.index((style,rep))+1, repetition=rep, style=LABELS[style],
               run_id=rid, conclusion=run['conclusion'], workload_match=ev.get('workload_match',False),
               test_result=ev.get('verdict','unverified'), cache_hit=ev.get('cache_hit',''),
               runner_image=ev.get('runner_image',''), matrix_id=ev.get('matrix_id',''),
               started_at=run['run_started_at'], updated_at=run['updated_at'], review='pending')
    issues = list(ev.get('issues',[]))
    if not ev.get('ok') or not ev.get('workload_match') or ev.get('verdict') not in ('passed','aggregate_passed'):
        issues.append('Unverified or failed evidence')
    if ev.get('ok'):
        recheck = dict(issues=[], cases=[], verdict='unverified', matrix_outcome=ev.get('matrix_outcome'))
        check_cases(recheck, ev, firebase)
        if recheck['issues'] or recheck['verdict'] != ev.get('verdict'):
            issues.append('Recheck the saved case records')
    required_jobs = {'Build AndBible APKs', 'Firebase Test Lab / AndBible / API 31'} if firebase else {f'AndBible / {style} / API 31'}
    if run['conclusion']!='success' or len(jobs)!=len(required_jobs) or {j['name'] for j in jobs}!=required_jobs or not all(
            j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==REVISION and
            j['status']=='completed' and j['conclusion']=='success' for j in jobs):
        issues.append('Check the run and job outcomes')
    try:
        row.update(get_times(run, jobs, firebase))
    except (ValueError, IndexError, TypeError, KeyError, AttributeError) as err:
        issues.append('Timing review: '+str(err))
    row['review'] = 'matched' if not issues else ' | '.join(issues)
    return row


def write_table(name, rows):
    with (ROOT/name).open('w',newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows):
    output=[]
    for style in STYLES:
        sub=[r for r in rows if r['style']==style]
        if not sub:
            continue
        g=dict(style=style,n=len(sub))
        for key in (*COLUMNS,'window_pct'):
            values=[s[key] for s in sub if s.get(key) is not None]
            if values:
                g['median_'+key]=median(values)
                if key in ('run_s','window_s','implementation_s'):
                    g['min_'+key],g['max_'+key]=min(values),max(values)
        output.append(g)
    return output


def analysis(latest=False):
    (ROOT/'summary.csv').unlink(missing_ok=True)
    files=sorted((ROOT/'telemetry').glob('*.json'))
    require(files, 'No measured snapshots available')
    rows=sorted((measure(json.loads(p.read_text())) for p in files),key=lambda r:r['order'])
    require([r['order'] for r in rows]==list(range(1,len(rows)+1)), 'Unexpected order or duplicate slot')
    require(len(set(r['run_id'] for r in rows))==len(rows),'Duplicate measured run')
    matrices=[r['matrix_id'] for r in rows if r['matrix_id']]
    require(len(matrices)==len(set(matrices)), 'Duplicate Firebase matrix')
    for prev,cur in zip(rows, rows[1:]):
        require(seconds(prev['updated_at'],cur['started_at'])>=0,'Overlapping study runs')
    write_table('timing.csv',rows)
    for r in rows[-1:] if latest else rows:
        print({k:v for k,v in r.items() if k not in ('started_at','updated_at')})
    require(all(r['review']=='matched' for r in rows),'Manual review required. Keep the original attempt.')
    if len(rows)==len(PLAN):
        write_table('summary.csv',summarize(rows))
        print('12 verified measurements. Technical repetitions of one project.')
    else:
        print(len(rows),'of 12 recorded. Incomplete, no final comparison.')
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--latest',action='store_true')
    parser.add_argument('--attach',nargs=2,metavar=('RUN_ID','ARTIFACT_ZIP'))
    args=parser.parse_args()
    if args.attach:
        rid, name=args.attach
        require(rid.isdigit(),'Expected numeric run ID')
        attach(ROOT/'telemetry'/(rid+'.json'),Path(name))
    analysis(args.latest)
