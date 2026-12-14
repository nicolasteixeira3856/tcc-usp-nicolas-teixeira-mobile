"""Fresh continuation of the nine untouched positions, using the frozen executor."""
import argparse
import os
from pathlib import Path
import sys
import time

import campaign_0012 as base

ROOT = base.ROOT
ALLOWED = [f'navigation-v2-s{i:02}' for i in range(4, 13)]
ORIGINAL_SHA = '744be10cbe029964c4354a8452976bc5dcb588f8a5e9abe5f5987a51f23a6066'


def checked_ref(ref):
    path = (ROOT / ref['path']).resolve(strict=True)
    if not path.is_relative_to(ROOT) or base.sha(path) != ref['sha256']:
        raise base.CampaignError('continuation_source_changed:' + str(path))
    return path


def validate_manifest(path, verify_inventory=True):
    path = Path(path).resolve(strict=True)
    m = base.read_json(path)
    if m.get('status') != 'frozen' or m.get('allowed_session_ids') != ALLOWED:
        raise base.CampaignError('continuation_calendar_or_status_changed')
    for name, digest in m['files_sha256'].items():
        checked_ref({'path': name, 'sha256': digest})
    original_path = checked_ref(m['original_campaign'])
    if m['original_campaign']['sha256'] != ORIGINAL_SHA:
        raise base.CampaignError('original_checkpoint_identity_changed')
    original = base.read_json(original_path)
    if (original.get('status') != 'interrupted_review_required' or
            original.get('error') != 'CampaignError:campaign_cancel_requested'):
        raise base.CampaignError('original_interruption_changed')
    checked_ref(m['cancellation'])
    counts = base.read_json(checked_ref(m['checkpoint']['counts']))
    inventory = base.read_json(checked_ref(m['checkpoint']['sources']))
    if counts.get('status') != 'partial_checkpoint_verified':
        raise base.CampaignError('checkpoint_not_verified')
    if verify_inventory:
        for name, entry in inventory.items():
            checked_ref({'path': name, 'sha256': entry['sha256']})
    frozen = base.read_json(checked_ref(m['base_freeze']))
    for name, digest in {**frozen['files_sha256'], **frozen['code_sha256']}.items():
        checked_ref({'path': name, 'sha256': digest})
    config = base.read_json(checked_ref(m['configuration']))
    if config['session_ids'] != [f'navigation-v2-s{i:02}' for i in range(1, 13)]:
        raise base.CampaignError('original_calendar_changed')
    complete = [r for r in original['sessions'] if r['status'] == 'passed']
    if len(complete) != 31 or any(r['session_id'] in ALLOWED for r in complete):
        raise base.CampaignError('consumed_position_or_wrong_checkpoint_count')
    incomplete = [r for r in original['sessions'] if r['status'] != 'passed']
    if [r['session_id'] for r in incomplete] != ALLOWED:
        raise base.CampaignError('remaining_positions_changed')
    for record in incomplete:
        if record.get('execution') or record.get('batch'):
            raise base.CampaignError('remaining_position_has_execution')
        directory = original_path.parent / 'final' / record['session_id']
        if directory.exists() and any(directory.iterdir()):
            raise base.CampaignError('remaining_position_has_files')
    checked_ref(m['prepared_from'])
    if checked_ref(m['session_script']) != base.SESSION_SCRIPT.resolve(strict=True):
        raise base.CampaignError('continuation_executor_disagrees_with_manifest')
    return m


def require_unconsumed_executions(plans, data_root):
    """Refuse retries even when an earlier owned process never wrote a batch."""
    wanted = {p['session_id'] for p in plans}
    for path in Path(data_root).rglob('campaign.json'):
        previous = base.read_json(path)
        for record in previous.get('sessions', []):
            if record.get('session_id') in wanted and (record.get('execution') or record.get('batch')):
                raise base.CampaignError('continuation_position_has_prior_execution:' + str(path))
    for path in Path(data_root).rglob('session-logs'):
        if path.is_dir():
            for sid in wanted:
                if any(path.glob(sid + '.*.log')):
                    raise base.CampaignError('continuation_position_has_prior_process_log:' + str(path / sid))
    for path in Path(data_root).rglob('final'):
        if path.is_dir():
            for sid in wanted:
                directory = path / sid
                if directory.exists() and any(directory.iterdir()):
                    raise base.CampaignError('continuation_position_has_prior_files:' + str(directory))


