"""New-authoring policy without model execution or implicit legacy fallback."""
import json
from pathlib import Path

import pytest
from manim_studio.authoring_entry import start_v2
from manim_studio.cli import main
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.authoring_sessions import AuthoringSessionController
from manim_mcp import services
from tests.test_workflow_specialization import project2


def setup(root):
    return dict(project=project2(root), mode='guided', model='fixture-model', command_id='start')


@pytest.mark.parametrize('missing,code',[('mode','mode_required'),('model','authoring_setup_required'),('project','authoring_setup_required')])
def test_missing_setup_never_falls_back_or_writes(tmp_path, missing, code):
    args=setup(tmp_path); args[missing]=None
    with pytest.raises(WorkflowError) as error:
        start_v2(tmp_path,**args)
    assert error.value.code==code
    assert not (tmp_path/'.manim-studio').exists()


def test_new_cli_defaults_specialization_and_replay_keeps_identity(tmp_path,capsys):
    request=tmp_path/'request.json'
    request.write_text(json.dumps(project2(tmp_path)),encoding='utf-8')
    args=['authoring','start','--repo-root',str(tmp_path),'--request-file',str(request),
          '--mode','guided','--model','fixture-model','--command-id','start','--json']
    assert main(args)==0
    data=json.loads(capsys.readouterr().out)
    assert data['workflow_version']==2
    c=WorkflowController(tmp_path/'.manim-studio/workflow-v2')
    state=c.store.load(data['workflow_id'])
    assert state['contract_set']=='specialization-v1' and state['schema_version']==3
    assert state['research'].get('binding') is None
    assert not state['editions'] and not any(t['attempts'] for t in state['tasks'].values())
    assert main(args)==0
    assert json.loads(capsys.readouterr().out)['workflow_id']==data['workflow_id']
    assert c.store.load(data['workflow_id'])==state


def test_rpc_and_mcp_default_to_same_v2_contract(tmp_path):
    rpcroot=tmp_path/'rpc'; mcproot=tmp_path/'mcp'
    rpcroot.mkdir(); mcproot.mkdir()
    rpc=AuthoringSessionController(rpcroot).dispatch('start_session',setup(rpcroot))
    mcp=services.start_movie_session(context=services.StudioContext(repo_root=mcproot),**setup(mcproot))
    assert rpc['workflow_version']==mcp['data']['workflow_version']==2
    for root,wid in [(rpcroot,rpc['workflow_id']),(mcproot,mcp['data']['workflow_id'])]:
        state=WorkflowController(root/'.manim-studio/workflow-v2').store.load(wid)
        assert state['contract_set']=='specialization-v1'


def test_mcp_default_error_does_not_create_v1(tmp_path):
    result=services.start_movie_session(context=services.StudioContext(repo_root=tmp_path))
    assert not result['ok'] and result['error']['code']=='mode_required'
    assert not (tmp_path/'catalog').exists()


def test_explicit_v1_rpc_and_mcp_stay_resumable(tmp_path):
    from tests.test_authoring_sessions import AuthoringFixture
    with AuthoringFixture() as f:
        c=f.controller()
        legacy=c.dispatch('start_session',{'workflow_version':1,'title':'Legacy','deck_id':'story'})
        original=(f.root/'catalog/scenes.yaml').read_bytes()
        with pytest.raises(WorkflowError,match='Select Guided'):
            c.dispatch('start_session',{'title':'New'})
        assert c.dispatch('get_status',{'session_id':legacy['session_id']})['session_id']==legacy['session_id']
        assert (f.root/'catalog/scenes.yaml').read_bytes()==original
    with AuthoringFixture() as f:
        result=services.start_movie_session(workflow_version=1,context=services.StudioContext(repo_root=f.root))
        assert result['ok'] and result['data']['workflow_version']==1


def test_workflow_rpc_start_and_existing_legacy_snapshot(tmp_path):
    from manim_studio.workflow_v2.rpc import dispatch
    from tests.test_workflow_v2 import project
    from manim_studio.agents.store import digest
    old=WorkflowController(tmp_path/'old-store')
    wid=old.start(project(tmp_path),model='fixture-model',command_id='old')['workflow_id']
    before=old.store.load(wid)
    result=dispatch(tmp_path,'workflow.start',setup(tmp_path))
    assert result['workflow_version']==2
    assert dispatch(tmp_path,'workflow.status',{'workflow_id':wid,'store':str(tmp_path/'old-store')})['workflow_id']==wid
    assert digest(old.store.load(wid))==digest(before)


def test_workflow_cli_defaults_to_specialization(tmp_path,capsys):
    request=tmp_path/'request.json'
    request.write_text(json.dumps(project2(tmp_path)),encoding='utf-8')
    assert main(['workflow','start','--project',str(tmp_path),'--request-file',str(request),
                 '--mode','flexible','--model','fixture','--command-id','start','--json'])==0
    result=json.loads(capsys.readouterr().out)['data']
    state=WorkflowController(tmp_path/'.manim-studio/workflow-v2').store.load(result['workflow_id'])
    assert state['contract_set']=='specialization-v1' and state['mode']=='flexible'


@pytest.mark.parametrize('change,code',[
    ({'project':{}},'invalid_contract'),
    ({'reasoning':'unsupported'},'policy_unverified'),
])
def test_invalid_v2_setup_leaves_no_state(tmp_path,change,code):
    args={**setup(tmp_path),**change}
    with pytest.raises(WorkflowError) as error:
        start_v2(tmp_path,**args)
    assert error.value.code==code
    assert not (tmp_path/'.manim-studio').exists()


def test_cli_missing_mode_and_invalid_project_are_structured_errors(tmp_path,capsys):
    assert main(['authoring','start','--repo-root',str(tmp_path),'--json'])==1
    assert json.loads(capsys.readouterr().out)['error']['code']=='mode_required'
    request=tmp_path/'bad.json'; request.write_text('[]',encoding='utf-8')
    assert main(['workflow','start','--project',str(tmp_path),'--request-file',str(request),
                 '--mode','guided','--model','fixture','--command-id','bad','--json'])==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='invalid_contract'
    assert not (tmp_path/'.manim-studio').exists()


def test_mcp_tool_schema_exposes_version_and_v2_setup(tmp_path):
    import asyncio
    from manim_mcp.server import create_server
    tools=asyncio.run(create_server(services.StudioContext(repo_root=tmp_path)).list_tools())
    schema=next(t.inputSchema for t in tools if t.name=='start_movie_session')
    assert schema['properties']['workflow_version']['default']==2
    assert {'project','mode','model','command_id'}<=schema['properties'].keys()
