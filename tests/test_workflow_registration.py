"""Real filesystem registration effects, offline model fixtures, injected failures."""
from copy import deepcopy
import hashlib
import json

import pytest
import yaml

from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.workflow_v2 import registration, delivery
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.contracts import WorkflowError
from tests.test_workflow_designer import harness
from tests.test_workflow_specialization import design2
from tests.test_workflow_v2 import command, approve


def designed(root, two=True, existing=None, existing_second=None):
    h = harness(root, 'flexible')
    c, r, _, wid = h
    s = command(h, 'advance')
    state = c.store.load(wid)
    ref = next(ref for ref in s['current_task']['dependencies'] if c.repo(state).get(ref)['kind'] == 'didactic_plan')
    d = design2(ref)
    if existing:
        d['scenes'][0]['registration_hint']['existing_target'] = existing
    if two:
        second = deepcopy(d['scenes'][0])
        second['scene_id'] = 'transfer'
        second['registration_hint']['existing_target'] = existing_second
        second['continuity']['depends_on_scenes'] = ['smoke']
        d['scenes'].append(second)
        d['walkthrough'].append({**d['walkthrough'][0], 'scene_id': 'transfer'})
        d['objectives_coverage'][0]['scene_ids'].append('transfer')
    r.visual = d
    command(h, 'advance')
    approve(h)
    return h


def register(h):
    s = command(h, 'plan-registration')
    return command(h, 'register-scenes', plan_hash=s['registration_plan']['plan_hash'])


def test_two_scenes_registered_with_checksums_continuity_and_ownership(tmp_path):
    h = designed(tmp_path)
    c, r, _, wid = h
    count = len(r.calls)
    plan = command(h, 'plan-registration')['registration_plan']
    assert not (tmp_path/'scenes').exists()
    assert len(plan['registrations']) == 2
    result = command(h, 'register-scenes', plan_hash=plan['plan_hash'])
    assert result['last_error'] is None
    assert result['next_action'] == 'start-production'
    assert len(r.calls) == count
    assert not result['stages']['production']['tasks']
    state = c.store.load(wid)
    refs = result['registration']['scene_refs']
    for sid, ref in refs.items():
        a = c.repo(state).get(ref)
        assert a['payload_version'] == 2
        p = a['payload']
        assert p['scene_id'] == sid and p['logical_scene_id'] == sid
        assert hashlib.sha256((tmp_path/p['source_path']).read_bytes()).hexdigest() == p['base_checksum']
        assert 'pass' in (tmp_path/p['source_path']).read_text()
        c._view(state).require(ref)
    assert refs['smoke'] in c.repo(state).get(refs['transfer'])['dependencies']
    owners = read_json(delivery.registry(tmp_path))
    assert set(owners) == {'demo/smoke','demo/transfer'}
    with pytest.raises(WorkflowError, match='Managed target'):
        delivery.guard(tmp_path, 'demo/transfer')
    assert len(state['editions'][state['current_edition']]['sources']) == 2
    from manim_studio.catalog import validate_catalog
    assert validate_catalog(tmp_path).ok


def test_approval_and_stale_generation_are_required(tmp_path):
    h = designed(tmp_path)
    with pytest.raises(WorkflowError, match='plan'):
        command(h, 'register-scenes', plan_hash='wrong')
    plan = command(h, 'plan-registration')['registration_plan']
    command(h, 'pause')
    command(h, 'resume')
    with pytest.raises(WorkflowError, match='plan'):
        command(h, 'register-scenes', plan_hash=plan['plan_hash'])
    assert not (tmp_path/'scenes').exists()


def test_existing_sources_preserved_and_new_source_collision_rejected(tmp_path):
    h = designed(tmp_path)
    (tmp_path/'scenes').mkdir()
    source = tmp_path/'scenes/smoke.py'
    source.write_text('user work', encoding='utf-8')
    with pytest.raises(WorkflowError, match='overwrite'):
        command(h, 'plan-registration')
    assert source.read_text() == 'user work'