def run_continuation(args):
    base.identifier(args.campaign_id)
    for key in ('session_timeout_seconds', 'campaign_timeout_seconds', 'cleanup_grace_seconds'):
        base.positive(getattr(args, key), key)
    folder = (args.output_root / args.campaign_id).resolve()
    if not folder.is_relative_to(ROOT / 'artifacts/data') or folder.exists():
        raise base.CampaignError('continuation_destination_must_be_new')
    m = validate_manifest(args.manifest)
    config_path = checked_ref(m['configuration'])
    plans, prepared = base.prepare_inputs(config_path.parent, checked_ref(m['prepared_from']), args.serial)
    plans = [r for r in plans if r['session_id'] in ALLOWED]
    if [r['session_id'] for r in plans] != ALLOWED:
        raise base.CampaignError('remaining_calendar_mismatch')
    manifest_hash = base.sha(args.manifest)
    with base.campaign_lock(ROOT / 'artifacts/data/.campaign-0012.lock', args.campaign_id):
        base.require_unused_positions(plans, ROOT / 'artifacts/data')
        require_unconsumed_executions(plans, ROOT / 'artifacts/data')
        folder.mkdir(parents=True, exist_ok=False)
        (folder / '.gitignore').write_text('*.apk\n**/*.apk\n', encoding='utf-8')
        (folder / '.gitattributes').write_text('* -text\n**/* -text\n', encoding='utf-8')
        state = dict(schema_version=1, mode='assisted', campaign_id=args.campaign_id,
            owner_pid=os.getpid(), status='preparing', started_at_utc=base.now(),
            protocol_version='2.0.1', metric_order=['navigation'], serial=args.serial,
            prepared_from=prepared, session_script=str(base.SESSION_SCRIPT),
            session_script_sha256=base.sha(base.SESSION_SCRIPT), campaign_script_sha256=base.sha(__file__),
            session_timeout_seconds=args.session_timeout_seconds,
            campaign_timeout_seconds=args.campaign_timeout_seconds,
            cleanup_grace_seconds=args.cleanup_grace_seconds, sessions=plans,
            continuation_manifest={'path': str(args.manifest.resolve()), 'sha256': manifest_hash},
            original_campaign=m['original_campaign'], source_period='2026-09-07-continuation',
            resume_policy='fresh_remaining_only_no_replacement_no_automatic_resume')
        persist = lambda: base.atomic_json(folder / 'campaign.json', state)
        persist()
        deadline = time.monotonic() + args.campaign_timeout_seconds
        try:
            state['status'] = 'running'; persist()
            for record in plans:
                base.check_control(folder, deadline)
                if base.sha(args.manifest) != manifest_hash:
                    raise base.CampaignError('continuation_manifest_changed')
                for ref in [m['original_campaign'], m['cancellation'], m['configuration'], m['prepared_from'], m['session_script']]:
                    checked_ref(ref)
                record.update(status='idle', idle_started_at_utc=base.now())
                state['current_session'] = record['session_id']; persist()
                base.event('session_idle', session_id=record['session_id'], seconds=record['idle_seconds'])
                base.idle(folder, record['idle_seconds'], deadline)
                record.update(status='running', idle_finished_at_utc=base.now()); persist()
                command = [sys.executable, '-B', str(base.SESSION_SCRIPT), '--assisted',
                    '--campaign-dir', str(folder), '--metric', 'navigation', '--config', record['config'],
                    '--phase', 'final', '--batch-id', record['session_id'], '--output-root', str(folder),
                    '--serial', args.serial, '--prepared-from', prepared['path']]
                if args.adb:
                    command += ['--adb', str(args.adb.resolve())]
                base.event('session_started', session_id=record['session_id'], metric='navigation')
                execution = base.run_session(command, folder, record, state, persist, deadline,
                    args.session_timeout_seconds, args.cleanup_grace_seconds)
                if execution['exit_code'] != 0:
                    raise base.CampaignError('session_process_failed:' + record['session_id'])
                record['batch'] = base.require_successful_batch(folder/'final'/record['session_id']/'batch.json', record)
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--campaign-id', required=True)
    p.add_argument('--serial', required=True)
    p.add_argument('--output-root', type=Path, default=ROOT/'artifacts/data/benchmark_runs_v2_1')
    p.add_argument('--adb', type=Path)
    p.add_argument('--session-timeout-seconds', type=float, default=7200)
    p.add_argument('--campaign-timeout-seconds', type=float, default=21600)
    p.add_argument('--cleanup-grace-seconds', type=float, default=180)
    try:
        run_continuation(p.parse_args())
        return 0
    except (base.CampaignError, OSError, ValueError, KeyboardInterrupt) as e:
        base.event('failed', error=type(e).__name__ + ':' + str(e))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
