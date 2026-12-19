"""Explicit timeout changes preserve content and require fresh task threads."""
import pytest
from tests.test_workflow_director import director, feedback
from tests.test_workflow_v2 import command
from manim_studio.workflow_v2.contracts import WorkflowError


def test_timeout_change_preserves_model_sandbox_and_approvals_but_resets_thread(director):
    c,r,_,wid=director
    proposed=command(director,'advance')
    ref=proposed['current_task']['proposed'][0]
    before=c.store.load(wid)
    command(director,'set-timeout',timeout_seconds=600)
    after=c.store.load(wid)
    assert after['policy']=={**before['policy'],'timeout_seconds':600}
    assert after['policy_version']==before['policy_version']  # Stored policy schema version.
    assert after['approved_refs']==before['approved_refs']
    assert after['tasks']['intent-1']['thread_ref'] is None
    command(director,'revise',feedback=feedback(ref))
    command(director,'advance')
    assert r.calls[-1][1] is None
    assert r.calls[-1][0].policy.timeout_seconds==600
    assert r.calls[-1][0].policy.sandbox=='read-only'
    assert r.calls[-1][0].policy.approvals=='never'


def test_timeout_change_rejects_active_attempt(director):
    c,r,_,wid=director
    r.pending=True
    command(director,'advance')
    with pytest.raises(WorkflowError,match='active attempts'):
        command(director,'set-timeout',timeout_seconds=600)
    assert c.store.load(wid)['policy']['timeout_seconds']==180


@pytest.mark.parametrize('value',[0,3601,True])
def test_timeout_change_rejects_invalid_value(director,value):
    with pytest.raises(WorkflowError,match='Timeout must'):
        command(director,'set-timeout',timeout_seconds=value)
