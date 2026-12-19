"""Freeze source hashes or build a local, verifiable stage-8 evidence package.

This command never starts authoring, a provider, research capture or a pilot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inputs(root):
    result = {}
    for directory in ('src', 'tests', '.agents/skills/manim-studio-creator',
                      'vscode-extension/src', 'vscode-extension/test'):
        for path in sorted((root / directory).rglob('*')):
            if (path.is_file() and '__pycache__' not in path.parts and
                    not any(p.endswith('.egg-info') for p in path.parts) and path.suffix != '.pyc'):
                result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    for name in ('pyproject.toml', 'vscode-extension/package.json', 'vscode-extension/package-lock.json'):
        if (root / name).is_file():
            result[name] = sha((root / name).read_bytes())
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('snapshot', 'package'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--checks', type=Path)
    parser.add_argument('--criteria', type=Path)
    parser.add_argument('--junit', type=Path, action='append', default=[])
    parser.add_argument('--baseline-junit', type=Path, action='append', default=[])
    parser.add_argument('--evidence', type=Path, action='append', default=[])
    args = parser.parse_args()
    root = args.root.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.action == 'snapshot':
        value = {'version': 1, 'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
                 'python': sys.version, 'platform': platform.platform(), 'files': inputs(root)}
        args.output.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps({'snapshot': str(args.output), 'files': len(value['files'])}))
        return 0
    if not all((args.snapshot, args.report, args.checks, args.criteria, args.junit)):
        parser.error('package requires snapshot, report, checks, criteria and junit evidence')
    frozen = read(args.snapshot)
    current = inputs(root)
    changed = sorted(k for k in frozen['files'].keys() | current.keys() if frozen['files'].get(k) != current.get(k))
    if changed:
        raise ValueError('Implementation/test inputs changed after snapshot: '+', '.join(changed))
    entries = {'source-snapshot.json': args.snapshot.read_bytes(), 'report.md': args.report.read_bytes(),
               'checks.json': args.checks.read_bytes(), 'criteria.json': args.criteria.read_bytes(),
               'workflow_v2_readiness.py': Path(__file__).read_bytes()}
    for path in args.baseline_junit:
        entries['baseline/'+path.name] = path.read_bytes()
    for path in args.evidence:
        if 'evidence/'+path.name in entries:
            raise ValueError('Evidence filenames must be unique')
        entries['evidence/'+path.name] = path.read_bytes()
    suites, cases = [], []
    for path in args.junit:
        if 'junit/'+path.name in entries:
            raise ValueError('JUnit filenames must be unique')
        raw = path.read_bytes()
        suites.append({'name': path.name, 'sha256': sha(raw), 'suites': [s.attrib for s in ET.fromstring(raw).iter('testsuite')]})
        entries['junit/'+path.name] = raw
        for case in ET.fromstring(raw).iter('testcase'):
            status = next((name for name in ('failure', 'error', 'skipped') if case.find(name) is not None), 'passed')
            cases.append({'id': case.get('classname', '')+'.'+case.get('name', ''), 'status': status})
    mapped = []
    for criterion in read(args.criteria)['criteria']:
        evidence = []
        for pattern in criterion['test_patterns']:
            matched = [c for c in cases if pattern in c['id']]
            if not matched:
                raise ValueError('Criterion has no collected test evidence: '+pattern)
            evidence.extend(matched)
        status = ('failed' if any(c['status'] in ('failure', 'error') for c in evidence)
                  else 'partial' if any(c['status'] == 'skipped' for c in evidence) else 'covered')
        mapped.append({**criterion, 'status': status, 'evidence': evidence})
    manifest = {'version': 1, 'evidence_kind': 'offline fixtures; not a real pilot',
                'source_inputs_match': True, 'head': frozen['head'], 'results': suites, 'criteria': mapped,
                'automated_tests_passed': not any(c['status'] in ('failure', 'error') for c in cases),
                'files': {name: sha(raw) for name, raw in entries.items()}}
    entries['manifest.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
    with zipfile.ZipFile(args.output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in entries.items():
            archive.writestr(name, raw)
    with zipfile.ZipFile(args.output) as archive:
        assert archive.testzip() is None
        assert all(sha(archive.read(name)) == checksum for name, checksum in manifest['files'].items())
    print(json.dumps({'package': str(args.output), 'sha256': sha(args.output.read_bytes()),
                      'archive_verified': True,
                      'automated_tests_passed': manifest['automated_tests_passed'],
                      'criteria': {c['id']: c['status'] for c in mapped}}, ensure_ascii=False))
    return 0 if manifest['automated_tests_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
