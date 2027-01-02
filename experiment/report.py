"""Build offline tables for the 24 planned upstream dispatches and 36 API entries."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import median
import re
from tempfile import TemporaryDirectory
import zipfile
import zlib

import archive
from verify import expected, verify

REF = Path(archive.__file__).parent
PLAN = json.loads((REF / 'plan.json').read_text())
NAMES = {'migration': 'MigrationCodelab', 'aegis': 'Aegis'}
BASE = 'https://github.com/' + archive.REPO
MAX = 32 * 1024 ** 2
# Tracked link targets at the source revision pinned in plan.json.
FIXTURES = {
    'app/src/test/java/com/beemdevelopment/aegis/vectors/VaultEntries.java':
        '290d6ff545bcbddc5d174a6ad016935002ce6383',
    'app/src/test/resources/com/beemdevelopment/aegis/importers/aegis_encrypted.json':
        '39b09604334c6f939657e41a1b37be9f197772a6',
    'app/src/test/resources/com/beemdevelopment/aegis/importers/aegis_plain.json':
        'd473216c742ffba8b7f87c82fe0bcd141d8ece37',
}
ERRORS = (ValueError, KeyError, TypeError, OSError, AttributeError, EOFError, IndexError,
          RecursionError, RuntimeError, zipfile.BadZipFile, zlib.error)


def require(condition, label='Inconsistent evidence'):
    if not condition:
        raise ValueError(label)


def unique(items):
    data = dict(items)
    require(len(data) == len(items))
    return data


def check(data, **fields):
    require(all(type(data[k]) is type(v) and data[k] == v for k, v in fields.items()))


def doc(raw):
    data = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(data, dict))
    return data


def content(path, artifact):
    """Read only bounded allowlisted entries. Never use a ZIP pathname on disk."""
    require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size == artifact['size_in_bytes'] <= MAX)
    raw = path.read_bytes()
    require('sha256:' + sha256(raw).hexdigest() == artifact['digest'])
    files = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(z.infolist()) <= 512 and len(z.namelist()) == len(set(z.namelist())))
        for info in z.infolist():
            name = info.filename.removeprefix('evidence/')
            require('..' not in name.split('/') and not name.startswith('/') and '\\' not in name)
            if name.endswith('.xml'):
                require('/androidTest-results/' in name and info.file_size <= 10_000_000)
            elif name in ('identity.json', 'cases.json', 'firebase.json', 'build.json', 'device.txt',
                          'gmd-configured.txt', 'managed-images.txt'):
                require(info.file_size <= 512_000)
            else:
                continue
            require(name not in files and info.file_size + sum(map(len, files.values())) <= MAX)
            files[name] = z.read(info)
    return files


def identity(data, row):
    key = row['project']
    ref = doc((REF / 'upstream' / (NAMES[key] + '.json')).read_bytes())
    check(data, project=key, api=row['api'], source=ref['upstream'], revision=ref['commit'],
          test_tree=ref['test_tree_sha'], original_workflow=ref['workflow_blob'], file_count=len(ref['files']),
          files_identical=True, run_id=str(row['run_id']), controller_sha=row['controller_sha'],
          repetition=row['repetition'], attempt='1')
    require(ref['commit'] == row['source_sha'] and ref['upstream'] == PLAN[key]['source'])
    if key == 'aegis':
        links = data['linked_fixtures']
        targets = unique([(link['target'], link['target_blob']) for link in links])
        require(targets == FIXTURES and all(link['path'] == link['target'].replace(
            '/src/test/', '/src/androidTest/').replace('/importers/', '/') for link in links))
        row['fixture_targets'] = targets
    if data.get('runner_image'):
        require(re.fullmatch(r'[0-9.]{1,40}', data['runner_image']))
        row['runner_image'] = data['runner_image']
    row['source_verified'] = True


def case_rows(report, row, cloud):
    ref = expected(row['project'])
    require(isinstance(report['cases'], list) and len(report['cases']) <= 512)
    cases = []
    for raw in report['cases']:
        name, status = raw['id'], raw['status']
        require(status in ('passed', 'failed', 'error', 'skipped', 'unknown'))
        item = dict(id=name if name in ref else 'unexpected', status=status)
        value = raw.get('elapsedTime' if cloud else 'reported_seconds')
        if cloud and isinstance(value, str) and re.fullmatch(r'\d{1,6}(?:\.\d{1,9})?s', value):
            value = float(value[:-1])
        if cloud and isinstance(value, dict) and value and value.keys() <= {'seconds','nanos'}:
            seconds, nanos = str(value.get('seconds',0)), value.get('nanos',0)
            if re.fullmatch(r'[0-9]{1,6}', seconds) and type(nanos) is int and 0 <= nanos < 1_000_000_000:
                value = round(int(seconds) + nanos / 1_000_000_000, 9)
        if type(value) in (int, float) and 0 <= value < 1_000_000:
            item['reported_seconds'] = value
        cases.append(item)
    counts = Counter(x['status'] for x in cases)
    match = not counts['skipped'] and Counter(x['id'] for x in cases) == ref
    row.update(cases=cases, counts=dict(counts), workload_match=match)
    if counts['failed'] or counts['error']:
        row['verdict'] = 'failed'
    check(report, workload_match=match, counts=dict(counts))


def emulator(files, row):
    key, level = row['project'], row['api']
    with TemporaryDirectory() as directory:
        for n, (name, raw) in enumerate(sorted(files.items())):
            if name.endswith('.xml'):
                (Path(directory) / f'{n}.xml').write_bytes(raw)
        parsed = verify(key, directory)
    case_rows(parsed, row, False)
    report = doc(files['cases.json'])
    def pairs(obj):
        return Counter((x['id'], x['status']) for x in obj['cases'])
    require(not parsed['issues'] and pairs(report) == pairs(parsed))
    check(report, project=key, issues=[], workload_match=row['workload_match'], counts=row['counts'],
          verdict=parsed['verdict'])
    row['xml_match'] = True
    row['verdict'] = parsed['verdict']
    aegis = key == 'aegis'
    abi = 'x86_64' if aegis else 'x86'
    if row['style'] == 'Custom':
        require(files['device.txt'].decode().splitlines()[:4] == [
            'api_level=' + level, 'abi=' + abi, 'device_profile=' + ('pixel_3a' if aegis else 'default'),
            f'image=system-images;android-{level};default;{abi}'])
        row.update(abi=abi, abi_basis='device')
    elif row['style'] == 'GMD':
        settings = unique([x.split('=', 1) for x in files['gmd-configured.txt'].decode().splitlines()])
        check(settings, project=key, api_level=level, system_image_source='aosp', animationsDisabled='true',
              device='Pixel 3a' if aegis else 'Pixel 3', require64Bit=str(aegis).lower(),
              runner='com.beemdevelopment.aegis.AegisTestRunner' if aegis else 'androidx.test.runner.AndroidJUnitRunner')
        images = files.get('managed-images.txt', b'').decode()
        found = set(re.findall(r'(?m)^abi\.type\s*=\s*(\S+)', images))
        if found:
            require(len(found) == 1 and found <= ({abi} if aegis else {'x86', 'x86_64'}))
            row.update(abi=found.pop(), abi_basis='AVD configuration')
    else:
        row.update(abi=abi, abi_basis='workflow setting')


def firebase(files, row):
    key, level, slot, rid = row['project'], row['api'], row['repetition'], str(row['run_id'])
    path = f'results/{key}/upstream-v1/api-{level}/{slot}/{rid}-1'
    common = dict(project_key=key, api_level=level, slot=slot, series='upstream-v1', results_dir=path,
                  source_sha=row['source_sha'], controller_sha=row['controller_sha'])
    device = dict(androidModelId='MediumPhone.arm', androidVersionId=level, locale='en', orientation='portrait')
    build = doc(files['build.json'])
    check(build, **common, source=PLAN[key]['source'], controller=archive.REPO, run_id=rid, attempt='1',
          phase='study', variant='debug', device=device)
    hashes = {k: build['sha256'][k] for k in ('app.apk', 'test.apk')}
    require(len(set(hashes.values())) == 2 and all(re.fullmatch('[a-f0-9]{64}', h) for h in hashes.values()))
    row['apk_sha256'] = hashes
    report = doc(files['firebase.json'])
    check(report, **common, github_run_id=rid)
    mid = report['matrix_id']
    require(re.fullmatch(r'matrix-[A-Za-z0-9_-]{1,80}', mid))
    row['matrix_id'] = mid
    if report.get('outcome') in ('SUCCESS', 'FAILURE', 'ERROR', 'INCONCLUSIVE', 'FLAKY', 'SKIPPED'):
        row['matrix_outcome'] = report['outcome']
    check(report, state='FINISHED', execution_state='FINISHED', execution_count=1, device=device)
    require(re.fullmatch(re.escape(mid) + r'_execution-[A-Za-z0-9_-]{1,80}', report['execution_id']))
    row.update(abi='arm64-v8a', abi_basis='Test Lab model', execution_id=report['execution_id'])
    case_rows(report, row, True)
    if report['outcome'] == 'FAILURE':
        check(report, aggregate_success=False, review='review_required')
        require(row['workload_match'] and report['cli_exit_code'] != 0 and
                any(c['status'] in ('failed','error') for c in row['cases']))
        row['verdict'] = 'failed'
        return
    check(report, outcome='SUCCESS', cli_exit_code=0, aggregate_success=True, review='matched')
    require(row['workload_match'] and set(row['counts']) <= {'unknown', 'passed'})
    if row['counts'].get('unknown'):
        check(report, cli_pass_total_matches=True)
        row['verdict'] = 'aggregate_passed'
    else:
        row['verdict'] = 'passed'


def evidence(snapshot, level, directory, incoming):
    rid, sha = snapshot['run']['id'], snapshot['run']['head_sha']
    key, slot, style = archive.TITLE.fullmatch(snapshot['run']['display_title']).groups()
    cloud = style == 'Firebase'
    names = ([f'upstream-source-{level}-{rid}', f'upstream-{key}-matrix-api-{level}-{slot}-{rid}'] if cloud else
             [f'upstream-{key}-{style}-{slot}-api-{level}-{rid}'])
    cached = directory / 'evidence' / f'{rid}-{level}.json'
    header = dict(project=key, repetition=slot, style=style, run_id=rid, api=level,
                  controller_sha=sha, source_sha=PLAN[key]['revision'])
    if cached.exists():
        old = doc(cached.read_bytes())
        check(old, **header)
        for a in old['artifacts']:
            require(a in snapshot['artifacts'] and a['name'] in names)
        if not incoming or not all((incoming / str(rid) / (n + '.zip')).is_file() for n in names):
            if old['source_verified'] and old['workload_match'] and not old['issues']:
                require(sorted(a['name'] for a in old['artifacts']) == sorted(names))
                require(Counter(c['id'] for c in old['cases']) == expected(key))
                counts = Counter(c['status'] for c in old['cases'])
                require(dict(counts) == old['counts'])
                if old['verdict'] in ('passed', 'aggregate_passed'):
                    require(set(counts) <= ({'passed', 'unknown'} if cloud else {'passed'}))
                    require(old['verdict'] == ('aggregate_passed' if counts['unknown'] else 'passed'))
                    require(old['matrix_outcome']=='SUCCESS' if cloud else old['xml_match'] is True)
                    if key == 'aegis':
                        require(old['fixture_targets'] == FIXTURES)
            return old
    row = dict(**header, artifacts=[], issues=[], source_verified=False, workload_match=False, cases=[],
               counts={}, verdict='unverified', xml_match=None, matrix_id='', matrix_outcome='',
               abi='', abi_basis='', runner_image='')
    for name in names:
        try:
            artifact, = [a for a in snapshot['artifacts'] if a['name'] == name]
            if not incoming:
                raise FileNotFoundError()
            files = content(incoming / str(rid) / (name + '.zip'), artifact)
            row['artifacts'].append(artifact)
        except ERRORS:
            row['issues'].append('Missing or invalid artifact ' + name)
            continue
        if not cloud or name.startswith('upstream-source-'):
            try:
                identity(doc(files['identity.json']), row)
            except ERRORS:
                row['issues'].append('Source identity mismatch or unavailable')
        if name.startswith('upstream-source-'):
            continue
        try:
            (firebase if cloud else emulator)(files, row)
        except ERRORS:
            row['issues'].append('Invalid or incomplete matrix evidence' if cloud else 'Invalid or incomplete emulator evidence')
    if row['artifacts']:
        cached.parent.mkdir(exist_ok=True)
        if cached.exists():
            require(all(a in row['artifacts'] for a in old['artifacts']), 'Retain existing evidence')
        cached.write_text(json.dumps(row, indent=2, allow_nan=False) + '\n')
    return row


def dispatch(run):
    project, rep, style = archive.TITLE.fullmatch(run['display_title']).groups()
    workflow = archive.FIREBASE if style == 'Firebase' else f'.github/workflows/{NAMES[project]}-{style}.yml'
    check(run, event='workflow_dispatch', head_branch='main', run_attempt=1, path=workflow)
    require(type(run['id']) is int and run['id'] > 0 and re.fullmatch('[a-f0-9]{40}', run['head_sha']))
    return project, rep, style


def event(run, reason):
    project, rep, style = dispatch(run)
    require(run['status'] in ('queued', 'in_progress', 'completed', 'pending', 'waiting', 'requested'))
    return dict(project=project, repetition=rep, style=style, run_id=run['id'],
                url=f"{BASE}/actions/runs/{run['id']}/attempts/1", excluded=bool(reason), reason=reason,
                controller_sha=run['head_sha'], source_sha=PLAN[project]['revision'],
                created_at=run.get('created_at'), run_started_at=run.get('run_started_at'),
                updated_at=run.get('updated_at'), workflow='awaiting snapshot' if run['status']=='completed' else run['status'])


def step_ok(job, name):
    rows = [s for s in job.get('steps', []) if s['name'] == name and s['conclusion'] != 'skipped']
    return len(rows) == 1 and rows[0]['conclusion'] == 'success' and rows[0]['status'] == 'completed'


def measured(snapshot, directory, incoming, reason):
    run, jobs = snapshot['run'], snapshot['jobs']
    project, slot, style = dispatch(run)
    cloud = style == 'Firebase'
    check(snapshot, project=project, repetition=slot, style='Third-Party' if cloud else style)
    check(run, status='completed')
    require(run['conclusion'] in ('success','failure','cancelled','timed_out','neutral','skipped',
                                  'action_required','stale','startup_failure'))
    rid = run['id']
    prefix = NAMES[project] + ' / '
    active = [j for j in jobs if j['conclusion'] != 'skipped']
    for job in jobs:
        check(job, run_id=rid, head_sha=run['head_sha'], run_attempt=1)
        for item in [job, *job['steps']]:
            require(item['duration_s'] == archive.elapsed(item['started_at'], item['completed_at']),
                    'Incorrect elapsed time in job or step')
    by_id = unique([(j['id'], j) for j in active])
    start = min((j['started_at'] for j in active if j['started_at']), default=None)
    builds = [j for j in active if j['name'].removeprefix(prefix) == 'build']
    timing = archive.times(run, jobs, project, cloud)
    require(timing == snapshot['timing'], 'Snapshot timing disagreement')
    details = timing.pop('by_api')
    if all(timing[k] is not None for k in ('before_job_s','job_s','after_job_s')):
        require(timing['run_s'] == timing['before_job_s'] + timing['job_s'] + timing['after_job_s'])
    row = event(run, reason)
    row.update(workflow=run['conclusion'], build=builds[0]['conclusion'] if len(builds)==1 else 'unknown',
               first_job_at=start, **timing)
    results = []
    for level, times in details.items():
        ev = evidence(snapshot, level, directory, incoming)
        issues = list(ev['issues'])
        prep = by_id.get(times['preparation_job_id'], {})
        job = by_id.get(times['invocation_job_id'], {})
        api_span = archive.elapsed(prep.get('started_at'), job.get('completed_at'))
        if api_span is None:
            issues.append('Incomplete API job span')
        inv_name = 'Run instrumentation tests' if project == 'migration' else 'Tests'
        inv = [s for s in job.get('steps', []) if s['name'] == inv_name and s['conclusion'] != 'skipped']
        invocation = inv[0]['conclusion'] if len(inv) == 1 else 'missing'
        if not (step_ok(prep, 'Verify upstream workflow, revision and all androidTest files') and
                step_ok(job, inv_name) and job.get('conclusion') == prep.get('conclusion') == 'success' and
                step_ok(prep, 'Verify the source files and identify the two APKs' if cloud else
                        'Verify test sources after execution and compare JUnit method IDs')):
            issues.append('Check preparation, invocation or verification steps')
        if cloud and not all(step_ok(job, name) for name in (
                'Reserve this repetition once', 'Check matrix identity, case IDs and aggregate outcome')):
            issues.append('Check Test Lab submission and review')
        if not (ev['source_verified'] and ev['workload_match'] and ev['verdict'] in ('passed', 'aggregate_passed')):
            issues.append('Matched test failure' if ev['source_verified'] and ev['workload_match']
                          and ev['verdict']=='failed' else 'Source, method set or verdict needs review')
        for total, left, right in [(times['invocation_job_s'],'within_job_pre_s','within_job_post_s'),
                                   (timing['run_s'],'pre_s','post_s')]:
            parts = [times[left], times['window_s'], times[right]]
            if any(p is None for p in parts) or sum(parts) != total:
                issues.append('Missing or inconsistent interval')
                break
        entry = {k: v for k, v in ev.items() if k not in ('cases','artifacts','issues','counts','apk_sha256','fixture_targets')}
        entry.update(excluded=bool(reason), reason=reason, workflow=row['workflow'], invocation=invocation,
                     api_job_span_s=api_span, comparison_api=level != '26', compatibility_probe=(level == '26' and style == 'GMD'),
                     method_records_available=bool(ev['cases']),
                     job_conclusion=job.get('conclusion'), observed=len(ev['cases']), expected=len(expected(project)),
                     issues=' | '.join(issues), verified=not issues,
                     **{status: ev['counts'].get(status, 0) for status in ('passed','failed','error','unknown','skipped')},
                     **times)
        results.append((entry, ev['cases']))
    return row, results


def write_table(path, rows, defaults):
    fields = list(dict.fromkeys([*defaults.split(), *(k for row in rows for k in row)]))
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
            return "'" + value
        return int(value) if type(value) is float and value.is_integer() else value
    with path.open('w', newline='', encoding='utf-8') as f:
        out = csv.DictWriter(f, fields, lineterminator='\n')
        out.writeheader()
        for row in rows:
            out.writerow({k: safe(v) for k,v in row.items()})


def summaries(project, workflows, devices):
    """Keep a denominator for each interval and scope, including zero observations."""
    rows = []
    reference = [w for w in workflows if w['project'] == project]
    for style in ('Community', 'GMD', 'Custom', 'Firebase'):
        observed = [w for w in reference if w['style'] == style]
        run_ids = {w['run_id'] for w in observed}
        for api in ['workflow', *PLAN[project]['api_levels']]:
            if api == 'workflow':
                sample, outcome, flag = observed, 'workflow', 'all_verified'
                metrics = ('run_s','before_job_s','job_s')
            else:
                sample = [d for d in devices if d['run_id'] in run_ids and d['api'] == api]
                outcome, flag = 'invocation', 'verified'
                metrics = ('window_s','invocation_job_s','api_job_span_s')
            row = dict(project=project, style=style, scope=api, planned=3, completed_snapshots=len(sample),
                       successful=sum(x[outcome] == 'success' for x in sample),
                       verified=sum(x[flag] for x in sample))
            for metric in metrics:
                values = [x[metric] for x in sample if x[flag] and x.get(metric) is not None]
                row['n_' + metric] = len(values)
                if values:
                    for fn in (min, median, max):
                        row[fn.__name__ + '_' + metric] = fn(values)
            rows.append(row)
    return rows


def read_optional(path, fallback):
    return json.loads(path.read_text(), object_pairs_hook=unique) if path.exists() else fallback


def show(n):
    return f'{n:g}' if n is not None else '—'


def runlink(row):
    return f"[{row['run_id']}]({row['url']})"


def report(root, incoming=None):
    root.mkdir(parents=True, exist_ok=True)
    exclusions = read_optional(root / 'exclusions.json', {})
    pending = read_optional(root / 'pending.json', [])
    if isinstance(pending, dict):
        pending = pending['workflow_runs']
    by_slot, by_id, by_run, snapshots = defaultdict(list), {}, {}, {}
    devices, cases, job_rows, step_rows = [], [], [], []
    for project in NAMES:
        directory = root / (project + '-v1')
        directory.mkdir(exist_ok=True)
        for file in sorted((directory / 'telemetry').glob('*.json')):
            snap = doc(file.read_bytes())
            rid = snap['run']['id']
            require(str(rid)==file.stem and rid not in by_id and snap['project']==project, 'Unexpected snapshot')
            row, results = measured(snap, directory, incoming, exclusions.get(str(rid), ''))
            by_id[rid] = row
            snapshots[rid] = snap
            by_run[rid] = {entry['api']: entry for entry, _ in results}
            common = {k: row[k] for k in ('project','repetition','style','run_id','excluded')}
            for entry, methods in results:
                devices.append(entry)
                cases.extend(dict(**common, api=entry['api'], **c) for c in methods)
            for job in snap['jobs']:
                job_rows.append(dict(**common, **{k:v for k,v in job.items() if k not in ('steps', 'run_id')}))
                step_rows.extend(dict(**common, job_id=job['id'], job_name=job['name'], **s) for s in job['steps'])
    for run in pending:
        if run['id'] not in by_id:
            by_id[run['id']] = event(run, exclusions.get(str(run['id']), ''))
    for row in by_id.values():
        if not row['excluded']:
            by_slot[row['project'],row['repetition'],row['style']].append(row)
    matrices = Counter(d['matrix_id'] for d in devices if d['matrix_id'])
    for d in devices:
        if matrices[d['matrix_id']] > 1:
            d.update(verified=False, issues=(d['issues']+' | Duplicate Test Lab matrix').strip(' |'))
    planned = [(p, r, s) for p in NAMES for r, styles in PLAN[p]['rounds'].items() for s in styles]
    progress, complete, duplicate, failed = [], [], [], []
    counts = Counter()
    for order, key in enumerate(planned, 1):
        p, rep, style = key
        rows = by_slot[key]
        if len(rows) != 1:
            (duplicate if rows else progress).append(key)
        for row in rows:
            rid = row['run_id']
            row['order_in_project'] = (order - 1) % 12 + 1
            row['duplicate'] = len(rows)>1
            if rid not in snapshots:
                if len(rows) == 1:
                    progress.append(key)
                continue
            valid = [e for e in by_run[rid].values() if e['verified']]
            row['verified_api_entries'] = len(valid)
            row['all_verified'] = (row['workflow'] == 'success' and row['build']=='success'
                                   and len(valid)==len(PLAN[p]['api_levels']) and not row['duplicate'])
            if not row['all_verified']:
                failed.append(row)
            if len(rows)==1:
                complete.append(row)
                counts['verified'] += row['all_verified']
                counts['success'] += row['workflow']=='success'
                counts['entries'] += len(valid)
    excluded = [r for r in by_id.values() if r['excluded']]
    all_rows = list(by_id.values())
    lines = ['# Android instrumentation results from upstream workflows', '',
             f"**{len(complete)} of {len(planned)} planned workflow slots** have one completed snapshot. "
             f"GitHub reported {counts['success']} successful workflows. "
             f"**{counts['verified']}** also passed all evidence checks. "
             f"Verified passing instrumentation outcomes cover **{counts['entries']} of 36** planned API entries.", '',
             f"**{sum(d['source_verified'] and d['workload_match'] and not d['excluded'] for d in devices)} of 36** API entries matched the source and expected test methods. "
             "A matching test set can still produce a failure. Keep the failed and unstarted entries in the denominator for reliability analyses.", '',
             "[Success-only registry on main](https://github.com/behnamparsa/JSS-Experimental-Validation/blob/main/data/run_registry.csv) · "
             "[Inclusion rules](https://github.com/behnamparsa/JSS-Experimental-Validation/blob/main/data/README.md) · "
             "[Workflow changes](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/main/experiment/upstream)", '',
             'Each workflow is one dispatch. MigrationCodelab targets API 26 and 29 in parallel. '
             'Aegis targets API 31, with an independent build that can fail even when instrumentation passes. '
             'Compare MigrationCodelab on API 29. Report API 26 separately, with its GMD job treated as a compatibility probe. '
             'The [protocol](../../experiment/README.md) and [planned order](../../experiment/plan.json) describe this series. '
             'Earlier shared-controller pilots are outside these counts.', '',
             '**Times are in seconds.** Raw runs from GitHub’s workflow start to its last update. '
             'Wait covers the interval before the first active job starts, including any serialization delay and runner scheduling. '
             'Job span runs from the first active job start to the last job finish. It includes handoffs and counts overlapping jobs once. '
             'API columns show the verdict, method count and API job span. The span runs from the start of the API preparation job through the invocation job finish, including any Firebase handoff. It excludes the separate project build job. '
             'The invocation windows in the CSVs are diagnostic only. Firebase assembles APKs outside its invocation window. '
             'No interval isolates time inside test methods. A failed invocation with no method records '
             'may reflect provisioning and contributes no method timing.', '']
    for p, title in NAMES.items():
        path = p + '-v1'
        directory = root/path
        for name, rows, defaults in [
            ('run_registry', all_rows, 'project repetition style run_id url workflow build verified_api_entries all_verified excluded reason'),
            ('api', devices, 'project repetition style run_id api invocation verdict verified workload_match observed expected'),
            ('jobs', job_rows, 'project repetition style run_id id name conclusion duration_s'),
            ('steps', step_rows, 'project repetition style run_id job_id job_name number name conclusion duration_s'),
            ('cases', cases, 'project repetition style run_id api id status reported_seconds excluded')]:
            write_table(directory/(name+'.csv'), [r for r in rows if r['project']==p], defaults)
        levels = PLAN[p]['api_levels']
        summary = summaries(p, complete, devices)
        write_table(directory/'summary.csv', summary, 'project style scope')
        rows = [a for a in summary if a['scope']==('29' if p=='migration' else '31')]
        labels = ('29' if p=='migration' else '31')
        lines.extend([f'## {title}', '',
                      f"[Upstream workflow]({PLAN[p]['upstream']}) · [Methods and files](../../experiment/upstream/{title}.json) · "
                      + ' · '.join(f'[{label}]({path}/{name}.csv)' for label, name in
                                   [('Summary','summary'),('Runs','run_registry'),('API entries','api'),('Jobs','jobs'),('Steps','steps'),('Methods','cases')]), '',
                      '| Round | Style | Run | Workflow | Build | Raw | Wait | Job span | ' + ' | '.join('API '+level for level in levels)+' |',
                      '| --- | --- | --- | --- | --- | ---: | ---: | ---: |' + ' --- |'*len(levels)])
        for key in (k for k in planned if k[0] == p):
            _, rep, style = key
            for row in by_slot[key] or [None]:
                fields = [rep, style]
                if row is None:
                    fields.extend(['—', 'No record'] + ['—']*(4+len(levels)))
                else:
                    rid = row['run_id']
                    fields.extend([runlink(row), row['workflow'].replace('_',' '), row.get('build','—'),
                                   *(show(row.get(k)) for k in ('run_s','before_job_s','job_s'))])
                    for level in levels:
                        entry = by_run.get(rid,{}).get(level)
                        if not entry:
                            fields.append('—')
                            continue
                        verdict = {'aggregate_passed':'Aggregate pass','passed':'Pass','failed':'Fail',
                                   'unverified':'Unverified'}[entry['verdict']]
                        if not entry['verified'] and verdict not in ('Fail', 'Unverified'):
                            verdict += ' (review)'
                        label = f"{verdict} · {entry['observed']}/{entry['expected']} · {show(entry['api_job_span_s'])}"
                        if entry['compatibility_probe'] and not entry['observed'] and entry['invocation'] == 'failure':
                            label = 'Failed · no method records'
                        evidence_path = f"{path}/evidence/{rid}-{level}.json"
                        fields.append(f'[{label}]({evidence_path})' if (root/evidence_path).exists() else label)
                lines.append('| ' + ' | '.join(fields) + ' |')
        lines.extend(['', f'### API {labels} job spans', '',
                      'Includes preparation and device work. The separate build job and the initial queue wait are outside this interval. '
                      'Only verified passing API entries contribute timing. A failed parallel job remains visible in the workflow table. '
                      'Three repetitions provide descriptive comparisons only.', '',
                      '| Style | Verified / completed | Minimum (s) | Median (s) | Maximum (s) |',
                      '| --- | ---: | ---: | ---: | ---: |'])
        for stats in rows:
            values = [stats['style'],f"{stats['verified']} / {stats['completed_snapshots']}"]
            values += [show(stats.get(f'{fn}_api_job_span_s')) for fn in ('min','median','max')]
            lines.append('| ' + ' | '.join(values) + ' |')
        lines.append('')
    lines.extend(['## Review queue', '',
                  f'{len(failed)} completed attempts need review. {len(progress)} planned slots have no completed snapshot. '
                  f'Duplicate slots after exclusions — {len(duplicate)}. Excluded dispatches — {len(excluded)}.', ''])
    lines.extend(['[Gradle rejected API 26 during GMD task creation](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230450690/job/164843398321). The workflow records the supported API 29 job independently. No experimental opt-in or API substitution was used in these 24 runs.', ''])
    finding = defaultdict(list)
    if (root/'cache.csv').exists():
        with (root/'cache.csv').open(newline='') as file:
            for observation in csv.DictReader(file):
                if observation['log_finding'] in ('API 26 unsupported by GMD', 'Robolectric download failure',
                                                  'Robolectric download failure (HTTP 429)'):
                    finding[int(observation['run_id'])].append(observation['log_finding'])
    for row in failed:
        rid = row['run_id']
        errors = [s['name'] for j in snapshots[rid]['jobs'] for s in j['steps'] if s['conclusion']=='failure']
        report_failures = sorted(set(c['id'].split('.')[-1] for c in cases if c['run_id']==rid and
                                     c['status'] in ('failed','error')))
        remarks = list(finding[rid])
        if report_failures:
            remarks.append('Failed methods ' + ', '.join(report_failures))
        reason = '. '.join(remarks) or ', '.join(errors[:3]) or 'Inspect the API evidence and workflow outcome.'
        lines.append(f"- {runlink(row)} · {NAMES[row['project']]} {row['repetition']} {row['style']} · {reason}")
    for key in duplicate:
        lines.append('- Duplicate slot ' + ' / '.join(key) + ' · ' + ', '.join(map(runlink,by_slot[key])))
    if excluded:
        lines.extend(['', '### Excluded attempts', ''])
        for row in excluded:
            lines.append(f"- {runlink(row)} · {NAMES[row['project']]} {row['repetition']} {row['style']} · {row['reason']}")
    lines.extend(['', '## Evidence and reproduction', '',
                  'Checks cover the workflow path and revision, first attempt, source receipt, Android test tree, '
                  'artifact size and SHA-256, invocation and the exact method identities. '
                  'Emulator checks compare the case report with the JUnit XML. '
                  'An aggregate pass on Test Lab preserves unknown individual outcomes in the method table. '
                  'Inspect the API tables for verification issues, matrix IDs, devices and separate timing windows. '
                  'MigrationCodelab enables KVM before checkout, so its KVM-to-end interval includes toolchain setup. '
                  'Upstream caches can be shared across styles. Round alone cannot identify a cache hit.', '',
                  '[Gradle cache observations](cache.csv) come from the build and test preparation job logs. '
                  'A primary hit, a restore-key hit, a reported miss and a restoration of unknown type are distinguished. '
                  'A Gradle home restoration may reuse another job’s cache. Unknown means the log supplied no recognized signal. '
                  'Each row links to its job. Cloud device jobs do not use Gradle. These observations are archived separately from the ZIP-based tables.', '',
                  'Summary CSVs show a separate denominator for every timing measure. '
                  'The workflow row uses fully verified workflows. Each API row counts verified instrumentation '
                  'even if a parallel job failed. Success counts refer to the workflow or invocation step respectively. '
                  'These are descriptive observations with at most three repetitions per style.', '',
                  'The tables follow planned order. Run timestamps give observed order. '
                  'The registry retains exclusions, failures and controller revisions. '
                  'Pending statuses reflect the last imported inventory. A missing record says nothing about submission. '
                  'Review eligibility before statistical analysis.', '',
                  'Rebuild offline with Python 3.11 or later from the results branch using '
                  '`python3 experiment/report.py`. Supply `--incoming DIR` to verify additional evidence. '
                  'Put original evidence ZIPs in one numeric run folder per dispatch, retaining artifact names. '
                  'Snapshots and reviewed case data are sufficient to rebuild the tables after ZIPs expire.', ''])
    (root/'README.md').write_text('\n'.join(lines), encoding='utf-8')
    return dict(completed=len(complete), success=counts['success'], verified=counts['verified'],
                verified_api=counts['entries'], incomplete=len(progress), duplicates=len(duplicate), excluded=len(excluded))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--incoming', type=Path)
    parser.add_argument('--root', type=Path, default=Path('data/upstream'))
    args = parser.parse_args()
    print(report(args.root, args.incoming))
