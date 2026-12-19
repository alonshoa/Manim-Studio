"""Close and freeze the explicitly stopped stage-9 pilot, without model/render work."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import zipfile

from manim_studio.agents.contracts import TERMINAL
from manim_studio.agents.store import write_json
from manim_studio.research_export import verify_export
from manim_studio.research_jobs import ResearchJobs, kick_worker
from manim_studio.research_lifecycle import finish
from manim_studio.research_sessions import ResearchSessions

REPO=Path(__file__).resolve().parents[1]
BASE=REPO/'output/pilots/binary-search-java-stage9'
ROOT=BASE/'project'


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def checksum(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination-dir',type=Path,required=True,help='Absolute export directory outside the pilot project')
    args=parser.parse_args()
    if not args.destination_dir.is_absolute():parser.error('destination-dir must be absolute')
    DEST=args.destination_dir.resolve()
    if DEST.is_relative_to(ROOT.resolve()):parser.error('destination-dir must be outside the pilot project')
    DEST.mkdir(parents=True,exist_ok=True)
    pilot=read(BASE/'pilot.json')
    store=Path(pilot['store'])
    state=read(store/'workflows'/pilot['workflow_id']/'state.json')
    assert state['lifecycle']=='CANCELLED','Cancel workflow before freezing the stopped experiment'
    records=[read(p) for p in (store/'runs').glob('*/run.json')]
    assert all(r['status'] in TERMINAL for r in records),'A model run is still active'
    assert not state['research'].get('binding'),'Close workflow research binding before export'
    native=DEST/'research-native-stopped.zip'
    jobs_path=BASE/'finish-jobs.json'
    if not jobs_path.exists():
        result=finish(ROOT,session_id=pilot['session_id'],destination=str(native))
        write_json(jobs_path,result)
    service=ResearchJobs(ROOT)
    for _ in range(180):
        kick_worker(ROOT)
        integrity=service.dispatch('integrity','status',{'session_id':pilot['session_id']})
        exports=service.dispatch('exports','status',{'session_id':pilot['session_id']})
        if (integrity['jobs'] and exports['jobs'] and
                all(j['status'] in {'completed','failed','cancelled'} for j in integrity['jobs']+exports['jobs'])):break
        time.sleep(1)
    else:raise RuntimeError('Research jobs did not reach a terminal state')
    native_check=verify_export(native) if native.exists() else {'valid':False,'reason':'export missing'}
    session=ResearchSessions(ROOT).get(pilot['session_id'])
    assert session['state']=='finished'
    write_json(BASE/'stopped-state.json',state)
    write_json(BASE/'stop-summary.json',{
        'reason':'User explicitly requested stopping, preserving the current experiment ZIP and committing Workflow V2.',
        'workflow_id':pilot['workflow_id'],'workflow_lifecycle':state['lifecycle'],
        'research_session_id':pilot['session_id'],'research_state':session['state'],
        'model_runs_active':0,'physical_model_runs':len(records),'primary_attempts':sum(len(t['attempts']) for t in state['tasks'].values()),
        'completed_full_movie':False,'partial_preview_seconds':20,
        'operator_conversation_capture':'unverified; no hook binding for the current operator conversation',
        'integrity_jobs':integrity,'export_jobs':exports,'native_export_verification':native_check,
        'run_outcomes':[{'run_id':r['run_id'],'role':r['role'],'task_id':r['task_id'],
            'status':r['status'],'usage':r.get('usage')} for r in records]})
    entries={}
    def add(path,name):
        if name in entries:raise ValueError('Duplicate archive member: '+name)
        entries[name]=Path(path)
    add(BASE/'stop-summary.json','stop-summary.json')
    add(native,'research/research-native-stopped.zip')
    for path in BASE.glob('*.json'):add(path,'operator/'+path.name)
    for path in BASE.glob('*.txt'):add(path,'operator/'+path.name)
    for path in (BASE/'review').glob('*'):
        if path.is_file():add(path,'review/'+path.name)
    for folder in ('scenes','catalog','deliverables'):
        for path in (ROOT/folder).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                add(path,'project/'+path.relative_to(ROOT).as_posix())
    add(ROOT/'manim.cfg','project/manim.cfg')
    for path in store.rglob('*'):
        if (path.is_file() and not any(p in {'.git','workspaces','probe-workspace','__pycache__'} for p in path.relative_to(store).parts)
                and path.suffix not in {'.lock','.tmp'}):
            add(path,'workflow-store/'+path.relative_to(store).as_posix())
    for path in (ROOT/'builds').rglob('*'):
        if not path.is_file():continue
        relative=path.relative_to(ROOT/'builds')
        if path.suffix=='.mp4' and 'partial_movie_files' not in path.parts:
            add(path,'previews/'+relative.as_posix())
        elif path.name in {'stderr.log','stdout.log','manifest.json','result.json','command.json','proposal.json'}:
            add(path,'render-evidence/'+relative.as_posix())
    for folder in ('src','.agents/skills/manim-studio-creator'):
        for path in (REPO/folder).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and not any(p.endswith('.egg-info') for p in path.parts):
                add(path,'runtime-source/'+path.relative_to(REPO).as_posix())
    for name in ('pyproject.toml','AGENTS.md','README.md'):
        add(REPO/name,'runtime-source/'+name)
    for name in ('run_binary_search_java_pilot.py','narrate_binary_search_pilot.py','archive_binary_search_pilot.py'):
        add(REPO/'scripts'/name,'runtime-source/scripts/'+name)
    report=REPO/'docs/workflows/workflow-v2-binary-search-java-stage9-stopped-he.md'
    if report.exists():add(report,'README_HE.md')
    for path in (REPO/'.manim-studio/specialization-baseline').glob('stage9-*.xml'):
        add(path,'test-results/'+path.name)
    hashes={name:checksum(path) for name,path in entries.items()}
    manifest={'format':'stopped-pilot-evidence-v1','workflow_lifecycle':'CANCELLED','research_state':session['state'],
        'complete_video':False,'native_research_zip_valid':native_check.get('valid',False),
        'branch':subprocess.check_output(['git','branch','--show-current'],cwd=REPO,text=True).strip(),
        'pre_commit_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
        'files':hashes,'note':'Frozen before requested commits; file hashes identify the actual uncommitted runtime sources.'}
    archive=DEST/'binary-search-java-experiment-stopped.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,path in entries.items():z.write(path,name)
        z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8'))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(hashlib.sha256(z.read(name)).hexdigest()==value for name,value in hashes.items())
    print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'sha256':checksum(archive),
        'members':len(entries)+1,'workflow':'CANCELLED','research':session['state'],
        'native_research_zip_valid':native_check.get('valid',False),'integrity':integrity['jobs']},ensure_ascii=False))


if __name__=='__main__':main()
