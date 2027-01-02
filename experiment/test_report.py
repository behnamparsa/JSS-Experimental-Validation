"""Synthetic offline checks. All report and ZIP data stay in a temporary directory."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

import report as r


def timestamp(n):
    return f'2027-01-01T00:00:{n:02}Z'


def job(rid, name, start, names, result='success'):
    steps = [dict(name=n, started_at=timestamp(i), completed_at=timestamp(i+1), duration_s=1,
                  number=i-start, status='completed', conclusion='success') for i,n in enumerate(names, start+1)]
    return dict(id=start, name=name, run_id=rid, run_attempt=1, head_sha='a'*40, status='completed',
                conclusion=result, started_at=timestamp(start), completed_at=timestamp(start+15),
                steps=steps, duration_s=15)


class OfflineReport(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        self.root, self.incoming = base/'data', base/'incoming'
        self.root.mkdir()

    def add(self, rid, project='migration', style='Community', build='success', mismatch=False):
        cloud = style=='Firebase'
        run = dict(id=rid, display_title=f'Upstream / {project} / R1 / {style}', status='completed',
                   head_branch='main', run_attempt=1, event='workflow_dispatch', created_at=timestamp(0),
                   run_started_at=timestamp(1), updated_at=timestamp(59), head_sha='a'*40, conclusion=build,
                   path=r.archive.FIREBASE if cloud else f'.github/workflows/{r.NAMES[project]}-{style}.yml')
        artifacts, jobs = [], [job(rid, 'build', 4, ['Build'], build)]
        folder = self.incoming/str(rid)
        folder.mkdir(parents=True)

        def upload(name, files):
            file = folder/(name+'.zip')
            with zipfile.ZipFile(file, 'w') as z:
                for k, v in files.items():
                    z.writestr(k, v if isinstance(v, str) else json.dumps(v))
            artifacts.append(dict(id=len(artifacts)+1, name=name, digest='sha256:'+sha256(file.read_bytes()).hexdigest(),
                                  size_in_bytes=file.stat().st_size))

        ref = r.doc((r.REF/'upstream'/(r.NAMES[project]+'.json')).read_bytes())
        for offset, api in enumerate(r.PLAN[project]['api_levels']):
            identity = dict(project=project, api=api, source=ref['upstream'], revision=ref['commit'],
                            test_tree=ref['test_tree_sha'], original_workflow=ref['workflow_blob'],
                            file_count=len(ref['files']), files_identical=True, run_id=str(rid), controller_sha='a'*40,
                            repetition='R1', attempt='1')
            if project == 'aegis':
                identity['linked_fixtures'] = [dict(target=t, target_blob=h,
                    path=t.replace('/src/test/','/src/androidTest/').replace('/importers/','/'))
                    for t,h in r.FIXTURES.items()]
            stage = 'test' if project=='aegis' else f'test ({api})'
            inv = 'Tests' if project=='aegis' else 'Run instrumentation tests'
            pre = 'Verify upstream workflow, revision and all androidTest files'
            ids = list(r.expected(project))
            status = 'unknown' if cloud else 'passed'
            cases = dict(cases=[dict(id=i, status=status) for i in ids], counts={status:len(ids)}, workload_match=True)
            if cloud:
                cases['cases'][0]['elapsedTime'] = dict(seconds='1', nanos=200000000)
                jobs.append(job(rid, f'{r.NAMES[project]} / {stage}', 20+offset, [
                    pre,'Build instrumentation APKs','Verify the source files and identify the two APKs']))
                jobs.append(job(rid, f'Firebase ({api})', 39+offset, ['Reserve this repetition once',inv,
                                           'Check matrix identity, case IDs and aggregate outcome']))
                upload(f'upstream-source-{api}-{rid}', {'identity.json':identity})
                common = dict(project_key=project, api_level=api, slot='R1', series='upstream-v1',
                              results_dir=f'results/{project}/upstream-v1/api-{api}/R1/{rid}-1',
                              source_sha=ref['commit'], controller_sha='a'*40,
                              device=dict(androidModelId='MediumPhone.arm', androidVersionId=api,
                                          locale='en', orientation='portrait'))
                receipt = dict(**common, controller=r.archive.REPO, run_id=str(rid), source=ref['upstream'],
                               attempt='1', phase='study', variant='debug', sha256={'app.apk':'a'*64,'test.apk':'b'*64})
                mid = f'matrix-{rid}-{api}'
                remote = dict(**common, **cases, github_run_id=str(rid), matrix_id=mid, state='FINISHED',
                              execution_state='FINISHED', execution_count=1, execution_id=mid+'_execution-1',
                              outcome='SUCCESS', cli_exit_code=0, aggregate_success=True, review='matched',
                              cli_pass_total_matches=True)
                upload(f'upstream-{project}-matrix-api-{api}-R1-{rid}', {'build.json':receipt,'firebase.json':remote})
            else:
                jobs.append(job(rid, stage, 20+offset, ['Enable KVM group perms',pre,inv,
                                'Verify test sources after execution and compare JUnit method IDs']))
                xml = '<testsuite>' + ''.join('<testcase classname="%s" name="%s"/>' % tuple(i.split('#'))
                                              for i in ids) + '</testsuite>'
                if mismatch:
                    cases['cases'][0]['id'] = '=UNTRUSTED'
                upload(f'upstream-{project}-{style}-R1-api-{api}-{rid}', {
                    'evidence/identity.json':identity,
                    'evidence/cases.json':dict(**cases, verdict='passed', issues=[], project=project),
                    'app/build/outputs/androidTest-results/connected/TEST.xml':xml})
        snap = dict(project=project,repetition='R1',style='Third-Party' if cloud else style,run=run,
                    jobs=jobs,artifacts=artifacts,timing=r.archive.times(run,jobs,project,cloud))
        dest = self.root/(project+'-v1')/'telemetry'/f'{rid}.json'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(snap))
        return run

    def test_parallel_windows_cache_and_unknown(self):
        self.add(1)
        self.add(2,style='Firebase')
        summary = r.report(self.root,self.incoming)
        self.assertEqual((summary['verified'],summary['verified_api']), (2,4))
        with (self.root/'migration-v1/cases.csv').open() as file:
            cases = list(csv.DictReader(file))
        with (self.root/'migration-v1/summary.csv').open() as file:
            summary_rows = [line for line in csv.DictReader(file) if line['style']=='Firebase']
        self.assertEqual([x['scope'] for x in summary_rows], ['workflow', '26', '29'])
        self.assertEqual([x['verified'] for x in summary_rows], ['1', '1', '1'])
        self.assertEqual(summary_rows[0]['n_job_s'], '1')
        self.assertEqual(len(cases),52)
        self.assertEqual(sum(c['status']=='unknown' for c in cases),26)
        self.assertEqual(sum(c['reported_seconds']=='1.2' for c in cases),2)
        first = (self.root/'README.md').read_bytes()
        self.assertEqual(r.report(self.root),summary)
        self.assertEqual((self.root/'README.md').read_bytes(),first)

    def test_independent_build_failure(self):
        self.add(3,'aegis',build='failure')
        result = r.report(self.root,self.incoming)
        self.assertEqual((result['verified'],result['verified_api']), (0,1))

    def test_untrusted_evidence(self):
        self.add(4,mismatch=True)
        self.add(5,'aegis')
        next((self.incoming/'5').glob('*.zip')).write_bytes(b'invalid')
        self.assertEqual(r.report(self.root,self.incoming)['verified_api'],0)
        self.assertNotIn('UNTRUSTED',(self.root/'migration-v1/cases.csv').read_text())

    def test_pending_and_excluded(self):
        pending = self.add(10)
        self.add(11)
        pending.update(id=12,status='in_progress',display_title='Upstream / migration / R2 / Community')
        (self.root/'pending.json').write_text(json.dumps([pending]))
        self.assertEqual(r.report(self.root,self.incoming)['duplicates'],1)
        (self.root/'exclusions.json').write_text(json.dumps({'10':'Pre-test failure'}))
        result = r.report(self.root,self.incoming)
        self.assertEqual((result['duplicates'],result['excluded'],result['verified'],result['incomplete']), (0,1,1,23))
        self.assertIn('/runs/12/attempts/1',(self.root/'README.md').read_text())
