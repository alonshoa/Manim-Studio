"""Approved logical scenes -> recoverable catalog/source registration effects."""
import ast
from dataclasses import asdict
import hashlib
import keyword
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile

import yaml
from manim_studio.agents.store import RunStore, digest, read_json, write_json
from manim_studio.catalog import load_catalog_entries, entry_target
from .context import BLOCKED_PARTS
from .contracts import WorkflowError, semantic
from .delivery import registry


def checksum(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def project_path(root, value):
    relative = Path(value)
    path = (root / relative).resolve()
    parts = (*relative.parts, *path.relative_to(root).parts) if path.is_relative_to(root) else ()
    if (relative.is_absolute() or PureWindowsPath(value).anchor or not parts
            or any(p.casefold() in BLOCKED_PARTS or p.casefold().startswith('.env') for p in parts)):
        raise WorkflowError('source_forbidden', f'Registration path must stay in public project directories: {value}')
    return path


def read_optional(path):
    if path.exists() and not path.is_file():
        raise WorkflowError('registration_conflict', f'Not a regular file: {path}')
    return path.read_bytes() if path.exists() else None


def metadata_paths(root):
    ownership = registry(root).resolve()
    lock = (root / '.manim-studio/workflow-v2/project-lock').resolve()
    if not ownership.is_relative_to(root) or not lock.is_relative_to(root):
        raise WorkflowError('source_forbidden', 'Workflow metadata escapes the project')
    return ownership, lock


def skeleton(class_name, base):
    imports = {'Scene': 'from manim import Scene', 'ThreeDScene': 'from manim import ThreeDScene',
               'Slide': 'from manim_slides import Slide', 'StudioSlide': 'from manim_kit import StudioSlide',
               'HebrewSlide': 'from manim_kit import HebrewSlide'}
    if base not in imports:
        raise WorkflowError('invalid_registration', f'Unsupported base scene type: {base}')
    return f'{imports[base]}\n\n\nclass {class_name}({base}):\n    def construct(self):\n        # Technical baseline; approved content is implemented by Creator.\n        pass\n'


def validate_class(raw, name):
    try:
        tree = ast.parse(raw.decode('utf-8-sig'))
    except (SyntaxError, UnicodeError) as exc:
        raise WorkflowError('invalid_registration', 'Source is not valid UTF-8 Python') from exc
    if not any(isinstance(node, ast.ClassDef) and node.name == name for node in tree.body):
        raise WorkflowError('invalid_registration', f'Registered class is absent: {name}')


def make_plan(controller, state):
    if state.get('contract_set') != 'specialization-v1' or state['stages']['design']['status'] != 'APPROVED':
        raise WorkflowError('approval_required', 'Approve the logical Design before planning registration')
    repo = controller.repo(state)
    design_ref = next((r for r in state['stages']['design']['approved'] if repo.get(r)['kind'] == 'design'), None)
    if not design_ref or repo.get(design_ref)['payload_version'] != 2:
        raise WorkflowError('invalid_registration', 'Registration requires Design/2')
    design = controller._view(state).require(design_ref)['payload']
    semantic('design', design, 2)
    project = repo.get(state['project_ref'])['payload']
    root = Path(state['project_root']).resolve()
    ownership, _ = metadata_paths(root)
    policy = project['registration_policy']
    directory = project_path(root, policy['source_directory'])
    if directory.exists() and not directory.is_dir():
        raise WorkflowError('invalid_registration', 'Source directory is an existing file')
    catalog = project_path(root, state['catalog_path'])
    before = read_optional(catalog)
    try:
        document = yaml.safe_load(before.decode('utf-8-sig')) if before is not None else {'version': 1, 'scenes': []}
    except (yaml.YAMLError, UnicodeError) as exc:
        raise WorkflowError('invalid_registration', 'Catalog must contain valid UTF-8 YAML') from exc
    entries = {}
    if before is not None:
        parsed = load_catalog_entries(root, catalog)
        if not parsed.ok:
            raise WorkflowError('invalid_registration', '; '.join(parsed.errors))
        for e in parsed.entries:
            if entry_target(e) in entries:
                raise WorkflowError('invalid_registration', 'Duplicate catalog target')
            entries[entry_target(e)] = e
    if not isinstance(document, dict) or document.get('version') != 1 or not isinstance(document.get('scenes'), list):
        raise WorkflowError('invalid_registration', 'Invalid catalog structure')
    rows, files, added = [], {}, []
    for scene in design['scenes']:
        hint = scene['registration_hint']
        base = hint['base_scene_type']
        skeleton('ValidationScene', base)
        if (base in {'Slide', 'StudioSlide', 'HebrewSlide'}) != (hint['renderer'] == 'manim-slides'):
            raise WorkflowError('invalid_registration', 'Renderer and base scene type are incompatible')
        target = hint['existing_target'] or f"{policy['deck_id']}/{scene['scene_id']}"
        entry = entries.get(target)
        if hint['existing_target']:
            if not entry or target.split('/')[-1] != scene['scene_id']:
                raise WorkflowError('invalid_registration', 'Existing target must preserve the logical scene ID')
            if entry.base_scene_type != base or entry.renderer != hint['renderer']:
                raise WorkflowError('registration_conflict', 'Existing registration differs from the approved base/renderer')
            path = project_path(root, entry.source_path)
            raw = read_optional(path)
            if raw is None:
                raise WorkflowError('source_stale', 'Existing registered source is missing')
            validate_class(raw, entry.class_name)
            row = asdict(entry)
            row = {k: v for k, v in row.items() if v is not None}
            after = raw
        else:
            if not policy['allow_new_scenes'] or entry:
                raise WorkflowError('registration_conflict', f'New target is forbidden or already registered: {target}')
            name = ''.join(x[:1].upper()+x[1:] for x in re.findall('[A-Za-z0-9]+', scene['scene_id'])) + 'Scene'
            if not name.isidentifier() or keyword.iskeyword(name):
                raise WorkflowError('invalid_registration', 'Scene ID cannot produce a Python class name')
            path = directory / (scene['scene_id'] + '.py')
            path = project_path(root, path.relative_to(root).as_posix())
            raw = read_optional(path)
            if raw is not None or any(e.source_path == path.relative_to(root).as_posix() for e in entries.values()):
                raise WorkflowError('registration_conflict', f'New registration must not overwrite source: {path.name}')
            after = skeleton(name, base).encode('utf-8')
            row = {'deck_id': policy['deck_id'], 'scene_id': scene['scene_id'],
                   'source_path': path.relative_to(root).as_posix(), 'class_name': name,
                   'base_scene_type': base, 'renderer': hint['renderer'], 'language': project['language'],
                   'font_notes': design['style']['typography'], 'description': 'Approved logical scene; technical baseline'}
            added.append(row)
        validate_class(after, row['class_name'])
        relative = path.relative_to(root).as_posix()
        files[relative] = {'path': relative, 'before': checksum(raw), 'after': checksum(after),
                           'text': after.decode('utf-8') if raw is None else None}
        rows.append({'logical_scene_id': scene['scene_id'], 'target': target, **row,
                     'base_checksum': checksum(after)})
    if len({r['target'] for r in rows}) != len(rows):
        raise WorkflowError('invalid_registration', 'Duplicate resolved target')
    folded = {}
    for row in rows:
        key = row['source_path'].casefold()
        if key in folded and folded[key] != row['source_path']:
            raise WorkflowError('registration_conflict', 'Source paths collide on case-insensitive filesystems')
        folded[key] = row['source_path']
    if state['catalog_path'].replace('\\', '/').casefold() in folded:
        raise WorkflowError('registration_conflict', 'Catalog cannot also be a scene source')
    document['scenes'].extend(added)
    catalog_after = yaml.safe_dump(document, allow_unicode=True, sort_keys=False).encode('utf-8') if added else before
    if catalog_after is None:
        raise WorkflowError('invalid_registration', 'No catalog content')
    files[state['catalog_path']] = {'path': state['catalog_path'], 'before': checksum(before),
                                   'after': checksum(catalog_after), 'text': catalog_after.decode('utf-8')}
    owner = {'workflow_id': state['workflow_id'], 'store': str(controller.store.root)}
    owners = read_json(ownership) if ownership.exists() else {}
    for row in rows:
        if row['target'] in owners and owners[row['target']] != owner:
            raise WorkflowError('workflow_ownership_conflict', row['target'])
    plan = {'schema_version': 1, 'workflow_id': state['workflow_id'], 'design_ref': design_ref,
            'generation': state['generation']+1, 'files': list(files.values()), 'registrations': rows,
            'owner': owner, 'coupled_groups': {p: [r['logical_scene_id'] for r in rows if r['source_path'] == p]
                                            for p in {r['source_path'] for r in rows}
                                            if sum(r['source_path'] == p for r in rows) > 1}}
    plan['plan_hash'] = digest(plan)
    return plan


def apply_plan(controller, state, effect):
    root = Path(state['project_root']).resolve()
    plan = effect['plan']
    ownership, lock = metadata_paths(root)
    if plan['plan_hash'] != digest({k: v for k, v in plan.items() if k != 'plan_hash'}):
        raise WorkflowError('invalid_registration', 'Registration plan checksum changed')
    controller._view(state).require(plan['design_ref'])
    with RunStore(lock).lock():
        with RunStore(ownership.parent / 'ownership').lock():
            owners = read_json(ownership) if ownership.exists() else {}
            for row in plan['registrations']:
                if row['target'] in owners and owners[row['target']] != plan['owner']:
                    raise WorkflowError('workflow_ownership_conflict', row['target'])
            # Check every expected base/result before making any new write.
            for item in plan['files']:
                current = checksum(read_optional(project_path(root, item['path'])))
                if current not in {item['before'], item['after']}:
                    raise WorkflowError('effect_uncertain', f"Registration file changed: {item['path']}")
            for row in plan['registrations']:
                owners[row['target']] = plan['owner']
            write_json(ownership, owners)
            for item in plan['files']:
                path = project_path(root, item['path'])
                current = checksum(read_optional(path))
                if current == item['after']:
                    continue
                if current != item['before'] or item['text'] is None:
                    raise WorkflowError('effect_uncertain', f"Registration base changed: {item['path']}")
                raw = item['text'].encode('utf-8')
                if checksum(raw) != item['after']:
                    raise WorkflowError('invalid_registration', 'Planned bytes do not match their checksum')
                path.parent.mkdir(parents=True, exist_ok=True)
                fd, temporary = tempfile.mkstemp(prefix='.registration-', dir=path.parent)
                try:
                    with os.fdopen(fd, 'wb') as stream:
                        stream.write(raw)
                        stream.flush()
                        os.fsync(stream.fileno())
                    if checksum(read_optional(path)) != item['before']:
                        raise WorkflowError('effect_uncertain', 'External edit during registration')
                    if item['before'] is None:
                        # Exclusive publication: never replace an externally created source.
                        os.link(temporary, path)
                    else:
                        os.replace(temporary, path)
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
            for item in plan['files']:
                if checksum(read_optional(project_path(root, item['path']))) != item['after']:
                    raise WorkflowError('effect_uncertain', 'Registration result changed')
    return {'design_ref': plan['design_ref'], 'registrations': plan['registrations'],
            'coupled_groups': plan['coupled_groups'], 'plan_hash': plan['plan_hash']}
