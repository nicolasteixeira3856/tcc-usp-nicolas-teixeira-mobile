"""Freeze assisted successors after directed validation; never changes 0011."""
import json
from pathlib import Path
import subprocess

from benchmark_runtime import ROOT, experiment_hashes, sha_file, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0012/assisted-preparation'
    freeze_path = folder / 'frozen_manifest.json'
    if freeze_path.exists():
        raise ValueError('assisted freeze already exists; preserve it')
    original_path = ROOT / 'artifacts/data/refactor/0011/frozen_manifest.json'
    original = json.loads(original_path.read_text(encoding='utf-8'))
    original_files = {**original['code_sha256'], **original['files_sha256']}
    for name, digest in original_files.items():
        if sha_file(ROOT / name) != digest:
            raise ValueError('original freeze changed: ' + name)
    if experiment_hashes() != original['code_sha256']:
        raise ValueError('experiment changed')
    campaign_path = folder / 'validation-campaign/campaign.json'
    campaign = json.loads(campaign_path.read_text(encoding='utf-8'))
    metrics = ['build', 'cold-start', 'memory', 'navigation']
    if campaign['status'] != 'completed' or [r['metric'] for r in campaign['sessions']] != metrics:
        raise ValueError('directed validations incomplete')
    validation = []
    for record in campaign['sessions']:
        batch_path = ROOT / record['batch_path']
        batch = json.loads(batch_path.read_text(encoding='utf-8'))
        validation_config_path = folder / 'validation-configs' / (record['metric'] + '.json')
        if (batch['metric'] != record['metric'] or batch['configuration_sha256'] != sha_file(validation_config_path)
                or batch['configuration'] != json.loads(validation_config_path.read_text(encoding='utf-8'))):
            raise ValueError('directed validation configuration changed')
        if (batch['phase'] != 'validation' or batch['status'] != 'passed' or not batch['session_complete']
                or len(batch['observations']) != 4 or any(not r['valid'] or r['included_in_final'] for r in batch['observations'])
                or (batch['metric'] != 'build' and not batch['physical_android_validated'])):
            raise ValueError('validation batch not eligible: ' + record['metric'])
        if batch['campaign_control']['session_runner_sha256'] != sha_file(ROOT / 'artifacts/scripts/session_0012.py'):
            raise ValueError('session changed after validation')
        if batch['code_sha256'] != experiment_hashes():
            raise ValueError('validation experiment differs')
        for command_path in (batch_path.parent / 'commands').glob('*.json'):
            command = json.loads(command_path.read_text(encoding='utf-8'))
            if 'stdout_sha256' in command:
                for channel in ['stdout', 'stderr']:
                    if sha_file(command_path.parent / command[channel]) != command[channel + '_sha256']:
                        raise ValueError('validation raw command log changed')
        for row in batch['observations']:
            if json.loads((batch_path.parent / ('observation-' + row['run_id'] + '.json')).read_text(encoding='utf-8')) != row:
                raise ValueError('validation observation copy differs')
            if row.get('artifact') and sha_file(ROOT / row['artifact']['path']) != row['artifact']['sha256']:
                raise ValueError('validation APK changed')
        validation.append({'metric': batch['metric'], 'path': record['batch_path'], 'sha256': sha_file(batch_path),
                           'attempts': len(batch['observations']), 'physical_android_validated': batch['physical_android_validated']})
    test_paths = [folder / 'session_assisted_checks.json', folder / 'campaign_tests_receipt.json', folder / 'post_validation_tests.json']
    for path in test_paths:
        if not path.is_file():
            raise ValueError('missing successor test receipt: ' + str(path))
        test = json.loads(path.read_text(encoding='utf-8'))
        if not test.get('tests_passed') or test.get('tests_failed', 0) or test.get('exit_code', 0):
            raise ValueError('successor tests not passed')
        hashes = test.get('current_files_sha256', test.get('files_sha256', {}))
        if not hashes:
            raise ValueError('successor test sources not identified')
        for name, digest in hashes.items():
            if sha_file(ROOT / name) != digest:
                raise ValueError('test source or log changed: ' + name)
    validation_receipt = {'status': 'passed', 'phase': 'validation', 'at_utc': utc_now(), 'batches': validation,
        'final_observations': 0, 'code_sha256': experiment_hashes(),
        'session_sha256': sha_file(ROOT / 'artifacts/scripts/session_0012.py'),
        'note': 'Operational compatibility validation, not a new statistical pilot or sample-size update.'}
    write_json(folder / 'directed_validation.json', validation_receipt)
    configurations = []
    for metric in ['build', 'cold-start', 'memory', 'navigation']:
        path = ROOT / f'docs/benchmarks/protocol_v2_1/{metric}.json'
        config = json.loads(path.read_text(encoding='utf-8'))
        predecessor = json.loads((ROOT / f'docs/benchmarks/protocol_v2/{metric}.json').read_text(encoding='utf-8'))
        allowed = {'protocol_version', 'status', 'purpose', 'freeze_manifest', 'expected_device'}
        if any(config.get(k) != value for k, value in predecessor.items() if k not in allowed):
            raise ValueError('unregistered scientific configuration change: ' + metric)
        expected_device = json.loads(json.dumps(predecessor['expected_device']))
        expected_device['settings_system']['screen_brightness'] = '163'
        if config['expected_device'] != expected_device:
            raise ValueError('unexpected successor device condition')
        if config['status'] != 'prepared_not_frozen':
            raise ValueError('unexpected successor state')
        config['status'] = 'frozen'
        config['assisted_validation_path'] = 'artifacts/data/refactor/0012/assisted-preparation/directed_validation.json'
        config['assisted_validation_sha256'] = sha_file(folder / 'directed_validation.json')
        write_json(path, config)
        configurations.append(path)
    # Freeze exact sources and small validation evidence, not duplicated large APK files.
    paths = [ROOT / name for name in original_files]
    paths += [original_path, ROOT / 'docs/benchmarks/protocol_v2_1_amendment.md', ROOT / 'artifacts/scripts/.gitattributes', ROOT / 'docs/benchmarks/.gitattributes']
    paths += list((ROOT / 'docs/benchmarks/protocol_v2_1').glob('*'))
    names = ['session_0012.py', 'test_session_0012.py', 'campaign_0012.py', 'test_campaign_0012.py',
             'prepare_assisted_0012.py', 'validate_assisted_0012.py', 'freeze_assisted_0012.py',
             'audit_apk_composition_v2.py', 'test_audit_apk_composition_v2.py', 'diagnose_assisted_0012.py', 'test_diagnose_assisted_0012.py']
    paths += [ROOT / 'artifacts/scripts' / name for name in names]
    if any(not p.is_file() for p in paths):
        raise ValueError('a required freeze input is absent')
    paths += [p for p in folder.rglob('*') if p.is_file() and p.suffix != '.apk'
              and not any(part.startswith('documents-before') or part.startswith('prior-session') for part in p.parts)
              and p.name not in ('README.md', 'frozen_manifest.json', 'freeze_verification.json')]
    files = {p.relative_to(ROOT).as_posix(): sha_file(p) for p in sorted(set(paths)) if p.is_file()}
    receipt = {'status': 'frozen', 'protocol_version': '2.0.1', 'created_at_utc': utc_now(),
        'git_head_at_freeze': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
        'git_note': 'Exact source hashes identify uncommitted successors; HEAD is context, not their sole identity.',
        'files_sha256': files, 'code_sha256': experiment_hashes(),
        'predecessor_manifest': original_path.relative_to(ROOT).as_posix(), 'predecessor_sha256': sha_file(original_path),
        'directed_validation_sha256': sha_file(folder / 'directed_validation.json'),
        'final_observations_before_freeze': 0, 'runtime_apks': 'unchanged frozen 0010/0011 pair',
        'mode': 'assisted', 'analysis': original['analysis'], 'metrics': original['metrics'],
        'authorization': 'Author explicitly authorized execution of the whole assisted 0012 campaign.'}
    write_json(freeze_path, receipt)
    from session_0012 import checked_config
    for path in configurations:
        checked_config(path, 'final')
    write_json(folder / 'freeze_verification.json', {'status': 'passed', 'at_utc': utc_now(),
        'freeze_sha256': sha_file(freeze_path), 'configurations_verified': 4, 'original_files_verified': len(original_files),
        'directed_validation_attempts': sum(v['attempts'] for v in validation), 'final_observations': 0})
    print(json.dumps({'status': 'frozen', 'protocol_version': '2.0.1', 'files': len(files), 'validation_attempts': 16, 'final_observations': 0}))


if __name__ == '__main__':
    main()
