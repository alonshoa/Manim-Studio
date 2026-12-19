"""Joint specialization/research boundary; synthetic consent and offline runners only."""
from copy import deepcopy
import zipfile

from manim_studio.research import ResearchLog
from manim_studio.research_sessions import ResearchSessions
from manim_studio.research_integrity import snapshot, check as integrity_check
from manim_studio.research_export import write_package, verify_export, restore_export
from manim_studio.research_workflow import summarize_workflow
from manim_studio.workflow_v2.controller import WorkflowController
from tests.test_workflow_creator import CreatorRunner, ProductionDouble, implement
from tests.test_workflow_specialization import project2, design2
from tests.test_workflow_v2 import command, approve
from tests.test_workflow_registration import register


def test_specialization_roles_registration_local_revision_and_standalone_research(tmp_path):
    root=tmp_path/'project'; root.mkdir()
    runner=CreatorRunner(root)
    controller=WorkflowController(root/'store',runner=runner,production=ProductionDouble(root))
    project={**project2(root),'mode':'flexible','constraints':[]}
    wid=controller.start(project,model='fixture-model',command_id='start',contract_set='specialization-v1')['workflow_id']
    h=controller,runner,controller.production,wid
    log=ResearchLog(root); log.configure(True,managed=True)
    sessions=ResearchSessions(root)
    session=sessions.dispatch('create',{'request_id':'create','title':'Offline integration fixture','topic':'Specialization'})
    command(h,'research-bind',session_id=session['session_id'],session_revision=session['revision'],consent=True,required=True)
    command(h,'advance'); approve(h)
    s=command(h,'advance')
    state=controller.store.load(wid)
    ref=next(r for r in s['current_task']['dependencies'] if controller.repo(state).get(r)['kind']=='didactic_plan')
    design=design2(ref)
    second=deepcopy(design['scenes'][0]); second['scene_id']='transfer'
    second['continuity']['depends_on_scenes']=['smoke']
    design['scenes'].append(second)
    design['walkthrough'].append({**design['walkthrough'][0],'scene_id':'transfer'})
    design['objectives_coverage'][0]['scene_ids'].append('transfer')
    runner.visual=design
    command(h,'advance'); approve(h)
    register(h); command(h,'start-production')
    implement(h); implement(h)
    state=controller.store.load(wid)
    first,second=state['stages']['production']['tasks']
    unaffected=deepcopy(state['tasks'][second])
    original=(root/'scenes/transfer.py').read_bytes()
    command(h,'revise-diagnostic',task_id=first,diagnostic={
        'criterion_id':'layout','message':'Synthetic overlap','evidence_ref':'fixture:preview'})
    implement(h,first)
    case=controller.store.load(wid)['tasks'][first]['case_id']
    command(h,'resolve-case',case_id=case,outcome='accepted')
    result=command(h,'research-sync')
    assert result['research']['capture']['content_ready'],result['research']
    state=controller.store.load(wid)
    assert state['tasks'][second]==unaffected
    assert (root/'scenes/transfer.py').read_bytes()==original
    assert controller.delivery_manifest(wid)['sources']
    assert [r.role for r,_ in runner.calls]==['director','designer','designer','creator','creator','creator']
    assert runner.calls[-1][1]==state['tasks'][first]['thread_ref']
    with log.connection() as db:
        data=snapshot(log,db,session['session_id'])
    summary=summarize_workflow(data['projections']['workflow_records'])
    assert summary['run_count']==6
    assert summary['coverage']=='partial'  # No invented usage or actual operator conversation.
    report=integrity_check(data,root,deep=True)
    archive=tmp_path/'evidence.zip'
    write_package(root,data,report,'specialization-fixture','full',archive,lambda *_:None)
    assert verify_export(archive)['valid']
    with zipfile.ZipFile(archive) as z:
        content=b'\n'.join(z.read(n) for n in z.namelist() if n.startswith('content/'))
        for marker in (b'"kind": "didactic_plan"',b'"kind": "scene_task"',b'scenes.registered',b'Synthetic overlap'):
            assert marker in content
        assert b'specialization-director' in content and b'specialization-creator' in content
    assert restore_export(archive,tmp_path/'restored')['valid']
