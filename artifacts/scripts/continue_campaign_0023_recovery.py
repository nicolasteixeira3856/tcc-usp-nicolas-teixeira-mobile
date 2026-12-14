"""One documented preflight exception; fresh output, frozen executor, no replacements.

The original continuation remains immutable. Its serial coordinator is repeated
here so the narrowly scoped exception never monkey-patches the frozen guard.
"""
import argparse
import os
from pathlib import Path
import sys
import time

import continue_campaign_0023 as prior

base = prior.base
ROOT = prior.ROOT
ALLOWED = prior.ALLOWED
EXCEPTION_ID = 'navigation-v2-s04'
FAILED_CAMPAIGN_SHA = '325bca3d6c534b60bcedcc4ef4ecfca2cfec3974f2a4695906e106e6dc4f3660'
FAILED_BATCH_SHA = 'bca68e3149635aae6d2e5a3fd3357ebf99fb3a178144318d98821aeb778ce1c5'
EXPECTED_FAILURE = ('android_environment_out_of_bounds:{"battery_percent": 66, '
                    '"battery_temperature_c": 19.2, "usb_powered": true, "thermal_status": 0}')
PREFLIGHT_LABELS = [
    'flutter-version', 'host-processor', 'preflight-power-plan', 'adb-version', 'adb-devices',
    'device-ro_product_model', 'device-ro_build_version_release', 'device-ro_build_version_sdk',
    'device-ro_product_cpu_abilist', 'device-ro_kernel_qemu', 'device-ro_build_fingerprint',
    'resolution', 'density', 'battery', 'thermal', 'user_rotation', 'auto_rotation',
    'require-resolution', 'require-density', 'require-screen_brightness',
    'require-screen_brightness_mode', 'require-font_scale', 'require-peak_refresh_rate',
    'require-min_refresh_rate', 'preflight-battery', 'preflight-thermal']


def require(condition, message):
    if not condition:
        raise base.CampaignError(message)


def checked_ref(ref):
    return prior.checked_ref(ref)


def validate_failed_preparation(exception, parent):
    """Hash-pinned historical failure, independently shown to contain no attempt."""
    paths = {name: checked_ref(exception[name]) for name in ('campaign', 'cancellation', 'batch', 'stdout', 'stderr')}
    require(exception['campaign']['sha256'] == FAILED_CAMPAIGN_SHA, 'recovery_wrong_failed_campaign_identity')
    require(exception['batch']['sha256'] == FAILED_BATCH_SHA, 'recovery_wrong_failed_batch_identity')
    folder = paths['campaign'].parent
    require(folder.is_relative_to(ROOT / 'artifacts/data'), 'recovery_exception_outside_data')
    expected_paths = {
        'campaign': folder / 'campaign.json', 'cancellation': folder / 'cancel.request',
        'batch': folder / 'final' / EXCEPTION_ID / 'batch.json',
        'stdout': folder / 'session-logs' / (EXCEPTION_ID + '.stdout.log'),
        'stderr': folder / 'session-logs' / (EXCEPTION_ID + '.stderr.log')}
    require(paths == expected_paths, 'recovery_exception_paths_disagree')
    inventory = exception['files_sha256']
    actual = {p.resolve() for p in folder.rglob('*') if p.is_file()}
    declared = {(ROOT / name).resolve() for name in inventory}
    require(actual == declared and all(p.is_relative_to(folder) for p in declared), 'recovery_exception_inventory_changed')
    for name, digest in inventory.items():
        checked_ref({'path': name, 'sha256': digest})
    campaign = base.read_json(paths['campaign'])
    require(campaign.get('campaign_id') == 'continuation-20260907' and
            campaign.get('status') == 'interrupted_review_required' and
            campaign.get('error') == 'CampaignError:session_process_failed:' + EXCEPTION_ID,
            'recovery_exception_campaign_not_expected_failure')
    records = campaign.get('sessions', [])
    require([r.get('session_id') for r in records] == ALLOWED, 'recovery_exception_calendar_changed')
    first = records[0]
    execution = first.get('execution', {})
    require(first.get('status') == 'interrupted_review_required' and not first.get('batch') and
            execution.get('exit_code') == 1 and not execution.get('termination') and
            not execution.get('log_capture_errors'), 'recovery_exception_execution_ambiguous')
    require(all(r.get('status') == 'not_started' and not r.get('execution') and not r.get('batch')
                for r in records[1:]), 'recovery_exception_other_positions_consumed')
    for label in ('stdout', 'stderr'):
        require(Path(execution.get(label, '')).resolve() == paths[label] and
                execution.get(label + '_sha256') == exception[label]['sha256'], 'recovery_exception_log_disagreement')
    require(paths['stdout'].read_bytes() == b'', 'recovery_exception_contains_session_events')
    require(EXPECTED_FAILURE in paths['stderr'].read_text(encoding='utf-8'), 'recovery_exception_stderr_not_expected_failure')
    batch = base.read_json(paths['batch'])
    require(batch.get('batch_id') == EXCEPTION_ID and batch.get('metric') == 'navigation' and
            batch.get('phase') == 'final' and batch.get('protocol_version') == '2.0.1' and
            batch.get('status') == 'failed_preflight_or_setup' and batch.get('observations') == [] and
            batch.get('session_complete') is False and batch.get('physical_android_validated') is False and
            batch.get('failure') == EXPECTED_FAILURE and batch.get('command_count') == 26 and
            not batch.get('cleanup_failure'), 'recovery_exception_not_zero_observation_preflight')
    require(batch.get('configuration_sha256') == parent['configuration']['sha256'], 'recovery_exception_configuration_disagrees')
    batch_dir = paths['batch'].parent
    require({p.name for p in batch_dir.iterdir()} == {'batch.json', 'commands', '.gitignore', '.gitattributes'},
            'recovery_exception_has_observation_or_event_files')
    commands = batch_dir / 'commands'
    expected_names = {'preflight-host-condition.json'}
    for number, label in enumerate(PREFLIGHT_LABELS, 1):
        stem = f'{number:05}-{label}'
        expected_names.update(stem + suffix for suffix in ('.json', '.stdout.log', '.stderr.log'))
        record = base.read_json(commands / (stem + '.json'))
        require(record.get('exit_code') == 0 and record.get('stdout') == stem + '.stdout.log' and
                record.get('stderr') == stem + '.stderr.log', 'recovery_exception_command_incomplete')
        command = record.get('command', [])
        forbidden = {'install', 'install-multiple', 'install-multi-package', 'push', 'start', 'start-activity', 'force-stop'}
        require(isinstance(command, list) and command and not forbidden.intersection(command),
                'recovery_exception_install_or_attempt_command')
    require({p.name for p in commands.iterdir()} == expected_names, 'recovery_exception_unexpected_command_files')
    return paths


