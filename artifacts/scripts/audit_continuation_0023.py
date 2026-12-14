"""Audit the immutable 31-session campaign plus the nine-session continuation.

Offline only: run after physical collection and cleanup, in the frozen analysis
environment. Reuses the original raw-data auditor and session-level estimator.
The interrupted original is never modified or represented as a completed run.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

from audit_assisted_0012 import (
    CONFIG_ROOT, METRICS, ORIGINAL_APPS, ROOT, VARIANTS, OfflineAudit,
    checked_config, numpy, require, scipy, seconds_between, sha_file,
    summarize_batches, timestamp,
)


ORIGINAL_SHA256 = '744be10cbe029964c4354a8452976bc5dcb588f8a5e9abe5f5987a51f23a6066'
CHECKPOINT = ROOT / 'artifacts/data/refactor/0012/pause-20260906/checkpoint-01'
REMAINING = tuple(f'navigation-v2-s{i:02d}' for i in range(4, 13))
PERIOD_LIMIT = ('A interrupção ocorreu por disponibilidade do autor, após os dados '
                'das primeiras 31 sessões. Navegação 01–03 e 04–12 pertencem a '
                'períodos separados; não se pressupõe igualdade de caches ou '
                'ausência de efeito de período. O pareamento permanece dentro '
                'de cada sessão, sem demonstrar independência entre sessões.')


def calendar_union(original, continuation, expected):
    """Validate identities before any raw-file work; never mutate either input."""
    require(original['status'] == 'interrupted_review_required'
            and original.get('error') == 'CampaignError:campaign_cancel_requested',
            'original_author_pause_not_preserved')
    require(continuation['status'] == 'attempts_completed', 'continuation_not_completed')
    require(original['mode'] == continuation['mode'] == 'assisted'
            and original['protocol_version'] == continuation['protocol_version'] == '2.0.1',
            'campaign_mode_or_protocol_changed')
    require(original['metric_order'] == list(METRICS), 'original_metric_order_changed')
    records = original['sessions']
    require([(r['metric'], r['session_id']) for r in records] == expected
            and len(expected) == len(set(expected)) == 40,
            'original_calendar_not_exactly_40_unique_ordered_positions')
    completed, remaining = records[:31], records[31:]
    require(all(r['status'] == 'passed' for r in completed)
            and completed[-1]['session_id'] == 'navigation-v2-s03',
            'original_completed_prefix_changed')
    require(tuple(r['session_id'] for r in remaining) == REMAINING
            and remaining[0]['status'] == 'interrupted_review_required'
            and 'idle_started_at_utc' in remaining[0]
            and 'idle_finished_at_utc' not in remaining[0]
            and all(r['status'] == 'not_started' for r in remaining[1:])
            and all('execution' not in r and 'batch' not in r for r in remaining),
            'original_remaining_positions_already_consumed_or_changed')
    resumed = continuation['sessions']
    require([(r['metric'], r['session_id']) for r in resumed]
            == [('navigation', sid) for sid in REMAINING]
            and all(r['status'] == 'passed' for r in resumed),
            'continuation_not_all_and_only_nine_remaining_positions')
    combined = completed + resumed
    require([(r['metric'], r['session_id']) for r in combined] == expected,
            'combined_calendar_missing_extra_or_duplicate_positions')
    return completed, resumed


def frozen_before_observations(manifest, continuation):
    frozen = timestamp(manifest['frozen_at_utc'])
    require(tuple(manifest['allowed_session_ids']) == REMAINING,
            'continuation_manifest_allowed_positions_changed')
    require(frozen <= timestamp(continuation['started_at_utc'])
            <= timestamp(continuation['sessions'][0]['idle_started_at_utc']),
            'continuation_started_before_manifest_freeze')


def actual_batch_inventory(campaign_dir, records):
    actual = {p.resolve() for p in (campaign_dir / 'final').glob('*/batch.json')}
    expected = {campaign_dir / 'final' / r['session_id'] / 'batch.json' for r in records}
    require(actual == expected, 'missing_or_extra_batch_files:' + campaign_dir.name)


class ContinuationAudit(OfflineAudit):
    def __init__(self, original, continuation, output):
        original = original.resolve(strict=True)
        continuation = continuation.resolve(strict=True)
        require(original != continuation and not original.is_relative_to(continuation)
                and not continuation.is_relative_to(original), 'campaign_roots_must_be_distinct')
        require(continuation.is_relative_to(ROOT / 'artifacts/data'),
                'continuation_outside_repository_artifacts_data')
        require(not output.resolve().is_relative_to(continuation),
                'audit_output_must_not_modify_continuation_directory')
        super().__init__(original, output)
        self.original_dir = original
        self.continuation_dir = continuation
        self.combined_records = []
        self.periods = None
        self.origins = {}
        self.continuity_reference = None
        self.checkpoint_verified_files = 0

    def reference(self, reference, expected_path=None):
        path = self.source(reference['path'], reference['sha256'])
        if expected_path is not None:
            require(path == expected_path.resolve(), 'reference_path_changed:' + str(expected_path))
        return path

    def configuration(self):
        expected, frozen = [], None
        for metric in METRICS:
            path = self.source(CONFIG_ROOT / (metric + '.json'))
            config = checked_config(path, 'final')
            require(config['analysis_versions'] == {'numpy': numpy.__version__, 'scipy': scipy.__version__},
                    'analysis_versions_differ_from_freeze')
            require(config['metric'] == metric and config['protocol_version'] == '2.0.1',
                    'configuration_identity_changed')
            receipt = self.read(ROOT / config['freeze_manifest'])
            if frozen is None:
                frozen = receipt
                for name, digest in {**frozen['files_sha256'], **frozen['code_sha256']}.items():
                    self.source(name, digest)
            else:
                require(receipt == frozen, 'mixed_frozen_receipts')
            self.configs[metric] = config
            expected.extend((metric, sid) for sid in config['session_ids'])
        return expected, frozen

    def provenance(self, original, continuation, frozen):
        original_path = self.source(self.original_dir / 'campaign.json', ORIGINAL_SHA256)
        resumed_path = self.source(self.continuation_dir / 'campaign.json')
        self.origins = {
            'original': {'path': original_path.relative_to(ROOT).as_posix(), 'sha256': sha_file(original_path),
                         'status': original['status'], 'error': original['error']},
            'continuation': {'path': resumed_path.relative_to(ROOT).as_posix(), 'sha256': sha_file(resumed_path),
                             'status': continuation['status']},
        }
        reference = continuation['continuation_manifest']
        manifest_path = self.reference(reference)
        self.continuity_reference = {'path': manifest_path.relative_to(ROOT).as_posix(),
                                     'sha256': sha_file(manifest_path)}
        manifest = self.read(manifest_path)
        self.reference(manifest['original_campaign'], original_path)
        require(manifest['original_campaign']['sha256'] == ORIGINAL_SHA256,
                'continuation_manifest_original_identity_changed')
        counts_path = self.reference(manifest['checkpoint']['counts'], CHECKPOINT / 'checkpoint_counts.json')
        sources_path = self.reference(manifest['checkpoint']['sources'], CHECKPOINT / 'sources_sha256.json')
        counts, old_sources = self.read(counts_path), self.read(sources_path)
        require(counts['status'] == 'partial_checkpoint_verified'
                and counts['audited_sessions'] == 31 and counts['audited_attempts_including_warmup'] == 324
                and counts['audited_retained_pairs'] == 108 and counts['errors'] == 0,
                'checkpoint_status_or_counts_changed')
        for path, identity in old_sources.items():
            self.source(path, identity['sha256'], identity['bytes'])
        self.checkpoint_verified_files = len(old_sources)
        base_path = ROOT / self.configs['navigation']['freeze_manifest']
        self.reference(manifest['base_freeze'], base_path)
        self.reference(manifest['configuration'], CONFIG_ROOT / 'navigation.json')
        self.reference(manifest['session_script'], ROOT / 'artifacts/scripts/session_0012.py')
        self.reference(manifest['cancellation'], self.original_dir / 'cancel.request')
        require(manifest['files_sha256'], 'empty_continuation_source_inventory')
        for name, digest in manifest['files_sha256'].items():
            self.source(name, digest)
        frozen_before_observations(manifest, continuation)
        original_apps = self.read(ORIGINAL_APPS)
        for campaign in (original, continuation):
            prepared_path = self.reference(campaign['prepared_from'])
            prepared = self.read(prepared_path)
            require(prepared['apps'] == original_apps['apps']
                    and prepared['application_sha256'] == original_apps['application_sha256'],
                    'runtime_pair_changed')
            require(campaign['session_script_sha256'] == frozen['files_sha256']['artifacts/scripts/session_0012.py'],
                    'session_executor_changed')
        self.reference(manifest['prepared_from'], self.path(original['prepared_from']['path']))
        require(original['campaign_script_sha256'] == frozen['files_sha256']['artifacts/scripts/campaign_0012.py'],
                'original_coordinator_changed')
        for app in original_apps['apps'].values():
            self.source(app['path'], app['sha256'], app['bytes'])
        return original_apps

    def execute(self):
        self.context = 'provenance'
        original = self.read(self.original_dir / 'campaign.json')
        continuation = self.read(self.continuation_dir / 'campaign.json')
        expected, frozen = self.configuration()
        completed, resumed = calendar_union(original, continuation, expected)
        original_apps = self.provenance(original, continuation, frozen)
        actual_batch_inventory(self.original_dir, completed)
        actual_batch_inventory(self.continuation_dir, resumed)
        require(all(not (self.original_dir / 'final' / sid).exists() for sid in REMAINING),
                'original_pending_session_directory_appeared')
        by_metric = defaultdict(list)
        previous_finished = None
        period_bounds = {}
        for directory, records, origin in ((self.original_dir, completed, 'original'),
                                            (self.continuation_dir, resumed, 'continuation')):
            # One audit instance shares sources and run_ids across both roots.
            # Only folder resolution changes; raw auditors and estimators do not.
            self.campaign_dir = directory
            period_bounds[origin] = {'first_session_started_at_utc': None, 'last_session_finished_at_utc': None}
            for record in records:
                self.context = record['session_id']
                metric = record['metric']
                config = self.configs[metric]
                config_path = CONFIG_ROOT / (metric + '.json')
                require(self.path(record['config']) == config_path
                        and record['config_sha256'] == sha_file(config_path), 'record_configuration_changed')
                require((record['warmup_pairs'], record['observation_pairs'], record['idle_seconds'])
                        == (config['warmup_pairs'], config['observation_pairs'], config['session_idle_seconds']),
                        'record_counts_or_idle_changed')
                if previous_finished is not None:
                    require(timestamp(previous_finished) <= timestamp(record['idle_started_at_utc']),
                            'sessions_overlap_or_out_of_order')
                batch_path = self.batch(record, config, frozen, original_apps)
                batch = self.read(batch_path)
                previous_finished = batch['finished_at_utc']
                bounds = period_bounds[origin]
                if bounds['first_session_started_at_utc'] is None:
                    bounds['first_session_started_at_utc'] = batch['started_at_utc']
                bounds['last_session_finished_at_utc'] = previous_finished
                by_metric[metric].append(batch_path)
                self.combined_records.append({
                    'metric': metric, 'session_id': record['session_id'], 'status': 'passed',
                    'batch_path': batch_path.relative_to(ROOT).as_posix(),
                    'batch': {'path': batch_path.relative_to(ROOT).as_posix(), 'sha256': sha_file(batch_path)},
                    'source_campaign': self.origins[origin], 'source_period': origin,
                    'configuration': {'path': config_path.relative_to(ROOT).as_posix(), 'sha256': sha_file(config_path)},
                    'eligible': True, 'observations': len(batch['observations']),
                    'retained_pairs': config['observation_pairs'],
                    'started_at_utc': batch['started_at_utc'], 'finished_at_utc': batch['finished_at_utc'],
                })
                print(json.dumps({'audit_session': record['session_id'], 'source_period': origin, 'status': 'passed'}), flush=True)
        self.campaign_dir = self.original_dir
        require(len(self.rows) == 432 and sum(r['included_in_final'] for r in self.rows) == 288
                and len(self.batches) == 40 and sum(b['retained_pairs'] for b in self.batches) == 144,
                'combined_observation_or_pair_totals_mismatch')
        self.periods = {'bounds': period_bounds,
                       'between_periods_seconds': seconds_between(period_bounds['original']['last_session_finished_at_utc'],
                                                                  period_bounds['continuation']['first_session_started_at_utc']),
                       'navigation_original_session_ids': [f'navigation-v2-s{i:02d}' for i in range(1, 4)],
                       'navigation_continuation_session_ids': list(REMAINING), 'limitation': PERIOD_LIMIT,
                       'period_sensitivity_added': False}
        for metric in METRICS:
            self.context = 'analysis/' + metric
            require(len(by_metric[metric]) == len(self.configs[metric]['session_ids']), 'missing_metric_sessions')
            analysis = summarize_batches(by_metric[metric], metric, 'final')
            analysis.update(scipy_version=scipy.__version__, numpy_version=numpy.__version__,
                            preliminary=True, new_acquisition_performed=False,
                            interpretation='IC amplo ou desfavorável não dispara recoleta.')
            if metric == 'navigation':
                analysis['collection_periods'] = self.periods
            self.analyses[metric] = analysis
            self.write('analysis_' + metric + '.json', analysis)
        self.apk_description()
        self.observation_table()
        self.context = 'final_source_inventory'
        # Recheck the original hash at the end as well. Cached identities are not
        # used for this final check, so concurrent alteration cannot pass silently.
        for directory in (self.original_dir, self.continuation_dir):
            for path in sorted(directory.rglob('*')):
                if path.is_file() and path.name != '.gitattributes':
                    self.source(path)
        for name, saved in self.sources.items():
            path = ROOT / name
            require(path.stat().st_size == saved['bytes'] and sha_file(path) == saved['sha256'],
                    'source_changed_during_audit:' + name)
        self.write('combined_manifest.json', {
            'schema_version': 1, 'status': 'passed', 'plan': '0023',
            'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'protocol_version': '2.0.1',
            'mode': 'assisted', 'new_measurements': 0,
            'original_campaign': self.origins['original'], 'continuation_campaign': self.origins['continuation'],
            'continuation_manifest': self.continuity_reference, 'prepared_from': original['prepared_from'],
            'sessions': self.combined_records, 'periods': self.periods,
            'attempts_including_warmup': 432, 'retained_observations': 288, 'retained_pairs': 144,
            'source_inventory': 'sources_sha256.json',
            'note': 'União auditada de duas raízes; o manifesto original permanece interrompido.'})

    def apk_description(self):
        retained = [r for r in self.rows if r['metric'] == 'build' and r['included_in_final']]
        paired, variants = defaultdict(dict), {}
        for variant in VARIANTS:
            rows = [r for r in retained if r['variant'] == variant]
            sizes = sorted({r['metrics']['bytes'] for r in rows})
            variants[variant] = {'artifacts': len(rows), 'unique_sizes_bytes': sizes,
                                 'unique_sizes_mb': [value / 1_000_000 for value in sizes],
                                 'distinct_file_hashes': len({r['apk_sha256'] for r in rows})}
        for row in retained:
            paired[(row['batch_id'], row['pair_id'])][row['variant']] = row['metrics']['bytes']
        differences = [{'batch_id': sid, 'pair_id': pair_id,
                        'difference_bytes': pair['multi_package'] - pair['single_package'],
                        'difference_mb': (pair['multi_package'] - pair['single_package']) / 1_000_000}
                       for (sid, pair_id), pair in paired.items()]
        self.apk_summary = {'variants': variants, 'paired_size_differences': differences,
                            'ci95': None, 'note': 'Descrição dos artefatos retidos; sem inferência sobre cópias.'}
        self.write('apk_descriptive.json', self.apk_summary)

    def observation_table(self):
        records = {r['session_id']: r for r in self.combined_records}
        fields = {'build': ('build_seconds', 's'), 'cold-start': ('total_time_ms', 'ms'),
                  'memory': ('total_pss_mb', 'MB'), 'navigation': ('navigation_latency_ms', 'ms')}
        rows = []
        for row in self.rows:
            record = records[row['batch_id']]
            field, unit = fields[row['metric']]
            rows.append({'metric': row['metric'], 'session_id': row['batch_id'], 'pair_id': row['pair_id'],
                         'run_id': row['run_id'], 'variant': row['variant'], 'order_in_pair': row['order_in_pair'],
                         'warmup': row['warmup'], 'included_in_final': row['included_in_final'],
                         'source_period': record['source_period'], 'value': row['metrics'][field], 'unit': unit,
                         'batch_path': record['batch_path'], 'batch_sha256': record['batch']['sha256'],
                         'observation_path': str(Path(record['batch_path']).parent / ('observation-' + row['run_id'] + '.json')).replace('\\', '/'),
                         'apk_sha256': row['apk_sha256']})
        with (self.output / 'observations.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def finish(self):
        self.campaign_dir = self.original_dir
        self.source(Path(__file__))
        self.source(ROOT / 'artifacts/scripts/test_audit_continuation_0023.py')
        code = super().finish()
        result_path = self.output / 'audit.json'
        result = json.loads(result_path.read_text(encoding='utf-8'))
        result.update(plan='0023', source_campaigns=self.origins,
                      continuation_manifest=self.continuity_reference, collection_periods=self.periods,
                      original_checkpoint_sources_verified=self.checkpoint_verified_files,
                      command=[sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:]])
        result['limits'].append(PERIOD_LIMIT)
        self.write('audit.json', result)
        report = self.output / 'report.md'
        body = report.read_text(encoding='utf-8').replace(
            '# Auditoria offline da campanha assistida 0012',
            '# Auditoria offline da campanha original e da continuação 0023', 1)
        body += '\n## Proveniência e interrupção\n\n' + PERIOD_LIMIT + '\n\n'
        body += ('O estado `interrupted_review_required` da campanha original e seu cancelamento foram preservados. '
                 'As sessões novas mantêm sua própria raiz e manifesto. A união rastreável está em '
                 '`combined_manifest.json` quando a auditoria passa; as observações derivadas estão em '
                 '`observations.csv`. Nenhuma análise adicional de período substituiu a análise principal.\n')
        report.write_text(body, encoding='utf-8')
        return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, required=True, help='Directory containing original campaign.json.')
    parser.add_argument('--continuation', type=Path, required=True, help='Directory containing continuation campaign.json.')
    parser.add_argument('--output', type=Path, required=True, help='New audit directory under artifacts/data.')
    args = parser.parse_args()
    audit = ContinuationAudit(args.original, args.continuation, args.output)
    try:
        audit.execute()
    except Exception as error:
        audit.error(audit.context, error)
        (audit.output / 'error_traceback.txt').write_text(traceback.format_exc(), encoding='utf-8')
    code = audit.finish()
    print(json.dumps({'audit': 'passed' if code == 0 else 'failed',
                      'output': audit.output.relative_to(ROOT).as_posix(), 'new_measurements': 0}), flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
