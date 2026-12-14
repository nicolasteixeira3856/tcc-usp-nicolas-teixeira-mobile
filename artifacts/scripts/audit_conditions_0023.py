"""Offline successor for 31 original sessions and nine under amendment 2.0.2.

The failed preflight is preserved with zero observations. Raw protocol versions,
configuration identities and periods remain visible. This does not modify any
frozen auditor, executor, configuration, raw file or analytical formula.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import traceback

from analyze_protocol_v2 import pair_rows, interval
from audit_assisted_0012 import (
    CONFIG_ROOT, METRICS, ORIGINAL_APPS, ROOT, VARIANTS, OfflineAudit,
    checked_config, numpy, require, scipy, seconds_between, sha_file,
    summarize_batches, timestamp, load_snapshot,
)
from audit_continuation_0023 import (
    CHECKPOINT, ORIGINAL_SHA256, REMAINING, ContinuationAudit,
    actual_batch_inventory, frozen_before_observations,
)
from continuation_conditions_0023 import parse_device_conditions


CONDITIONS_CONFIG = ROOT / 'docs/benchmarks/protocol_v2_2/navigation.json'
CONDITIONS_FREEZE = ROOT / 'artifacts/data/refactor/0023/temperature-amendment/frozen_manifest.json'
FAILED_CAMPAIGN = ROOT / 'artifacts/data/benchmark_runs_v2_1/continuation-20260907'
PRIOR_CONTINUITY = ROOT / 'artifacts/data/refactor/0023/continuation_manifest.json'
PERIOD_LIMIT = (
    'Navegação 01–03 foi adquirida sob 2.0.1 (piso térmico de 20 °C); 04–12 sob '
    '2.0.2 (sem piso, teto de 35 °C e estado térmico 0 preservados), em outro '
    'período. Uma preparação intermediária da sessão 04 falhou a 19,2 °C antes '
    'de qualquer observação e está excluída da amostra. A emenda foi autorizada '
    'após essa falha e antes das nove sessões restantes. A temperatura, o período '
    'e o uso normal entre períodos podem contribuir para a variação. O pareamento '
    'é interno a cada sessão; não se pressupõe igualdade de caches ou independência '
    'entre sessões. A análise principal conserva as 12 sessões com pesos iguais; '
    'não atribui à modularização uma diferença causal isolada da condição térmica.')


def allowed_configuration_change(original, changed):
    """Whitelist the one environmental change and its explicit metadata only."""
    allowed = {'protocol_version', 'purpose', 'freeze_manifest', 'environment_limits'}
    require(set(original) == set(changed), 'configuration_keys_changed')
    require(all(original[key] == changed[key] for key in original if key not in allowed),
            'unapproved_configuration_change')
    require(original['protocol_version'] == '2.0.1' and changed['protocol_version'] == '2.0.2',
            'wrong_configuration_version_transition')
    require(original['status'] == changed['status'] == 'frozen', 'configuration_not_frozen')
    require(isinstance(changed['purpose'], str) and bool(changed['purpose']), 'missing_amendment_purpose')
    require((ROOT / changed['freeze_manifest']).resolve() == CONDITIONS_FREEZE,
            'unexpected_amended_freeze_path')
    old, new = original['environment_limits'], changed['environment_limits']
    require(set(old) == set(new) and old['battery_temp_min_c'] == 20
            and new['battery_temp_min_c'] is None
            and all(old[key] == new[key] for key in old if key != 'battery_temp_min_c'),
            'unapproved_environment_change')
    require(new['battery_temp_max_c'] == 35 and new['thermal_status'] == 0,
            'upper_temperature_or_thermal_status_changed')


def failed_preparation_file_inventory(directory):
    """The recovery chain includes all files, including hidden Git metadata."""
    return {p.relative_to(ROOT).as_posix() for p in directory.rglob('*') if p.is_file()}


def analyze_allowed_conditions(paths, identity_by_session):
    """Canonical session estimator with an explicit allowed identity per session.

    Copied calculations from summarize_batches are retained verbatim in meaning:
    pair_rows, interval, equal session weights, leave-one-out and adjacent blocks.
    The only reader difference is that configuration SHA may differ according to
    the pre-recorded period map. The source objects and their hashes are untouched.
    """
    metric, phase = 'navigation', 'final'
    sessions, all_pairs, invalid, session_statuses = [], [], [], []
    identities, sources, actual_configurations = set(), {}, {}
    paths = sorted(paths, key=lambda p: json.loads(p.read_text(encoding='utf-8'))['started_at_utc'])
    for path in paths:
        batch = json.loads(path.read_text(encoding='utf-8'))
        require(batch['phase'] == phase and batch['metric'] == metric, 'wrong_analysis_phase_or_metric')
        sid = batch['batch_id']
        require(sid not in identities, 'duplicate_analysis_session')
        require(sid in identity_by_session, 'analysis_session_not_permitted')
        identities.add(sid)
        sources[path.relative_to(ROOT).as_posix()] = sha_file(path)
        expected = identity_by_session[sid]
        identity = {key: batch[key] for key in ('code_sha256', 'snapshot_sha256', 'configuration_sha256', 'protocol_version')}
        require(identity == expected, 'analysis_identity_does_not_match_allowed_period:' + sid)
        actual_configurations[sid] = {'configuration_sha256': batch['configuration_sha256'],
                                      'protocol_version': batch['protocol_version']}
        complete = batch.get('session_complete') and batch['status'] == 'passed'
        pairs = pair_rows(batch, allow_incomplete=not complete)
        counts = defaultdict(set)
        for row in batch['observations']:
            counts[row['pair_id']].add(row['variant'])
        session_statuses.append({'session': sid, 'status': batch['status'],
                                 'observations': len(batch['observations']), 'complete': bool(complete),
                                 'failure': batch.get('failure'), 'cleanup_failure': batch.get('cleanup_failure'),
                                 'unpaired_ids': [key for key, variants in counts.items()
                                                  if variants != {'single_package', 'multi_package'}]})
        all_pairs += [dict(pair, session=sid) for pair in pairs]
        invalid += [{'session': sid, 'run_id': r['run_id'], 'reasons': r['invalid_reasons']}
                    for r in batch['observations'] if not r['valid']]
        if not complete:
            continue
        retained = [p for p in pairs if not p['warmup']]
        require(len(retained) == batch['configuration']['observation_pairs'], 'incomplete_analysis_session')
        require(all(r['included_in_final'] == (not r['warmup']) for r in batch['observations']),
                'wrong_analysis_eligibility')
        sessions.append({'session': sid, 'pairs': len(retained),
                         **{k: statistics.mean(p[k] for p in retained) for k in ['single', 'multi', 'difference']}})
    require(identities == set(identity_by_session), 'analysis_missing_scheduled_session')
    differences = [s['difference'] for s in sessions]
    result = {'metric': metric, 'field': 'navigation_latency_ms', 'phase': phase, 'sources_sha256': sources,
              'sessions': sessions, 'pairs_including_warmup': all_pairs, 'invalid_observations': invalid,
              'session_statuses': session_statuses, 'primary_difference': interval(differences, minimum=6),
              'inference_condition': 'Conditional independent approximately normal session means; one host/device, no population-of-devices claim.',
              'pointwise_not_simultaneous': True, 'practical_margin': None,
              'configuration_by_session': actual_configurations,
              'reader_amendment': 'Explicit per-session identity whitelist; no source hash normalization.',
              'comparability_note': PERIOD_LIMIT}
    if len(sessions) >= 2:
        result['leave_one_session_out_mean_range'] = [min(statistics.mean(differences[:i] + differences[i+1:]) for i in range(len(differences))),
                                                      max(statistics.mean(differences[:i] + differences[i+1:]) for i in range(len(differences)))]
        blocks = [statistics.mean(differences[i:i+2]) for i in range(0, len(differences) - 1, 2)]
        result['adjacent_session_blocks_sensitivity'] = {'blocks': blocks, 'omitted_last_if_odd': len(differences) % 2 == 1,
                                                         **interval(blocks, minimum=3)}
        smean = statistics.mean(s['single'] for s in sessions)
        mmean = statistics.mean(s['multi'] for s in sessions)
        result['descriptive_ratio_of_session_means'] = mmean / smean
    return result


class ConditionsAudit(ContinuationAudit):
    def __init__(self, original, continuation, output):
        super().__init__(original, continuation, output)
        self.amended_config = None
        self.amended_freeze = None
        self.failed_preparation = None
        self.identity_by_session = {}

    def configuration(self):
        expected, frozen = super().configuration()
        config_path = self.source(CONDITIONS_CONFIG)
        changed = checked_config(config_path, 'final')
        allowed_configuration_change(self.configs['navigation'], changed)
        receipt = self.read(CONDITIONS_FREEZE)
        require(receipt['status'] == 'frozen' and receipt['protocol_version'] == '2.0.2',
                'amended_protocol_not_frozen')
        require(receipt['code_sha256'] == frozen['code_sha256'], 'experiment_sources_changed')
        for name, digest in receipt['files_sha256'].items():
            self.source(name, digest)
        require(receipt['files_sha256']['artifacts/scripts/session_0023.py'] == sha_file(ROOT / 'artifacts/scripts/session_0023.py'),
                'amended_executor_not_frozen')
        self.amended_config, self.amended_freeze = changed, receipt
        for sid in self.configs['navigation']['session_ids']:
            config = changed if sid in REMAINING else self.configs['navigation']
            path = CONDITIONS_CONFIG if sid in REMAINING else CONFIG_ROOT / 'navigation.json'
            self.identity_by_session[sid] = {
                'code_sha256': frozen['code_sha256'], 'snapshot_sha256': config['expected_snapshot_sha256'],
                'configuration_sha256': sha_file(path), 'protocol_version': config['protocol_version']}
        return expected, frozen

    def environment(self, saved, config, records, label):
        if config['protocol_version'] == '2.0.1':
            return OfflineAudit.environment(self, saved, config, records, label)
        require(config['protocol_version'] == '2.0.2' and config['metric'] == 'navigation',
                'unexpected_environment_protocol')
        battery = self.select(records, label + '-battery')
        thermal = self.select(records, label + '-thermal')
        parsed = parse_device_conditions(battery['_stdout'], thermal['_stdout'], config['environment_limits'])
        require(parsed == saved, 'device_environment_raw_mismatch:' + label)

    def thermal_conditions(self):
        groups = defaultdict(list)
        records = {r['session_id']: r for r in self.combined_records}
        for row in self.rows:
            if row['metric'] != 'navigation':
                continue
            for phase in ('before', 'after'):
                condition = row['environment_' + phase]
                groups[row['batch_id']].append(condition['battery_temperature_c'])
        sessions = []
        for sid, temperatures in groups.items():
            record = records[sid]
            sessions.append({'session_id': sid, 'source_period': record['source_period'],
                             'protocol_version': record['protocol_version'],
                             'recorded_environment_checks': len(temperatures),
                             'minimum_c': min(temperatures), 'maximum_c': max(temperatures),
                             'checks_below_20_c': sum(value < 20 for value in temperatures),
                             'includes_warmup': True,
                             'policy_floor_c': record['environment_limits']['battery_temp_min_c']})
        return {'sessions': sessions, 'unit': 'degrees_Celsius',
                'source': 'Read-only battery measurements immediately before/after each navigation observation.',
                'scope': 'Environment description including warmups; not a new outcome or inferential analysis.'}

    def verify_failed_preparation(self, manifest):
        require(manifest['kind'] == 'single_preflight_recovery_0023'
                and manifest['exception_session_id'] == 'navigation-v2-s04', 'recovery_exception_changed')
        prior_path = self.reference(manifest['prior_continuation_manifest'], PRIOR_CONTINUITY)
        prior = self.read(prior_path)
        for name, digest in prior['files_sha256'].items():
            self.source(name, digest)
        prior_ref = manifest['failed_preparation']
        failed_path = self.reference(prior_ref['campaign'], FAILED_CAMPAIGN / 'campaign.json')
        failed = self.read(failed_path)
        require(failed['status'] == 'interrupted_review_required'
                and failed['error'] == 'CampaignError:session_process_failed:navigation-v2-s04',
                'failed_preparation_cause_changed')
        require(tuple(r['session_id'] for r in failed['sessions']) == REMAINING,
                'failed_preparation_calendar_changed')
        first = failed['sessions'][0]
        require(first['status'] == 'interrupted_review_required'
                and first['execution']['exit_code'] == 1
                and all(r['status'] == 'not_started' and 'batch' not in r and 'execution' not in r
                        for r in failed['sessions'][1:]), 'failed_preparation_consumed_later_positions')
        batch_path = self.reference(prior_ref['batch'], FAILED_CAMPAIGN / 'final/navigation-v2-s04/batch.json')
        batch = self.read(batch_path)
        require(batch['batch_id'] == 'navigation-v2-s04' and batch['protocol_version'] == '2.0.1'
                and batch['observations'] == [] and batch['session_complete'] is False
                and not batch.get('cleanup_failure') and batch['status'] != 'passed',
                'failed_preparation_has_observations_or_cleanup_failure')
        require(batch['failure'].startswith('android_environment_out_of_bounds:'), 'failed_preparation_not_temperature')
        condition = json.loads(batch['failure'].split(':', 1)[1])
        require(condition == {'battery_percent': 66, 'battery_temperature_c': 19.2,
                              'usb_powered': True, 'thermal_status': 0}, 'failed_preparation_condition_changed')
        commands = self.command_records(batch_path.parent, batch['command_count'])
        battery = self.select(commands, 'preflight-battery')
        thermal = self.select(commands, 'preflight-thermal')
        parsed = parse_device_conditions(battery['_stdout'], thermal['_stdout'],
                                         self.amended_config['environment_limits'])
        require(parsed == condition and not any(r['_label'] == 'am-start' for r in commands),
                'failed_preparation_raw_condition_changed_or_app_started')
        for field in ('cancellation', 'stdout', 'stderr', 'inventory'):
            self.reference(prior_ref[field])
        require(prior_ref['files_sha256'], 'missing_failed_preparation_inventory')
        for name, digest in prior_ref['files_sha256'].items():
            self.source(name, digest)
        actual = failed_preparation_file_inventory(FAILED_CAMPAIGN)
        require(actual == set(prior_ref['files_sha256']), 'failed_preparation_files_missing_or_extra')
        require(not list(FAILED_CAMPAIGN.rglob('observation-*.json')),
                'failed_preparation_observation_file_exists')
        require(timestamp(prior['frozen_at_utc']) <= timestamp(failed['started_at_utc'])
                < timestamp(failed['finished_at_utc']) <= timestamp(manifest['frozen_at_utc']),
                'recovery_manifest_chronology_invalid')
        self.failed_preparation = {
            'campaign': prior_ref['campaign'], 'batch': prior_ref['batch'], 'observations': 0,
            'included_in_final': False, 'reason': batch['failure'], 'condition': condition,
            'session_id': 'navigation-v2-s04', 'started_at_utc': failed['started_at_utc'],
            'finished_at_utc': failed['finished_at_utc'], 'files_preserved': len(actual),
            'command_records_verified': len(commands)}

    def finish(self):
        self.source(Path(__file__))
        self.source(ROOT / 'artifacts/scripts/test_audit_conditions_0023.py')
        code = super().finish()
        result = json.loads((self.output / 'audit.json').read_text(encoding='utf-8'))
        result['protocol_versions'] = ['2.0.1', '2.0.2']
        result['excluded_preparations'] = [self.failed_preparation] if self.failed_preparation else []
        result['comparability_note'] = PERIOD_LIMIT
        result['command'] = [sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:]]
        self.write('audit.json', result)
        report = self.output / 'report.md'
        body = report.read_text(encoding='utf-8')
        body += '\n## Mudança térmica autorizada e preparação excluída\n\n' + PERIOD_LIMIT + '\n'
        report.write_text(body, encoding='utf-8')
        return code

    # The following two validators preserve the frozen implementations; only
    # explicit protocol and executor identity checks are version-aware.

    def row_common(self, row, batch, config, folder, records, position):
        require(row['phase'] == 'final' and row['protocol_version'] == config['protocol_version']
                and row['batch_id'] == batch['batch_id'] and row['metric'] == batch['metric'],
                'row_identity_mismatch')
        pair = position // 2
        warmup = pair < config['warmup_pairs']
        phase_pair = pair + 1 if warmup else pair - config['warmup_pairs'] + 1
        order = VARIANTS if pair % 2 == 0 else tuple(reversed(VARIANTS))
        require(row['variant'] == order[position % 2] and row['order_in_pair'] == position % 2 + 1,
                'row_variant_order_changed')
        require(row['pair_id'] == f'{"warmup" if warmup else "final"}-{phase_pair:03d}'
                and row['warmup'] is warmup, 'row_pair_or_warmup_changed')
        require(row['valid'] is True and row['invalid_reasons'] == [], 'invalid_observation')
        require(row['included_in_final'] is (not warmup)
                and row['primary_session_eligible'] is (not warmup), 'row_eligibility_mismatch')
        require(row['run_id'] not in self.run_ids, 'duplicate_run_id')
        self.run_ids.add(row['run_id'])
        require(self.read(folder / ('observation-' + row['run_id'] + '.json')) == row,
                'observation_json_differs_from_batch')
        require(type(row['command_index_start']) is int and type(row['command_index_end']) is int
                and 1 <= row['command_index_start'] <= row['command_index_end'] <= len(records),
                'invalid_row_command_range')
        selected = [r for r in records if row['command_index_start'] <= r['_index'] <= row['command_index_end']]
        seconds_between(row['started_at_utc'], row['finished_at_utc'])
        for command in selected:
            require(timestamp(row['started_at_utc']) <= timestamp(command['started_at_utc'])
                    <= timestamp(command['finished_at_utc']) <= timestamp(row['finished_at_utc']),
                    'command_outside_row_timestamps')
        self.host_condition(row['host_condition'], config, selected, row['run_id'], folder)
        return selected

    def batch(self, record, config, freeze, original_apps):
        folder = self.campaign_dir / 'final' / record['session_id']
        batch_path = self.source(folder / 'batch.json', record['batch']['sha256'])
        require(self.path(record['batch']['path']) == batch_path, 'campaign_batch_path_mismatch')
        batch = self.read(batch_path)
        expected_rows = 2 * (config['warmup_pairs'] + config['observation_pairs'])
        require(record['status'] == 'passed' and batch['status'] == 'passed'
                and batch['session_complete'] is True and not batch.get('failure')
                and not batch.get('cleanup_failure'), 'batch_not_complete_and_passed')
        require(batch['batch_id'] == record['session_id'] and batch['metric'] == record['metric']
                and batch['phase'] == 'final' and batch['protocol_version'] == config['protocol_version'], 'batch_identity_changed')
        require(batch['configuration'] == config
                and batch['configuration_sha256'] == record['config_sha256'], 'batch_configuration_changed')
        require(batch['code_sha256'] == freeze['code_sha256']
                and batch['freeze_manifest_sha256'] == sha_file(ROOT / config['freeze_manifest'])
                and batch['snapshot_sha256'] == config['expected_snapshot_sha256'], 'batch_freeze_code_snapshot_changed')
        control = batch['campaign_control']
        require(control['mode'] == 'assisted'
                and control['stop_policy'] == 'stop_after_first_invalid_observation'
                and control['session_runner_sha256'] == freeze['files_sha256']['artifacts/scripts/session_0012.py' if config['protocol_version'] == '2.0.1' else 'artifacts/scripts/session_0023.py'],
                'batch_session_successor_changed')
        require(Path(control['directory']).resolve() == self.campaign_dir, 'batch_campaign_directory_mismatch')
        require(len(batch['observations']) == expected_rows, 'batch_observation_count_mismatch')
        self.observation_files(folder, batch['observations'])
        require(seconds_between(record['idle_started_at_utc'], record['idle_finished_at_utc'])
                >= config['session_idle_seconds'], 'session_idle_shortened')
        require(timestamp(record['idle_finished_at_utc']) <= timestamp(batch['started_at_utc']),
                'batch_started_before_session_idle_ended')
        execution = record['execution']
        require(execution['exit_code'] == 0 and not execution.get('error')
                and not execution.get('log_capture_errors'), 'session_execution_not_successful')
        for stream in ('stdout', 'stderr'):
            self.source(execution[stream], execution[stream + '_sha256'])
        commands = self.command_records(folder, batch['command_count'])
        self.host_condition(batch['host_preflight_condition'], config, commands, 'preflight', folder)
        require(batch['host']['processor'] == config['expected_host_processor'], 'host_processor_changed')
        require(batch['flutter']['frameworkVersion'] == '3.44.1'
                and batch['flutter']['dartSdkVersion'].startswith('3.12.1'), 'flutter_or_dart_changed')
        snapshot_folder = ROOT / config['snapshot']
        manifest, digest, _ = load_snapshot(snapshot_folder)  # Reads only; no server is created.
        manifest['_folder'] = snapshot_folder.relative_to(ROOT).as_posix()
        require(digest == config['expected_snapshot_sha256'], 'snapshot_digest_mismatch')
        if batch['metric'] != 'build':
            self.runtime_batch(batch, config, commands, folder, original_apps)
        last_index = 0
        for position, row in enumerate(batch['observations']):
            self.context = batch['batch_id'] + '/' + row['run_id']
            require(row['command_index_start'] > last_index, 'overlapping_row_command_ranges')
            selected = self.row_common(row, batch, config, folder, commands, position)
            if batch['metric'] == 'build':
                self.build_row(row, config, selected)
            else:
                self.runtime_row(row, config, manifest, selected)
            last_index = row['command_index_end']
        self.rows.extend(batch['observations'])
        self.batches.append({'path': batch_path.relative_to(ROOT).as_posix(), 'metric': batch['metric'],
                             'batch_id': batch['batch_id'], 'observations': len(batch['observations']),
                             'retained_pairs': config['observation_pairs'], 'command_count': batch['command_count']})
        return batch_path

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
        base_path = CONDITIONS_FREEZE
        self.reference(manifest['base_freeze'], base_path)
        self.reference(manifest['configuration'], CONDITIONS_CONFIG)
        self.reference(manifest['session_script'], ROOT / 'artifacts/scripts/session_0023.py')
        self.reference(manifest['cancellation'], self.original_dir / 'cancel.request')
        require(manifest['files_sha256'], 'empty_continuation_source_inventory')
        for name, digest in manifest['files_sha256'].items():
            self.source(name, digest)
        frozen_before_observations(manifest, continuation)
        self.verify_failed_preparation(manifest)
        require(timestamp(self.amended_freeze['frozen_at_utc']) <= timestamp(manifest['frozen_at_utc']),
                'recovery_manifest_predates_instrumental_freeze')
        original_apps = self.read(ORIGINAL_APPS)
        for campaign in (original, continuation):
            prepared_path = self.reference(campaign['prepared_from'])
            prepared = self.read(prepared_path)
            require(prepared['apps'] == original_apps['apps']
                    and prepared['application_sha256'] == original_apps['application_sha256'],
                    'runtime_pair_changed')
            receipt = frozen if campaign is original else self.amended_freeze
            runner = 'session_0012.py' if campaign is original else 'session_0023.py'
            require(campaign['session_script_sha256'] == receipt['files_sha256']['artifacts/scripts/' + runner],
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
                config = self.amended_config if origin == 'continuation' else self.configs[metric]
                config_path = CONDITIONS_CONFIG if origin == 'continuation' else CONFIG_ROOT / (metric + '.json')
                require(self.path(record['config']) == config_path
                        and record['config_sha256'] == sha_file(config_path), 'record_configuration_changed')
                require((record['warmup_pairs'], record['observation_pairs'], record['idle_seconds'])
                        == (config['warmup_pairs'], config['observation_pairs'], config['session_idle_seconds']),
                        'record_counts_or_idle_changed')
                if previous_finished is not None:
                    require(timestamp(previous_finished) <= timestamp(record['idle_started_at_utc']),
                            'sessions_overlap_or_out_of_order')
                batch_path = self.batch(record, config, self.amended_freeze if origin == 'continuation' else frozen, original_apps)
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
                    'retained_pairs': config['observation_pairs'], 'protocol_version': config['protocol_version'],
                    'environment_limits': config['environment_limits'],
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
                       'period_sensitivity_added': False, 'excluded_preparations': [self.failed_preparation],
                       'configuration_by_session': {sid: {'protocol_version': identity['protocol_version'],
                                                        'configuration_sha256': identity['configuration_sha256']}
                                                    for sid, identity in self.identity_by_session.items()}}
        self.periods['thermal_conditions'] = self.thermal_conditions()
        self.write('thermal_conditions.json', self.periods['thermal_conditions'])
        for metric in METRICS:
            self.context = 'analysis/' + metric
            require(len(by_metric[metric]) == len(self.configs[metric]['session_ids']), 'missing_metric_sessions')
            analysis = (analyze_allowed_conditions(by_metric[metric], self.identity_by_session) if metric == 'navigation'
                        else summarize_batches(by_metric[metric], metric, 'final'))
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
            'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'protocol_versions': ['2.0.1', '2.0.2'],
            'mode': 'assisted', 'new_measurements': 0,
            'original_campaign': self.origins['original'], 'continuation_campaign': self.origins['continuation'],
            'continuation_manifest': self.continuity_reference, 'prepared_from': original['prepared_from'],
            'sessions': self.combined_records, 'periods': self.periods,
            'excluded_preparations': [self.failed_preparation], 'comparability_note': PERIOD_LIMIT,
            'attempts_including_warmup': 432, 'retained_observations': 288, 'retained_pairs': 144,
            'source_inventory': 'sources_sha256.json',
            'note': 'União auditada de duas raízes; o manifesto original permanece interrompido.'})


def calendar_union(original, continuation, expected):
    """Validate identities before any raw-file work; never mutate either input."""
    require(original['status'] == 'interrupted_review_required'
            and original.get('error') == 'CampaignError:campaign_cancel_requested',
            'original_author_pause_not_preserved')
    require(continuation['status'] == 'attempts_completed', 'continuation_not_completed')
    require(original['mode'] == continuation['mode'] == 'assisted'
            and original['protocol_version'] == '2.0.1' and continuation['protocol_version'] == '2.0.2',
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, required=True, help='Directory containing original campaign.json.')
    parser.add_argument('--continuation', type=Path, required=True, help='Directory containing continuation campaign.json.')
    parser.add_argument('--output', type=Path, required=True, help='New audit directory under artifacts/data.')
    args = parser.parse_args()
    audit = ConditionsAudit(args.original, args.continuation, args.output)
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