def validate_recovery_manifest(path):
    manifest = base.read_json(path)
    require(manifest.get('status') == 'frozen' and manifest.get('kind') == 'single_preflight_recovery_0023' and
            manifest.get('allowed_session_ids') == ALLOWED and manifest.get('exception_session_id') == EXCEPTION_ID,
            'recovery_manifest_status_or_scope_changed')
    for name, digest in manifest['files_sha256'].items():
        checked_ref({'path': name, 'sha256': digest})
    parent = prior.validate_manifest(checked_ref(manifest['prior_continuation_manifest']))
    paths = validate_failed_preparation(manifest['failed_preparation'], parent)
    for name in ('original_campaign', 'cancellation', 'checkpoint', 'prepared_from'):
        require(manifest.get(name) == parent[name], 'recovery_original_provenance_changed:' + name)
    for name in ('configuration', 'session_script', 'base_freeze'):
        checked_ref(manifest[name])
    frozen = base.read_json(checked_ref(manifest['base_freeze']))
    frozen_files = {**frozen['files_sha256'], **frozen['code_sha256']}
    for name, digest in frozen_files.items():
        checked_ref({'path': name, 'sha256': digest})
    frozen_paths = {(ROOT / name).resolve(): digest for name, digest in frozen_files.items()}
    for name in ('configuration', 'session_script'):
        require(frozen_paths.get(checked_ref(manifest[name])) == manifest[name]['sha256'],
                'recovery_effective_input_not_in_freeze:' + name)
    return manifest, parent, paths


