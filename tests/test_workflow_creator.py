"""Scene-scoped Creator integration; offline responses and rendered-artifact doubles."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from manim_studio.agents import RunHandle
from manim_studio.agents.store import digest, write_json
from manim_studio.catalog import load_catalog_entries, entry_target
from manim_studio.workflow_v2.context import source_snapshot
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.controller import WorkflowController
from tests.test_workflow_designer import DesignerRunner
from tests.test_workflow_registration import designed, register
from tests.test_workflow_v2 import command, approve


class CreatorRunner(DesignerRunner):
    def __init__(self, root):
        super().__init__(root)
        self.escalate = False
        self.invalid_python = False

    def submit(self, request, thread):
        if request.role != 'creator':
            return super().submit(request, thread)
        if request.request_id in self.requests:
            return self.requests[request.request_id]
        self.calls.append((request, thread))
        packet = json.loads(request.input_packet)
        scene = next(a['payload'] for a in packet['task'] if a['kind'] == 'scene_task')
        source = packet['local_working']['sources'][0]
        n = str(len(self.calls))
        handle = RunHandle(n, self.root/'runs'/n)
        payload = {'scene_id':scene['scene_id'],'target':scene['target'],'source_path':scene['source_path'],
                   'base_checksum':source['sha256'],'source_text':source['text']+'\n# Creator revision '+n+'\n',
                   'summary':'Offline implementation fixture', 'acceptance_checks':scene['acceptance_checks'], 'unresolved_questions':[]}
        result = {'outcome':'proposal','proposal':payload,'context_requests':[]}
        if self.invalid_python:
            payload['source_text']='class broken syntax ???'
        if self.escalate:
            result = {'outcome':'needs_revision','proposal':None,'context_requests':[{
                'id':'change','reason':'Approved visual design needs correction','scope':'design','information_type':'revision','blocking':True}]}
        write_json(handle.directory/'result.json',result)
        self.records[n] = {'run_id':n,'thread_id':thread or 'thread-'+n,'status':'SUCCEEDED',
                           'error':None,'result_hash':digest(result)}
        self.requests[request.request_id] = handle
        return handle


class ProductionDouble:
    def __init__(self, root):
        self.root = root
        self.fail_preview = False
        self.applies = []
    def entry(self,target):
        return next(e for e in load_catalog_entries(self.root).entries if entry_target(e)==target)
    def source(self,target):
        return source_snapshot(self.root,self.entry(target).source_path)
    def prepare(self,candidate,effect_id):
        self.candidates = getattr(self,'candidates',{})
        self.candidates[effect_id] = candidate
        return {**candidate,'effect_id':effect_id,'result_checksum':hashlib.sha256(candidate['source_text'].encode()).hexdigest(),'preview':None}
    def preview(self,p):
        if self.fail_preview:
            raise WorkflowError('render_failed','Seeded draft render failure')
        path = self.root/'builds'/p['effect_id']/'preview.txt'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(p['source_text'],encoding='utf-8')
        return {**p,'preview':{'build_id':p['effect_id'],'files':[{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}]}}
    def apply(self,p):
        current = self.source(p['target'])['sha256']
        if current not in {p['base_checksum'],p['result_checksum']}:
            raise WorkflowError('effect_uncertain','External source changed')
        (self.root/p['source_path']).write_text(p['source_text'],encoding='utf-8',newline='\n')
        self.applies.append(p['target'])
        return {'status':'applied'}


def production(root):
    h = designed(root)
    c, prior, _, wid = h
    register(h)
    return activate(h)


def activate(h):
    c, prior, _, wid = h
    root = Path(c.store.load(wid)['project_root'])
    r = CreatorRunner(root)
    r.calls = prior.calls
    r.records, r.requests = prior.records, prior.requests
    adapter = ProductionDouble(root)
    c = WorkflowController(c.store.root,runner=r,production=adapter)
    h = c,r,adapter,wid
    command(h,'start-production')
    return h


def implement(h, task_id=None):
    args = {'task_id':task_id} if task_id else {}
    command(h,'advance',**args)
    command(h,'preview',**args)
    s = h[0].status(h[3])
    task = h[0].store.load(h[3])['tasks'][task_id] if task_id else s['current_task']
    return command(h,'approve',refs=task['proposed'],preview_hash=digest(task['production']['preview']),**args)


def test_serial_independent_scene_tasks_and_project_context_isolation(tmp_path):
    h = production(tmp_path)
    c,r,adapter,wid = h
    tasks = c.store.load(wid)['stages']['production']['tasks']
    assert len(tasks)==2
    implement(h)
    implement(h)
    creator_calls = [call for call in r.calls if call[0].role=='creator']
    assert all(thread is None for _,thread in creator_calls)
    packets = [json.loads(req.input_packet) for req,_ in creator_calls]
    assert [p['local_working']['sources'][0]['path'] for p in packets] == ['scenes/smoke.py','scenes/transfer.py']
    for p in packets:
        assert set(p['project'][0]['payload'])=={'language','format','constraints'}
        assert 'request' not in p['project'][0]['payload']
        assert len(p['local_working']['sources'])==1
        assert set(next(a for a in p['task'] if a['kind']=='design')['payload'])=={'selected_scene_ids'}
    assert 'Creator revision 4' not in packets[1]['local_working']['sources'][0]['text']
    assert c.status(wid)['stages']['production']['status']=='APPROVED'
    assert c.delivery_manifest(wid)['sources']


def test_local_diagnostic_revision_preserves_unrelated_scene_and_thread(tmp_path):
    h = production(tmp_path)
    c,r,_,wid = h
    implement(h); implement(h)
    before = c.store.load(wid)
    first,second = before['stages']['production']['tasks']
    unrelated = (tmp_path/'scenes/transfer.py').read_bytes()
    other = deepcopy(before['tasks'][second])
    command(h,'revise-diagnostic',task_id=first,diagnostic={'criterion_id':'layout','message':'Seeded label overlap','evidence_ref':'fixture:preview'})
    assert c.store.load(wid)['cases'][c.store.load(wid)['tasks'][first]['case_id']]['feedback']==[]
    implement(h,first)
    after = c.store.load(wid)
    assert (tmp_path/'scenes/transfer.py').read_bytes()==unrelated
    assert after['tasks'][second]==other
    assert r.calls[-1][1]==before['tasks'][first]['thread_ref']
    packet=json.loads(r.calls[-1][0].input_packet)
    assert packet['local_working']['diagnostics'][0]['criterion_id']=='layout'
    assert packet['local_working']['feedback']==[]
    case=after['tasks'][first]['case_id']
    command(h,'resolve-case',case_id=case,outcome='accepted')
    assert c.delivery_manifest(wid)


def test_render_failure_is_recoverable_through_creator_not_operator_code_edit(tmp_path):
    h=production(tmp_path)
    c,r,adapter,wid=h
    command(h,'advance')
    original=(tmp_path/'scenes/smoke.py').read_bytes()
    adapter.fail_preview=True
    s=command(h,'preview')
    assert s['last_error']['code']=='render_failed'
    task=s['current_task']
    assert task['diagnostics'] and (tmp_path/'scenes/smoke.py').read_bytes()==original
    adapter.fail_preview=False
    command(h,'revise-diagnostic',task_id=task['task_id'],diagnostic=task['diagnostics'][-1])
    implement(h,task['task_id'])
    assert r.calls[-1][1]=='thread-4'


def test_upstream_escalation_blocks_without_changing_approved_design(tmp_path):
    h=production(tmp_path)
    c,r,_,wid=h
    before=deepcopy(c.store.load(wid)['stages']['design']['approved'])
    r.escalate=True
    s=command(h,'advance')
    assert s['current_task']['state']=='BLOCKED'
    assert s['cases'][s['current_task']['case_id']]['state']=='ROUTE_REQUIRED'
    assert c.store.load(wid)['stages']['design']['approved']==before


def test_real_adapter_drafts_and_verifies_all_coupled_targets(tmp_path):
    import yaml
    from manim_studio.workflow_v2.production import ProductionAdapter
    from tests.test_staged_edits import FakeRunner
    (tmp_path/'scenes').mkdir()
    (tmp_path/'catalog').mkdir()
    source='from manim import Scene\nclass A(Scene):\n    def construct(self): pass\nclass B(Scene):\n    def construct(self): pass\n'
    (tmp_path/'scenes/shared.py').write_text(source,encoding='utf-8',newline='\n')
    entries=[{'deck_id':'d','scene_id':sid,'class_name':cls,'source_path':'scenes/shared.py',
              'base_scene_type':'Scene','renderer':'manim','language':'en'} for sid,cls in [('a','A'),('b','B')]]
    (tmp_path/'catalog/scenes.yaml').write_text(yaml.safe_dump({'version':1,'scenes':entries}),encoding='utf-8')
    adapter=ProductionAdapter(tmp_path,render_runner=FakeRunner(returncode=0),check_executables=False)
    candidate={'scene_id':'a','target':'d/a','source_path':'scenes/shared.py','base_checksum':hashlib.sha256(source.encode()).hexdigest(),
               'source_text':source+'\n# revised group\n','summary':'Group fixture'}
    proposal=adapter.prepare_group(candidate,'group-fixture',['d/a','d/b'])
    proposal=adapter.preview(proposal)
    assert len(proposal['group_proposals'])==1 and len(proposal['preview']['files'])>=2
    adapter.verify(proposal)
    assert adapter.apply(proposal)['status']=='applied'
    assert (tmp_path/'scenes/shared.py').read_text()==candidate['source_text']


def test_existing_revision_plan_routes_only_affected_creator(tmp_path):
    from tests.test_workflow_director import feedback
    h=production(tmp_path)
    c,r,_,wid=h
    implement(h); implement(h)
    before=c.store.load(wid)
    first,second=before['stages']['production']['tasks']
    original=(tmp_path/'scenes/smoke.py').read_bytes()
    ref=before['tasks'][second]['proposed'][0]
    command(h,'submit-feedback',feedback=feedback(ref))
    case_id=next(iter(c.store.load(wid)['cases']))
    command(h,'route-revision',case_id=case_id,stage='production',scene_ids=['transfer'])
    s=command(h,'plan-revision',case_id=case_id)
    plan=s['cases'][case_id]['plans'][-1]
    assert plan['affected']==['transfer']
    command(h,'approve-plan',case_id=case_id,plan_hash=plan['plan_hash'])
    implement(h,second)
    command(h,'resolve-case',case_id=case_id,outcome='accepted')
    assert (tmp_path/'scenes/smoke.py').read_bytes()==original
    assert c.store.load(wid)['tasks'][first]==before['tasks'][first]
    assert r.calls[-1][1]==before['tasks'][second]['thread_ref']


def test_coupled_source_uses_one_creator_context_and_preserves_all_classes(tmp_path):
    import yaml
    (tmp_path/'scenes').mkdir()
    (tmp_path/'catalog').mkdir()
    source='from manim_kit import StudioSlide\nclass A(StudioSlide): pass\nclass B(StudioSlide): pass\n'
    (tmp_path/'scenes/shared.py').write_text(source,encoding='utf-8',newline='\n')
    entries=[{'deck_id':'other','scene_id':sid,'class_name':cls,'source_path':'scenes/shared.py',
              'base_scene_type':'StudioSlide','renderer':'manim-slides','language':'en'} for sid,cls in [('smoke','A'),('transfer','B')]]
    (tmp_path/'catalog/scenes.yaml').write_text(yaml.safe_dump({'version':1,'scenes':entries}),encoding='utf-8')
    h=designed(tmp_path,existing='other/smoke',existing_second='other/transfer')
    register(h)
    h=activate(h)
    c,r,_,wid=h
    assert len(c.store.load(wid)['stages']['production']['tasks'])==1
    s=command(h,'advance')
    packet=json.loads(r.calls[-1][0].input_packet)
    assert len([a for a in packet['task'] if a['kind']=='scene_task'])==2
    assert len(packet['local_working']['sources'])==1
    candidate=deepcopy(c.repo(c.store.load(wid)).get(s['current_task']['proposed'][0])['payload'])
    candidate['source_text']=candidate['source_text'].replace('class B(StudioSlide): pass\n','')
    with pytest.raises(WorkflowError,match='all registered group classes'):
        command(h,'import',payload=candidate)


def test_external_source_change_rejects_stale_candidate(tmp_path):
    h=production(tmp_path)
    c,_,_,wid=h
    s=command(h,'advance')
    candidate=c.repo(c.store.load(wid)).get(s['current_task']['proposed'][0])['payload']
    path=tmp_path/'scenes/smoke.py'
    external=path.read_bytes()+b'\n# external edit\n'
    path.write_bytes(external)
    with pytest.raises(WorkflowError,match='scenes/smoke.py'):
        command(h,'import',payload=candidate)
    assert path.read_bytes()==external


def test_invalid_output_diagnostics_survive_continue_task(tmp_path):
    h=production(tmp_path)
    c,r,_,wid=h
    r.invalid_python=True
    s=command(h,'advance')
    assert s['current_task']['state']=='FAILED'
    assert s['current_task']['diagnostics'][-1]['criterion_id']=='invalid_python'
    r.invalid_python=False
    command(h,'continue-task')
    command(h,'advance')
    packet=json.loads(r.calls[-1][0].input_packet)
    assert packet['local_working']['diagnostics'][-1]['criterion_id']=='invalid_python'
    assert r.calls[-1][1]=='thread-4'


def test_specialized_rollback_preserves_design_and_restores_only_changed_source(tmp_path):
    h=production(tmp_path)
    c,_,_,wid=h
    implement(h); implement(h)
    before=c.store.load(wid)
    edition=before['current_edition']
    sources={p:p.read_bytes() for p in (tmp_path/'scenes').glob('*.py')}
    first=before['stages']['production']['tasks'][0]
    command(h,'revise-diagnostic',task_id=first,diagnostic={'criterion_id':'layout','message':'Seeded overlap','evidence_ref':'fixture:preview'})
    case_id=next(iter(c.store.load(wid)['cases']))
    implement(h,first)
    command(h,'resolve-case',case_id=case_id,outcome='accepted')
    plan=command(h,'rollback-plan',edition_id=edition)['rollback_plan']
    result=command(h,'rollback',plan_hash=plan['plan_hash'])
    rollback=next(k for k in result['cases'] if k.startswith('rollback-'))
    state=c.store.load(wid)
    assert state['registrations']==before['registrations']
    assert state['stages']['design']['approved']==before['stages']['design']['approved']
    assert {state['tasks'][t]['phase'] for t in state['stages']['design']['tasks']}=={'didactic','visual'}
    for tid in state['stages']['production']['tasks']:
        task=c.store.load(wid)['tasks'][tid]
        if task['state']!='APPROVED':
            command(h,'preview',task_id=tid)
            task=c.store.load(wid)['tasks'][tid]
            command(h,'approve',task_id=tid,refs=task['proposed'],preview_hash=digest(task['production']['preview']))
    command(h,'resolve-case',case_id=rollback,outcome='accepted')
    assert all(p.read_bytes()==raw for p,raw in sources.items())
    assert c.delivery_manifest(wid)['edition_id']!=edition
