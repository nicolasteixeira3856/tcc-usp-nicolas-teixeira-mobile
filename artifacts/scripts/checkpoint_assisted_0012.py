"""Read-only integrity checkpoint of the 31 completed sessions at the author's pause.

Reuses OfflineAudit.batch and frozen configuration checks. It does not call the
40-session execute/finish flow, calculate estimates, use ADB, or acquire data.
Every invocation requires a new output directory and preserves earlier attempts.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

from audit_assisted_0012 import (CONFIG_ROOT, METRICS, ORIGINAL_APPS, ROOT,
                                 OfflineAudit, checked_config, require, sha_file,
                                 timestamp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit = OfflineAudit(args.campaign_dir, args.output)
    ignored_metadata = []
    freeze_count = 0
    pending = []
    campaign = {}
    started = datetime.now(timezone.utc).isoformat()
    try:
        campaign = audit.read(audit.campaign_dir / 'campaign.json')
        require(campaign['status'] == 'interrupted_review_required'
                and campaign['error'] == 'CampaignError:campaign_cancel_requested',
                'checkpoint_requires_recorded_author_pause')
        require(campaign['protocol_version'] == '2.0.1' and campaign['mode'] == 'assisted'
                and campaign['metric_order'] == list(METRICS), 'campaign_mode_changed')
        expected = []
        frozen = None
        for metric in METRICS:
            config_path = CONFIG_ROOT / (metric + '.json')
            config = checked_config(config_path, 'final')
            audit.source(config_path)
            require(config['metric'] == metric and config['protocol_version'] == '2.0.1',
                    'checkpoint_config_identity_changed')
            receipt = audit.read(ROOT / config['freeze_manifest'])
            if frozen is None:
                frozen = receipt
                for name, digest in receipt['files_sha256'].items():
                    audit.source(name, digest)
                for name, digest in receipt['code_sha256'].items():
                    audit.source(name, digest)
                freeze_count = len(receipt['files_sha256'])
                require(freeze_count == 1938, 'unexpected_frozen_source_count')
            else:
                require(receipt == frozen, 'mixed_frozen_receipts')
            audit.configs[metric] = config
            expected.extend((metric, sid) for sid in config['session_ids'])
        records = campaign['sessions']
        actual = [(r['metric'], r['session_id']) for r in records]
        require(actual == expected and len(expected) == 40
                and len(set(actual)) == 40, 'calendar_positions_missing_extra_or_duplicated')
        completed, remaining = records[:31], records[31:]
        require(all(r['status'] == 'passed' for r in completed)
                and completed[-1]['session_id'] == 'navigation-v2-s03',
                'completed_prefix_not_exactly_31_through_navigation03')
        require(len(remaining) == 9 and remaining[0]['session_id'] == 'navigation-v2-s04'
                and remaining[0]['status'] == 'interrupted_review_required'
                and 'idle_started_at_utc' in remaining[0]
                and 'idle_finished_at_utc' not in remaining[0]
                and all(r['status'] == 'not_started' for r in remaining[1:]),
                'remaining_suffix_not_nine_unmeasured_navigation_sessions')
        for record in remaining:
            folder = audit.campaign_dir / 'final' / record['session_id']
            require('execution' not in record and 'batch' not in record and not folder.exists(),
                    'pending_calendar_position_has_execution_or_observation_evidence')
            pending.append({'session_id': record['session_id'], 'metric': record['metric'],
                            'status_in_original_campaign': record['status'],
                            'observations_consumed': 0,
                            'idle_started_only': 'idle_started_at_utc' in record})
        expected_paths = {audit.campaign_dir / 'final' / r['session_id'] / 'batch.json'
                          for r in completed}
        require({p.resolve() for p in (audit.campaign_dir / 'final').glob('*/batch.json')}
                == expected_paths, 'campaign_has_missing_or_extra_completed_batch_files')
        original_apps = audit.read(ORIGINAL_APPS)
        prepared = audit.read(audit.source(campaign['prepared_from']['path'],
                                          campaign['prepared_from']['sha256']))
        require(prepared['apps'] == original_apps['apps']
                and prepared['application_sha256'] == original_apps['application_sha256'],
                'runtime_pair_changed')
        for app in original_apps['apps'].values():
            audit.source(app['path'], app['sha256'], app['bytes'])
        require(campaign['session_script_sha256'] == frozen['files_sha256']['artifacts/scripts/session_0012.py']
                and campaign['campaign_script_sha256'] == frozen['files_sha256']['artifacts/scripts/campaign_0012.py'],
                'campaign_source_identity_changed')
        previous_finished = None
        for record in completed:
            audit.context = record['session_id']
            try:
                config = audit.configs[record['metric']]
                path = CONFIG_ROOT / (record['metric'] + '.json')
                require(Path(record['config']).resolve() == path
                        and record['config_sha256'] == sha_file(path), 'record_configuration_changed')
                require((record['warmup_pairs'], record['observation_pairs'], record['idle_seconds'])
                        == (config['warmup_pairs'], config['observation_pairs'], config['session_idle_seconds']),
                        'record_pair_counts_or_idle_changed')
                if previous_finished is not None:
                    require(timestamp(previous_finished) <= timestamp(record['idle_started_at_utc']),
                            'completed_sessions_overlap')
                batch_path = audit.batch(record, config, frozen, original_apps)
                previous_finished = audit.read(batch_path)['finished_at_utc']
                print(json.dumps({'checkpoint_session': record['session_id'], 'status': 'passed'}), flush=True)
            except Exception as error:
                audit.error(audit.context, error)
                print(json.dumps({'checkpoint_session': record['session_id'], 'status': 'failed',
                                  'error': str(error)}), flush=True)
        if not audit.errors:
            require(len(audit.rows) == 324 and len(audit.batches) == 31
                    and sum(r['included_in_final'] for r in audit.rows) == 216
                    and sum(b['retained_pairs'] for b in audit.batches) == 108
                    and not any(not row['valid'] for row in audit.rows), 'completed_checkpoint_totals_changed')
    except Exception as error:
        audit.error(audit.context, error)
        (audit.output / 'error_traceback.txt').write_text(traceback.format_exc(), encoding='utf-8')
    # Preserve all campaign artifacts, including APKs, observations, command logs,
    # session logs and interruption events, even if a semantic audit failed.
    for path in sorted(audit.campaign_dir.rglob('*')):
        if not path.is_file():
            continue
        if path.name == '.gitattributes':
            ignored_metadata.append(path.relative_to(ROOT).as_posix())
            continue
        try:
            audit.source(path)
        except Exception as error:
            audit.error('inventory/' + path.relative_to(ROOT).as_posix(), error)
    audit.source(Path(__file__))
    audit.source(ROOT / 'artifacts/scripts/audit_assisted_0012.py')
    result = {'status': 'partial_checkpoint_verified' if not audit.errors else 'partial_checkpoint_audit_failed',
              'started_at_utc': started, 'finished_at_utc': datetime.now(timezone.utc).isoformat(),
              'campaign_dir': audit.campaign_dir.relative_to(ROOT).as_posix(),
              'campaign_original_status': campaign.get('status'),
              'campaign_finished_at_utc': campaign.get('finished_at_utc'),
              'last_completed_session': 'navigation-v2-s03',
              'full_campaign_completed': False, 'new_observations': 0,
              'statistical_analysis_performed': False, 'frozen_files_verified': freeze_count,
              'audited_sessions': len(audit.batches), 'audited_sessions_by_metric': dict(Counter(b['metric'] for b in audit.batches)),
              'audited_attempts_including_warmup': len(audit.rows),
              'audited_retained_observations': sum(r['included_in_final'] for r in audit.rows),
              'audited_retained_pairs': sum(b['retained_pairs'] for b in audit.batches),
              'audited_invalid_observations': sum(not r['valid'] for r in audit.rows),
              'command_records_verified': audit.command_total, 'pending_positions': pending,
              'source_inventory_files': len(audit.sources), 'ignored_git_metadata': ignored_metadata,
              'git_metadata_note': 'Campaign .gitattributes excluded from acquisition inventory; parent Git attributes are outside campaign scope. Frozen attributes remain verified.',
              'command': [sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:]],
              'errors': len(audit.errors),
              'resumption_note': 'Preserve completed data. Navigation04 idle did not consume any observation. No automatic resume or replacement.'}
    audit.write('sources_sha256.json', audit.sources)
    audit.write('audit_errors.json', audit.errors)
    audit.write('checkpoint_counts.json', result)
    print(json.dumps({'status': result['status'], 'sessions': len(audit.batches),
                      'attempts': len(audit.rows), 'errors': len(audit.errors),
                      'output': audit.output.relative_to(ROOT).as_posix()}), flush=True)
    return 1 if audit.errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