def test_existing_target_is_resolved_without_source_rewrite(tmp_path):
    (tmp_path/'scenes').mkdir()
    (tmp_path/'catalog').mkdir()
    raw = b'from manim_kit import StudioSlide\r\nclass Existing(StudioSlide):\r\n    def construct(self):\r\n        pass\r\n'
    (tmp_path/'scenes/existing.py').write_bytes(raw)
    catalog = {'version':1, 'scenes':[{'deck_id':'other','scene_id':'smoke','source_path':'scenes/existing.py',
        'class_name':'Existing','base_scene_type':'StudioSlide','renderer':'manim-slides','language':'en'}]}
    before = yaml.safe_dump(catalog).encode()
    (tmp_path/'catalog/scenes.yaml').write_bytes(before)
    h = designed(tmp_path, two=False, existing='other/smoke')
    s = register(h)
    assert s['last_error'] is None
    assert (tmp_path/'scenes/existing.py').read_bytes() == raw
    assert (tmp_path/'catalog/scenes.yaml').read_bytes() == before


def test_partial_file_creation_recovers_without_overwrite_or_duplicate(tmp_path, monkeypatch):
    h = designed(tmp_path)
    c, r, _, wid = h
    original = registration.os.link
    n = 0
    def fail_second(*args, **kwargs):
        nonlocal n
        n += 1
        if n == 2:
            raise OSError('simulated crash before second source')
        return original(*args, **kwargs)
    monkeypatch.setattr(registration.os, 'link', fail_second)
    s = register(h)
    effect = next(e for e in s['effects'].values() if e['kind'] == 'register-scenes')
    assert effect['status'] != 'applied'
    first = (tmp_path/'scenes/smoke.py').read_bytes()
    with pytest.raises(WorkflowError, match='recover'):
        command(h, 'abandon-effect', effect_id=effect['effect_id'])
    monkeypatch.setattr(registration.os, 'link', original)
    h = WorkflowController(c.store.root, runner=r), r, None, wid
    s = command(h, 'recover-effect', effect_id=effect['effect_id'])
    assert s['last_error'] is None and s['effects'][effect['effect_id']]['status'] == 'applied'
    assert (tmp_path/'scenes/smoke.py').read_bytes() == first
    assert len(s['registration']['scene_refs']) == 2


def test_external_change_after_plan_is_not_overwritten(tmp_path):
    h = designed(tmp_path)
    plan = command(h, 'plan-registration')['registration_plan']
    (tmp_path/'scenes').mkdir()
    external = tmp_path/'scenes/transfer.py'
    external.write_text('external edit',encoding='utf-8')
    s = command(h, 'register-scenes', plan_hash=plan['plan_hash'])
    assert s['last_error']['code'] == 'effect_uncertain'
    assert external.read_text() == 'external edit'
    assert not (tmp_path/'scenes/smoke.py').exists()


@pytest.mark.parametrize('directory', ['../escape','.git/scenes','.env-data','C:/escape'])
def test_invalid_source_directory_rejected_before_writes(tmp_path, directory):
    h = designed(tmp_path)
    c, _, _, wid = h
    # Exercise the path guard directly; approved project artifacts remain immutable.
    with pytest.raises(WorkflowError):
        registration.project_path(tmp_path.resolve(), directory)


def test_duplicate_command_replay_does_not_duplicate_scene_artifacts(tmp_path):
    h = designed(tmp_path)
    c, _, _, wid = h
    plan = command(h, 'plan-registration')['registration_plan']
    generation = c.status(wid)['generation']
    args = dict(command_id='approved-registration', expected_generation=generation, plan_hash=plan['plan_hash'])
    first = c.command(wid, 'register-scenes', **args)
    second = c.command(wid, 'register-scenes', **args)
    assert first['registration']['scene_refs'] == second['registration']['scene_refs']
    assert len(list((c.repo(c.store.load(wid)).root).glob('scene-*/1/artifact.json'))) == 2


def test_orphan_artifacts_are_reused_after_metadata_failure(tmp_path, monkeypatch):
    h = designed(tmp_path)
    c, r, _, wid = h
    original = c._edition
    def fail_once(state):
        if state.get('registrations'):
            raise OSError('simulated metadata crash after artifact publication')
        return original(state)
    monkeypatch.setattr(c, '_edition', fail_once)
    s = register(h)
    effect = next(e for e in s['effects'].values() if e['kind'] == 'register-scenes')
    repo = c.repo(c.store.load(wid))
    assert len(list(repo.root.glob('scene-*/1/artifact.json'))) == 2
    h = WorkflowController(c.store.root, runner=r), r, None, wid
    s = command(h, 'recover-effect', effect_id=effect['effect_id'])
    assert s['last_error'] is None
    assert len(list(repo.root.glob('scene-*/*/artifact.json'))) == 2
    assert len(s['registration']['scene_refs']) == 2