def prepare_recovery_inputs(manifest, serial):
    """Select exactly the amended frozen navigation configuration and executor."""
    require(isinstance(serial, str) and bool(serial), 'recovery_explicit_serial_required')
    path = checked_ref(manifest['configuration'])
    config = base.read_json(path)
    require(config.get('status') == 'frozen' and config.get('mode') == 'release' and
            config.get('metric') == 'navigation' and config.get('protocol_version') in ('2.0.1', '2.0.2'),
            'recovery_expected_frozen_navigation_configuration')
    require(config.get('session_ids') == [f'navigation-v2-s{i:02}' for i in range(1, 13)],
            'recovery_amended_calendar_changed')
    require(config.get('expected_device', {}).get('serial') == serial, 'Serial disagrees with frozen device: navigation')
    base.positive(config.get('session_idle_seconds'), 'session_idle_seconds')
    for field in ('warmup_pairs', 'observation_pairs'):
        require(type(config.get(field)) is int and config[field] >= 1, 'recovery_invalid_pair_count:' + field)
    prepared_path = checked_ref(manifest['prepared_from'])
    prepared = base.read_json(prepared_path)
    for key in ('single_package', 'multi_package'):
        item = prepared.get('apps', {}).get(key, {})
        require(isinstance(item.get('path'), str), 'recovery_prepared_apk_missing:' + key)
        apk = (ROOT / item['path']).resolve(strict=True)
        require(apk.is_relative_to(ROOT) and apk.stat().st_size == item.get('bytes') and
                base.sha(apk) == item.get('sha256'), 'recovery_prepared_apk_changed:' + key)
    plans = [{'metric': 'navigation', 'session_id': sid, 'config': str(path),
              'config_sha256': base.sha(path), 'protocol_version': config['protocol_version'],
              'idle_seconds': config['session_idle_seconds'], 'warmup_pairs': config['warmup_pairs'],
              'observation_pairs': config['observation_pairs'], 'status': 'not_started'} for sid in ALLOWED]
    return plans, {'path': str(prepared_path), 'sha256': base.sha(prepared_path)}, checked_ref(manifest['session_script'])


def require_successful_recovery_batch(path, record):
    """Same completeness contract as the frozen helper, with the amended version."""
    batch = base.read_json(path)
    expected = 2 * (record['warmup_pairs'] + record['observation_pairs'])
    observations = batch.get('observations', [])
    require(batch.get('batch_id') == record['session_id'] and batch.get('metric') == record['metric'] and
            batch.get('phase') == 'final' and batch.get('protocol_version') == record['protocol_version'] and
            batch.get('configuration_sha256') == record['config_sha256'] and batch.get('status') == 'passed' and
            batch.get('session_complete') is True and len(observations) == expected and
            all(row.get('valid') is True for row in observations) and not batch.get('cleanup_failure') and
            batch.get('display_policy', {}).get('restored') is not False,
            'session_data_incomplete_or_invalid:' + record['session_id'])
    return {'path': str(path), 'sha256': base.sha(path), 'status': batch['status'],
            'observations': len(observations), 'session_complete': True}


def require_unused_except_preflight(plans, data_root, exception_paths):
    wanted = {p['session_id'] for p in plans}
    for path in Path(data_root).rglob('batch.json'):
        batch = base.read_json(path)
        if batch.get('batch_id') in wanted:
            require(base.sha(path) == FAILED_BATCH_SHA, 'recovery_position_has_prior_batch:' + str(path))
    for path in Path(data_root).rglob('campaign.json'):
        campaign = base.read_json(path)
        for record in campaign.get('sessions', []):
            if record.get('session_id') in wanted and (record.get('execution') or record.get('batch')):
                # Exact copies of the pinned interrupted manifest are historical evidence too.
                require(base.sha(path) == FAILED_CAMPAIGN_SHA, 'recovery_position_has_prior_execution:' + str(path))
    exempt_logs = {exception_paths['stdout'], exception_paths['stderr']}
    for path in Path(data_root).rglob('session-logs'):
        if path.is_dir():
            for sid in wanted:
                for log in path.glob(sid + '.*.log'):
                    require(log.resolve() in exempt_logs, 'recovery_position_has_prior_process_log:' + str(log))
    exempt_final = exception_paths['batch'].parent
    for path in Path(data_root).rglob('final'):
        if path.is_dir():
            for sid in wanted:
                directory = path / sid
                if directory.exists() and any(directory.iterdir()):
                    require(directory.resolve() == exempt_final, 'recovery_position_has_prior_files:' + str(directory))


