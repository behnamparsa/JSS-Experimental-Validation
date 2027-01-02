"""Owner-only metadata collector. No study artifacts or upstream programs are opened."""
import csv
from pathlib import Path
import io, json, os, re, sys, time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"experiment")]
from retain import make_record, REPOSITORY
from admission import progress, study_slot, correction_slot
from registry_feed import append_csv, read_text, rest, REGISTRY, require

INDEX="data/blocks/run_index.csv"
INDEX_KEYS="block project slot style run_id workflow_result retained started_at waiting_s job_span_s invocation_s audit_file".split()
def add_line(old, line):
    out=io.StringIO(newline='')
    writer=csv.DictWriter(out,fieldnames=INDEX_KEYS,lineterminator='\n')
    if not old:
        writer.writeheader()
    else:
        rows=csv.DictReader(io.StringIO(old))
        require(rows.fieldnames==INDEX_KEYS and old.endswith('\n'),"Index format")
        for r in rows:
            require(r["run_id"]!=line["run_id"], "Run already recorded")
            if r["retained"]=='true' and all(r[k]==line[k] for k in ('project','slot','style')):
                require(line['retained']=='false',"Slot already retained")
    writer.writerow(line)
    return (old or '')+out.getvalue()

def collect(rid):
    require(re.fullmatch('[0-9]{1,20}',rid),'Invalid run')
    path='actions/runs/'+rid
    r=rest("GET",path)
    require(r['id']==int(rid) and r['run_attempt']==1 and r['actor']['id']==66279475
        and r['head_branch']=='main' and r['event']=='workflow_dispatch' and r['status']=='completed'
        and all(r[k]['id']==1520753923 and r[k]['full_name']==REPOSITORY for k in ['repository','head_repository']),
        "Unexpected source")
    fix = correction_slot(r['display_title'])
    cell = fix[0] if fix else study_slot(r['display_title'])
    plan = json.loads((HERE/'plan.json').read_text())
    require(cell is not None and cell[0] in plan, "Unexpected study title")
    key,slot,style = cell
    entry = plan[key]
    workflow='andbible-study-firebase.yml' if style=='Firebase' else entry['name']+'-'+style+'.yml'
    require(r['path']=='.github/workflows/'+workflow and style in entry['styles'],"Workflow not in plan")
    old=json.loads(read_text('blocks/plan.json',r['head_sha']))[key]
    require(old==entry,"Plan changed during execution")
    def listing(endpoint,field):
        data=rest("GET",path+endpoint+"?per_page=100")
        require(len(data[field])==data['total_count'],"Partial GitHub response")
        return data[field]
    jobs=listing('/attempts/1/jobs','jobs')
    artifacts=listing('/artifacts','artifacts')
    row,telemetry,audit=make_record(r,jobs,artifacts,entry,slot,style)
    dest=f'data/blocks/{key}/{rid}.json'
    timing=audit['timing']
    idx=dict(block=entry['block'],project=key,slot=slot,style=style,run_id=rid,
             workflow_result=r['conclusion'],retained=str(row is not None).lower(),
             started_at=r['run_started_at'],waiting_s=timing.get('before_job_s'),job_span_s=timing.get('job_s'),
             invocation_s=timing.get('by_api',{}).get(str(entry['api']),{}).get('window_s'),audit_file=dest)
    if fix:
        original, revision = fix[1:]
        source = f'data/blocks/{key}/{original}.json'
        previous = json.loads(read_text(source,r['head_sha']) or '{}')
        require(previous.get('include_in_measured_repetitions') is False
                and previous['run']['id']==int(original) and previous['project']==key
                and previous['repetition']==slot and previous['style']==style
                and previous['source_commit']==entry['commit']
                and previous['run']['path']==r['path'], 'Wrong correction target')
        idx.update(retained='false',audit_file=f'data/blocks/corrections/{key}/{rid}.json')
        audit.update(phase='correction',include_in_measured_repetitions=False,
                     original_run_id=original,original_audit=source,correction_revision=revision,
                     verification_passed=row is not None)
        if telemetry:
            telemetry.update(phase='correction',include_in_measured_repetitions=False,
                             in_historical_dataset=False,original_run_id=original)
            audit['telemetry']=telemetry
        return idx,audit,None,None
    if row:
        telemetry.update(registry=row,in_historical_dataset=False,
            inclusion=dict(scope='within-project',technical_review='CI verification passed',
                           in_historical_dataset=False,pooled_inference='pending study review'),
            provenance=dict(series='blocks-v1',block=entry['block'],source_job=entry['reference_job'],
                            case_basis=entry['case_basis'],expected_methods=entry['case_count'],audit=dest))
    return idx,audit,row,telemetry

def publish(data):
    idx,audit,row,telemetry=data
    parent=rest("GET","git/ref/heads/main")["object"]["sha"]
    dest=idx['audit_file']
    if read_text(dest,parent):
        print("Already recorded",idx['run_id'])
        return True
    def dump(x):return json.dumps(x,indent=2,allow_nan=False)+'\n'
    files={dest:dump(audit)}
    if audit.get("phase") == "correction":
        require(row is None and not audit["include_in_measured_repetitions"], "Corrections are separate")
    else:
        files[INDEX]=add_line(read_text(INDEX,parent),idx)
        files["data/blocks/progress.md"]=progress(json.loads(read_text("blocks/plan.json",parent)),files[INDEX])
    if row:
        require(read_text(row['telemetry_path'],parent) is None,"Existing telemetry")
        files[REGISTRY]=append_csv(read_text(REGISTRY,parent),row)
        files[row['telemetry_path']]=dump(telemetry)
    tree=rest("GET","git/commits/"+parent)["tree"]["sha"]
    items=[dict(path=k,mode='100644',type='blob',content=v) for k,v in files.items()]
    sha=rest("POST","git/trees",dict(base_tree=tree,tree=items),(201,))['sha']
    message=("Retain verified study run " if row else "Archive study attempt ")+idx['run_id']
    if audit.get("phase") == "correction":
        message=f"Archive correction {idx['run_id']} for original run {audit['original_run_id']}"
    commit=rest("POST","git/commits",dict(tree=sha,parents=[parent],message=message),(201,))['sha']
    if rest('GET','git/ref/heads/main')['object']['sha']!=parent:
        return False
    updated=rest('PATCH','git/refs/heads/main',{"sha":commit,"force":False})
    require(updated["object"]["sha"]==commit,"Update failed")
    print(message,audit.get('issues',[]))
    return True

if __name__=='__main__':
    data=collect(os.environ['MEASURED_RUN'])
    for delay in (0,2,5):
        time.sleep(delay)
        if publish(data):
            break
    else:
        raise RuntimeError('Concurrent change. Review the run ID before recovery.')