def test_foreign_owner_rejects_registration_before_writes(tmp_path):
    h = designed(tmp_path)
    plan = command(h, 'plan-registration')['registration_plan']
    write_json(delivery.registry(tmp_path), {'demo/transfer': {'workflow_id': 'other', 'store': 'other-store'}})
    s = command(h, 'register-scenes', plan_hash=plan['plan_hash'])
    assert s['last_error']['code'] == 'workflow_ownership_conflict'
    assert not (tmp_path/'scenes').exists()


def test_cancel_pause_and_release_do_not_silently_replay_registration(tmp_path):
    h = designed(tmp_path)
    c, _, _, wid = h
    plan = command(h, 'plan-registration')['registration_plan']
    command(h, 'pause')
    with pytest.raises(WorkflowError, match='PAUSED'):
        command(h, 'register-scenes', plan_hash=plan['plan_hash'])
    assert not (tmp_path/'scenes').exists()
    command(h, 'resume')
    s = register(h)
    assert s['registration']
    command(h, 'release-management')
    assert read_json(delivery.registry(tmp_path)) == {}
    assert len(c.store.load(wid)['registrations']) == 1


def test_source_junction_or_symlink_escape_is_rejected(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + '-outside')
    outside.mkdir()
    link = tmp_path / 'linked'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('Symlink privilege is unavailable on this Windows session')
    with pytest.raises(WorkflowError, match='public project'):
        registration.project_path(tmp_path.resolve(), 'linked/new.py')


def test_existing_shared_source_is_explicitly_recorded_as_coupled(tmp_path):
    (tmp_path/'scenes').mkdir()
    (tmp_path/'catalog').mkdir()
    raw = b'from manim_kit import StudioSlide\nclass A(StudioSlide): pass\nclass B(StudioSlide): pass\n'
    (tmp_path/'scenes/shared.py').write_bytes(raw)
    entries = [{'deck_id':'other','scene_id':sid,'source_path':'scenes/shared.py','class_name':cls,
                'base_scene_type':'StudioSlide','renderer':'manim-slides','language':'en'}
               for sid,cls in [('smoke','A'),('transfer','B')]]
    (tmp_path/'catalog/scenes.yaml').write_text(yaml.safe_dump({'version':1,'scenes':entries}),encoding='utf-8')
    h = designed(tmp_path, existing='other/smoke', existing_second='other/transfer')
    s = register(h)
    assert s['last_error'] is None
    assert s['registration']['coupled_groups'] == {'scenes/shared.py':['smoke','transfer']}
    assert (tmp_path/'scenes/shared.py').read_bytes() == raw
    assert not s['stages']['production']['tasks']  # grouping execution is Creator's next stage


def test_public_cli_reviews_and_approves_registration_plan(tmp_path, capsys):
    from manim_studio.cli import main
    h = designed(tmp_path, two=False)
    c, _, _, wid = h
    generation = c.status(wid)['generation']
    assert main(['workflow','plan-registration',wid,'--store',str(c.store.root),'--command-id','cli-plan',
                 '--expected-generation',str(generation),'--json']) == 0
    plan = json.loads(capsys.readouterr().out)['data']
    assert plan['next_action'] == 'register-scenes'
    assert main(['workflow','register-scenes',wid,'--store',str(c.store.root),'--command-id','cli-register',
                 '--expected-generation',str(plan['generation']),'--plan-hash',plan['registration_plan']['plan_hash'],'--json']) == 0
    assert json.loads(capsys.readouterr().out)['data']['registration']['scene_refs']


def test_invalid_yaml_catalog_is_actionable_and_preserved(tmp_path):
    h = designed(tmp_path)
    (tmp_path/'catalog').mkdir()
    catalog = tmp_path/'catalog/scenes.yaml'
    raw = b'version: 1\nscenes: [broken\n'
    catalog.write_bytes(raw)
    with pytest.raises(WorkflowError, match='UTF-8 YAML'):
        command(h, 'plan-registration')
    assert catalog.read_bytes() == raw
    assert not (tmp_path/'scenes').exists()