def run_continuation(args):
    base.identifier(args.campaign_id)
    for key in ('session_timeout_seconds', 'campaign_timeout_seconds', 'cleanup_grace_seconds'):
        base.positive(getattr(args, key), key)
    folder = (args.output_root / args.campaign_id).resolve()
    require(folder.is_relative_to(ROOT / 'artifacts/data') and not folder.exists(), 'recovery_destination_must_be_new')
    recovery, parent, exception_paths = validate_recovery_manifest(args.manifest)
    plans, prepared, session_script = prepare_recovery_inputs(recovery, args.serial)
    require([r['session_id'] for r in plans] == ALLOWED, 'recovery_remaining_calendar_mismatch')
    manifest_hash = base.sha(args.manifest)
    with base.campaign_lock(ROOT / 'artifacts/data/.campaign-0012.lock', args.campaign_id):
        require_unused_except_preflight(plans, ROOT / 'artifacts/data', exception_paths)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / '.gitignore').write_text('*.apk\n**/*.apk\n', encoding='utf-8')
        (folder / '.gitattributes').write_text('* -text\n**/* -text\n', encoding='utf-8')
        state = dict(schema_version=1, mode='assisted', campaign_id=args.campaign_id,
            owner_pid=os.getpid(), status='preparing', started_at_utc=base.now(),
            protocol_version=plans[0]['protocol_version'], metric_order=['navigation'], serial=args.serial,
            prepared_from=prepared, session_script=str(session_script),
            session_script_sha256=base.sha(session_script), campaign_script_sha256=base.sha(__file__),
            session_timeout_seconds=args.session_timeout_seconds,
            campaign_timeout_seconds=args.campaign_timeout_seconds,
            cleanup_grace_seconds=args.cleanup_grace_seconds, sessions=plans,
            recovery_manifest={'path': str(args.manifest.resolve()), 'sha256': manifest_hash},
            continuation_manifest={'path': str(args.manifest.resolve()), 'sha256': manifest_hash},
            prior_continuation_manifest=recovery['prior_continuation_manifest'],
            original_campaign=parent['original_campaign'], failed_preparation=recovery['failed_preparation']['campaign'],
            source_period='2026-09-07-continuation-recovery01',
            resume_policy='fresh_remaining_only_one_pinned_zero_observation_preflight_exception_no_replacement')
        persist = lambda: base.atomic_json(folder / 'campaign.json', state)
        persist()
        deadline = time.monotonic() + args.campaign_timeout_seconds
        try:
            state['status'] = 'running'; persist()
            for record in plans:
                base.check_control(folder, deadline)
                require(base.sha(args.manifest) == manifest_hash, 'recovery_manifest_changed')
                checked_ref(recovery['prior_continuation_manifest'])
                validate_failed_preparation(recovery['failed_preparation'], parent)
                for ref in [recovery['original_campaign'], recovery['cancellation'], recovery['configuration'],
                            recovery['prepared_from'], recovery['session_script']]:
                    checked_ref(ref)
                record.update(status='idle', idle_started_at_utc=base.now())
                state['current_session'] = record['session_id']; persist()
                base.event('session_idle', session_id=record['session_id'], seconds=record['idle_seconds'])
                base.idle(folder, record['idle_seconds'], deadline)
                record.update(status='running', idle_finished_at_utc=base.now()); persist()
                command = [sys.executable, '-B', str(session_script), '--assisted',
                    '--campaign-dir', str(folder), '--metric', 'navigation', '--config', record['config'],
                    '--phase', 'final', '--batch-id', record['session_id'], '--output-root', str(folder),
                    '--serial', args.serial, '--prepared-from', prepared['path']]
                if args.adb:
                    command += ['--adb', str(args.adb.resolve())]
                base.event('session_started', session_id=record['session_id'], metric='navigation')
                execution = base.run_session(command, folder, record, state, persist, deadline,
                    args.session_timeout_seconds, args.cleanup_grace_seconds)
                require(execution['exit_code'] == 0, 'session_process_failed:' + record['session_id'])
                record['batch'] = require_successful_recovery_batch(folder/'final'/record['session_id']/'batch.json', record)
                record['status'] = 'passed'; persist()
                base.event('session_passed', session_id=record['session_id'])
            state.update(status='attempts_completed', finished_at_utc=base.now()); persist()
            base.event('attempts_completed', campaign_dir=str(folder), sessions=len(plans))
            return folder, state
        except BaseException as error:
            for record in plans:
                if record['status'] in ('idle', 'running'):
                    record['status'] = 'interrupted_review_required'
            state.update(status='interrupted_review_required', finished_at_utc=base.now(),
                error=type(error).__name__ + ':' + str(error))
            base.request_cancel(folder, state['error']); persist()
            base.event('interrupted_review_required', campaign_dir=str(folder), error=state['error'])
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--output-root', type=Path, default=ROOT/'artifacts/data/benchmark_runs_v2_1')
    parser.add_argument('--adb', type=Path)
    parser.add_argument('--session-timeout-seconds', type=float, default=7200)
    parser.add_argument('--campaign-timeout-seconds', type=float, default=21600)
    parser.add_argument('--cleanup-grace-seconds', type=float, default=180)
    try:
        run_continuation(parser.parse_args())
        return 0
    except (base.CampaignError, OSError, ValueError, KeyboardInterrupt) as error:
        base.event('failed', error=type(error).__name__ + ':' + str(error))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
