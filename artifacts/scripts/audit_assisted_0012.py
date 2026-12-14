"""Offline audit of all 40 assisted final sessions; never accesses the device.

Run only after acquisition has ended, with the analysis environment frozen in
0011. The only outputs are files in a new audit directory. Canonical parsers,
configuration checks and session-level estimators are reused without changes.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import statistics
import sys
import traceback

import numpy
import scipy

from analyze_protocol_v2 import summarize_batches
from benchmark_protocol import parse_device_conditions, require_layout, verify_apk_abis
from benchmark_runtime import (ROOT, one_event, parse_am_start, parse_events,
                               parse_meminfo, parse_pid, sha_file,
                               validate_navigation, validate_ready)
from collect_benchmark_v2 import build_defines, checked_config, TARGETS
from serve_benchmark_inputs import load_snapshot


METRICS = ('build', 'cold-start', 'memory', 'navigation')
VARIANTS = ('single_package', 'multi_package')
CONFIG_ROOT = ROOT / 'docs/benchmarks/protocol_v2_1'
ORIGINAL_APPS = ROOT / 'artifacts/data/refactor/0011/frozen_apps.json'


class AuditFailure(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise AuditFailure(reason)


def timestamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(result.tzinfo is not None, 'timestamp_without_timezone')
    return result


def seconds_between(start, end):
    value = (timestamp(end) - timestamp(start)).total_seconds()
    require(value >= 0, 'timestamps_out_of_order')
    return value


class OfflineAudit:
    def __init__(self, campaign_dir, output):
        self.campaign_dir = campaign_dir.resolve(strict=True)
        self.output = output.resolve()
        require(self.campaign_dir.is_relative_to(ROOT / 'artifacts/data'),
                'campaign_must_be_under_repository_artifacts_data')
        require(self.output.is_relative_to(ROOT / 'artifacts/data'),
                'audit_output_must_be_under_repository_artifacts_data')
        require(not self.output.is_relative_to(self.campaign_dir),
                'audit_output_must_not_modify_campaign_directory')
        require(not self.output.exists(), 'audit_output_already_exists_preserve_previous_audit')
        self.output.mkdir(parents=True, exist_ok=False)
        self.sources = {}
        self.errors = []
        self.batches = []
        self.rows = []
        self.analyses = {}
        self.apk_summary = None
        self.configs = {}
        self.run_ids = set()
        self.command_total = 0
        self.context = 'initialization'

    def path(self, value, parent=ROOT):
        path = (parent / Path(value)).resolve(strict=True)
        require(path.is_relative_to(ROOT), 'source_outside_repository:' + str(path))
        require(path.is_file(), 'source_not_a_file:' + str(path))
        return path

    def source(self, value, expected=None, size=None, parent=ROOT):
        path = self.path(value, parent)
        key = path.relative_to(ROOT).as_posix()
        if key not in self.sources:
            self.sources[key] = {'bytes': path.stat().st_size, 'sha256': sha_file(path)}
        record = self.sources[key]
        if expected is not None:
            require(record['sha256'] == expected, 'source_hash_mismatch:' + key)
        if size is not None:
            require(record['bytes'] == size, 'source_size_mismatch:' + key)
        return path

    def read(self, value, parent=ROOT):
        return json.loads(self.source(value, parent=parent).read_text(encoding='utf-8-sig'))

    def write(self, name, value):
        destination = self.output / name
        destination.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                          allow_nan=False) + '\n', encoding='utf-8')

    def error(self, context, exception):
        self.errors.append({'context': context, 'type': type(exception).__name__,
                            'error': str(exception), 'requires_new_acquisition': None,
                            'next_action': 'Examinar os arquivos e a causa antes de decidir correção ou recoleta.'})

    def command_records(self, folder, expected_count):
        records = []
        for path in sorted((folder / 'commands').glob('*.json')):
            match = re.fullmatch(r'(\d{5})-(.+)\.json', path.name)
            if not match:
                continue  # Host-condition JSONs are evidence, but not commands.
            record = self.read(path)
            record = dict(record, _index=int(match[1]), _label=match[2], _path=path)
            require(type(record.get('elapsed_ns')) is int and record['elapsed_ns'] >= 0,
                    'invalid_command_elapsed:' + path.name)
            require(not record.get('timed_out') and not record.get('command_error'),
                    'command_timeout_or_error:' + path.name)
            seconds_between(record['started_at_utc'], record['finished_at_utc'])
            for stream in ('stdout', 'stderr'):
                stream_path = self.source(record[stream], record[stream + '_sha256'],
                                          parent=folder / 'commands')
                require(stream_path.parent == folder / 'commands',
                        'command_stream_outside_commands_directory')
                record['_' + stream] = stream_path.read_text(encoding='utf-8', errors='replace')
            records.append(record)
        require([r['_index'] for r in records] == list(range(1, expected_count + 1)),
                'missing_duplicate_or_extra_command_records')
        self.command_total += len(records)
        return records

    @staticmethod
    def select(records, label, *, last=False):
        matches = [record for record in records if record['_label'] == label]
        require(bool(matches), 'missing_command:' + label)
        if not last:
            require(len(matches) == 1, 'ambiguous_command:' + label)
        result = matches[-1]
        require(result['exit_code'] == 0 and not result['timed_out'],
                'command_not_successful:' + label)
        return result

    def host_condition(self, value, config, records, label, folder):
        stored = self.read(folder / 'commands' / (label + '-host-condition.json'))
        require(stored == value, 'host_condition_record_mismatch:' + label)
        policy = config['environment_limits']
        load = value['cpu_percent']
        require(type(load) in (int, float) and math.isfinite(load)
                and 0 <= load <= policy['host_cpu_max_percent'], 'host_cpu_outside_limit')
        require(value['window_seconds'] == policy['host_cpu_window_seconds'], 'host_cpu_window_changed')
        require(value['samples'] and value['samples'][-1]['cpu_percent'] == load,
                'host_cpu_last_sample_mismatch')
        require(value['power_plan_guid'] == policy['host_power_plan_guid'], 'host_power_plan_changed')
        power = self.select(records, label + '-power-plan')
        require(policy['host_power_plan_guid'].lower() in power['_stdout'].lower(),
                'raw_host_power_plan_changed')

    def mirroring(self, saved, records, label):
        require(saved.get('present') is False and saved.get('agent') == 'com.android.tools.screensharing.Main',
                'mirroring_not_confirmed_absent:' + label)
        command = self.select(records, label + '-mirroring')
        require(command['stdout'] == saved['stdout'], 'mirroring_stdout_reference_mismatch')
        require(not command['_stderr'].strip(), 'mirroring_check_stderr')
        lines = command['_stdout'].strip().splitlines()
        require(len(lines) == 1 and re.fullmatch(r'\s*PID\s+NAME\s+ARGS\s*', lines[0]),
                'mirroring_raw_output_not_absent')

    def environment(self, saved, config, records, label):
        battery = self.select(records, label + '-battery')
        thermal = self.select(records, label + '-thermal')
        parsed = parse_device_conditions(battery['_stdout'], thermal['_stdout'], config['environment_limits'])
        require(parsed == saved, 'device_environment_raw_mismatch:' + label)

    def runtime_batch(self, batch, config, records, folder, original_apps):
        require(batch.get('physical_android_validated') is True, 'physical_android_not_validated')
        device, expected = batch['device'], config['expected_device']
        require(device['emulator'] is False and device['serial'] == expected['serial']
                and device['properties'] == expected['properties'], 'device_identity_mismatch')
        for name in ('resolution', 'density'):
            require(self.select(records, 'require-' + name)['_stdout'].strip() == expected[name],
                    'raw_device_' + name + '_changed')
        for name, value in expected['settings_system'].items():
            require(self.select(records, 'require-' + name)['_stdout'].strip() == value,
                    'raw_device_setting_changed:' + name)
        display = batch['display_policy']
        require(display.get('mode') == 'author_managed_read_only'
                and display.get('changed_by_session') is False
                and display.get('restoration_required') is False,
                'unexpected_assisted_display_policy')
        require(self.select(records, 'display-setting-before')['_stdout'].strip()
                == display['original_stay_on_while_plugged_in'], 'display_reading_mismatch')
        self.environment(batch['device_preflight_condition'], config, records, 'preflight')
        self.mirroring(batch['mirroring_post_install'], records, 'post-install')
        prepared = self.read(folder / 'prepared_apps.json')
        require(prepared['apps'] == original_apps['apps'], 'runtime_pair_replaced')
        require(prepared['application_sha256'] == original_apps['application_sha256'],
                'runtime_pair_application_sources_changed')
        require(set(batch['installed_apps']) == set(VARIANTS), 'installed_variants_incomplete')
        for label in ('installed-path', 'installed-sha256'):
            require(sum(r['_label'] == label for r in records) == 2,
                    'unexpected_installed_identity_command_count:' + label)
        installation_end = 0
        for variant in VARIANTS:
            app = original_apps['apps'][variant]
            installed = batch['installed_apps'][variant]
            require(installed['sha256'] == app['sha256']
                    == config['runtime_apk_sha256'][variant], 'installed_hash_not_original')
            install = self.select(records, 'install-' + variant)
            require(install['_index'] > installation_end, 'installation_order_changed')
            require(Path(install['command'][-1]).resolve() == (ROOT / app['path']).resolve(),
                    'installed_local_apk_path_changed')
            following = [r for r in records if r['_index'] > install['_index']]
            path_record = next((r for r in following if r['_label'] == 'installed-path'), None)
            hash_record = next((r for r in following if r['_label'] == 'installed-sha256'), None)
            require(path_record is not None and hash_record is not None, 'missing_installed_raw_identity')
            require(path_record['exit_code'] == hash_record['exit_code'] == 0, 'installed_identity_command_failed')
            require(path_record['command'][-1] == TARGETS[variant]['package'],
                    'installed_package_argument_changed')
            require(path_record['_stdout'].strip() == 'package:' + installed['installed_path'],
                    'installed_path_raw_mismatch')
            require(hash_record['_stdout'].split()[0] == installed['sha256']
                    and hash_record['command'][-1] == installed['installed_path'],
                    'installed_hash_raw_mismatch')
            installation_end = hash_record['_index']
        created = [r for r in records if r['_label'] == 'reverse-create']
        if created:
            require(len(created) == 1, 'reverse_created_more_than_once')
            self.select(records, 'reverse-remove-owned')
            verified = self.select(records, 'reverse-remove-verify')
            require(not any(line.split()[-2:] == ['tcp:8765', 'tcp:8765']
                            for line in verified['_stdout'].splitlines()), 'owned_reverse_not_removed')
        self.source(folder / 'server-requests.jsonl')

    def row_common(self, row, batch, config, folder, records, position):
        require(row['phase'] == 'final' and row['protocol_version'] == '2.0.1'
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

    def build_row(self, row, config, commands):
        artifact = row['artifact']
        path = self.source(artifact['path'], artifact['sha256'], artifact['bytes'])
        require(path.suffix == '.apk' and artifact['sha256'] == row['apk_sha256'],
                'build_artifact_identity_mismatch')
        require(artifact['mode'] == config['mode'] == 'release'
                and sorted(artifact['abis']) == sorted(config['apk_abis']), 'build_mode_or_abis_mismatch')
        verify_apk_abis(path, config['apk_abis'])
        expected_defines = build_defines(config['expected_snapshot_sha256'])
        require(artifact['defines'] == expected_defines, 'build_defines_not_frozen_expected_values')
        for key in ('bytes', 'artifact_mb', 'build_seconds'):
            require(row['metrics'][key] == artifact[key], 'build_metric_artifact_mismatch:' + key)
        require(artifact['artifact_mb'] == artifact['bytes'] / 1_000_000, 'apk_decimal_mb_mismatch')
        build = self.select(commands, 'build-apk')
        require(artifact['build_seconds'] == build['elapsed_ns'] / 1_000_000_000,
                'build_time_differs_from_command')
        require(build['command'][:6] == ['fvm', 'flutter', 'build', 'apk', '--release', '--no-pub'],
                'unexpected_build_command')
        require('--target-platform=android-arm,android-arm64,android-x64' in build['command'],
                'build_target_platform_changed')
        require([arg for arg in build['command'] if arg.startswith('--dart-define=')]
                == ['--dart-define=' + define for define in expected_defines],
                'build_defines_mismatch')
        clean = self.select(commands, 'flutter-clean')
        get = self.select(commands, 'pub-get-offline')
        require(clean['command'] == ['fvm', 'flutter', 'clean']
                and get['command'] == ['fvm', 'flutter', 'pub', 'get', '--offline']
                and clean['_index'] < get['_index'] < build['_index'], 'build_preparation_changed')
        expected_cwd = (ROOT / TARGETS[row['variant']]['cwd']).resolve()
        require(all(Path(command['cwd']).resolve() == expected_cwd for command in (clean, get, build)),
                'build_command_cwd_does_not_match_variant')

    def readiness_before_wait(self, row, config, manifest, commands):
        started = timestamp(row['stabilization_started_at_utc'])
        received = [record for record in commands if record['_label'] == 'instrument-events'
                    and timestamp(record['finished_at_utc']) <= started]
        require(bool(received), 'no_event_receipt_before_stabilization')
        latest = self.select(received, 'instrument-events', last=True)
        events = parse_events(latest['_stdout'], row['run_id'], row['pid'],
                              config['expected_snapshot_sha256'])
        ready = validate_ready(events, manifest)
        require(ready is not None and ready == row['readiness'],
                'readiness_not_received_before_stabilization')

    @staticmethod
    def observation_files(folder, rows):
        expected = {folder / ('observation-' + row['run_id'] + '.json') for row in rows}
        actual = set(folder.glob('observation-*.json'))
        require(actual == expected, 'missing_or_extra_observation_files')

    def runtime_row(self, row, config, manifest, commands):
        variant = row['variant']
        require(row['apk_sha256'] == config['runtime_apk_sha256'][variant], 'row_runtime_apk_changed')
        require(row['absence_before_start'] == {key: None for key in VARIANTS}, 'process_present_before_start')
        for label, key in (('observation-before', 'before'), ('observation-after', 'after')):
            self.mirroring(row['mirroring_' + key], commands, label)
            self.environment(row['environment_' + key], config, commands, label)
        startup_command = self.select(commands, 'am-start')
        require(TARGETS[variant]['package'] + '/.MainActivity' in startup_command['command']
                and startup_command['command'][-1] == row['run_id'], 'am_start_identity_changed')
        for target in TARGETS.values():
            matches = [r for r in commands if r['_label'] == 'pidof'
                       and r['_index'] < startup_command['_index']
                       and r['command'][-1] == target['package']]
            require(matches and matches[-1]['exit_code'] in (0, 1)
                    and not matches[-1]['_stderr'].strip()
                    and parse_pid(matches[-1]['_stdout']) is None, 'raw_process_absence_not_confirmed')
        parsed_startup = parse_am_start(startup_command['_stdout'])
        require(parsed_startup == row['startup_diagnostic'], 'am_start_raw_metric_mismatch')
        after_battery = self.select(commands, 'observation-after-battery')
        live_pid_checks = [r for r in commands if r['_label'] == 'pidof'
                           and startup_command['_index'] < r['_index'] < after_battery['_index']
                           and r['command'][-1] == TARGETS[variant]['package']]
        require(live_pid_checks and all(r['exit_code'] == 0 and not r['_stderr'].strip()
                                       and parse_pid(r['_stdout']) == row['pid'] for r in live_pid_checks),
                'raw_runtime_pid_changed')
        event_command = self.select(commands, 'instrument-events', last=True)
        events = parse_events(event_command['_stdout'], row['run_id'], row['pid'],
                              config['expected_snapshot_sha256'])
        require(events == row['events'], 'events_differ_from_last_raw_logcat_in_row')
        require(one_event(events, 'session_start') is not None, 'missing_raw_session_start')
        if row['metric'] == 'cold-start':
            require(row['metrics'] == parsed_startup, 'cold_start_metric_mismatch')
            return
        ready = validate_ready(events, manifest)
        require(ready is not None and ready == row['readiness'], 'raw_readiness_mismatch')
        require_layout(ready, config)
        self.readiness_before_wait(row, config, manifest, commands)
        waited = seconds_between(row['stabilization_started_at_utc'], row['stabilization_finished_at_utc'])
        require(waited >= config['stabilization_seconds'] == 10, 'fixed_stabilization_shortened')
        require(timestamp(row['started_at_utc']) <= timestamp(row['stabilization_started_at_utc'])
                <= timestamp(row['stabilization_finished_at_utc']) <= timestamp(row['finished_at_utc']),
                'stabilization_outside_observation')
        if row['metric'] == 'memory':
            require(not any(e.get('event') == 'catalog_invalidated' for e in events), 'catalog_lost_at_memory_sample')
            require('memory_later_diagnostic' not in row, 'pilot_memory_diagnostic_in_final')
            memory = self.select(commands, 'meminfo')
            require(memory['command'][-1] == str(row['pid']), 'meminfo_pid_argument_mismatch')
            parsed = parse_meminfo(memory['_stdout'], row['pid'], TARGETS[variant]['package'])
            require(parsed == row['metrics'], 'memory_raw_metric_mismatch')
            require(timestamp(row['stabilization_finished_at_utc']) <= timestamp(memory['started_at_utc'])
                    <= timestamp(memory['finished_at_utc']) <= timestamp(row['memory_sample_at_utc'])
                    <= timestamp(row['finished_at_utc']), 'memory_sample_timestamp_mismatch')
        elif row['metric'] == 'navigation':
            parsed = validate_navigation(events, ready, manifest['target_product_id'])
            require(parsed is not None and parsed == row['metrics'], 'navigation_raw_metric_mismatch')
            image_index = ready['visible_ids'].index(manifest['target_product_id'])
            left, top, width, height = ready['visible_image_rects'][image_index]
            dpr = ready['device_pixel_ratio']
            expected_tap = [round((left + width / 2) * dpr), round((top + height / 2) * dpr)]
            require(row['tap_physical_xy'] == expected_tap, 'navigation_tap_geometry_mismatch')
            tap = self.select(commands, 'tap-first-product')
            require(tap['command'][-2:] == list(map(str, expected_tap)), 'raw_navigation_tap_mismatch')
            require(timestamp(row['stabilization_finished_at_utc']) <= timestamp(tap['started_at_utc']),
                    'navigation_tap_before_stabilization')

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
                and batch['phase'] == 'final' and batch['protocol_version'] == '2.0.1', 'batch_identity_changed')
        require(batch['configuration'] == config
                and batch['configuration_sha256'] == record['config_sha256'], 'batch_configuration_changed')
        require(batch['code_sha256'] == freeze['code_sha256']
                and batch['freeze_manifest_sha256'] == sha_file(ROOT / config['freeze_manifest'])
                and batch['snapshot_sha256'] == config['expected_snapshot_sha256'], 'batch_freeze_code_snapshot_changed')
        control = batch['campaign_control']
        require(control['mode'] == 'assisted'
                and control['stop_policy'] == 'stop_after_first_invalid_observation'
                and control['session_runner_sha256'] == freeze['files_sha256']['artifacts/scripts/session_0012.py'],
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

    def execute(self):
        campaign = self.read(self.campaign_dir / 'campaign.json')
        require(campaign['status'] == 'attempts_completed', 'campaign_not_finished_stop_offline_audit')
        require(campaign['protocol_version'] == '2.0.1' and campaign['mode'] == 'assisted'
                and campaign['metric_order'] == list(METRICS), 'campaign_mode_or_metric_order_changed')
        original_apps = self.read(ORIGINAL_APPS)
        prepared = self.read(self.source(campaign['prepared_from']['path'], campaign['prepared_from']['sha256']))
        require(prepared['apps'] == original_apps['apps']
                and prepared['application_sha256'] == original_apps['application_sha256'],
                'campaign_runtime_pair_changed')
        for variant in VARIANTS:
            app = original_apps['apps'][variant]
            self.source(app['path'], app['sha256'], app['bytes'])
        expected_schedule = []
        frozen = None
        for metric in METRICS:
            path = CONFIG_ROOT / (metric + '.json')
            self.source(path)
            config = checked_config(path, 'final')  # Canonical read-only receipt and pilot checks.
            require(config['analysis_versions'] == {'scipy': scipy.__version__, 'numpy': numpy.__version__},
                    'analysis_versions_differ_from_freeze')
            require(config['metric'] == metric and config['protocol_version'] == '2.0.1',
                    'configuration_metric_or_version_changed')
            receipt = self.read(ROOT / config['freeze_manifest'])
            if frozen is None:
                frozen = receipt
                for name, digest in receipt['files_sha256'].items():
                    self.source(name, digest)
            else:
                require(receipt == frozen, 'mixed_freeze_receipts')
            self.configs[metric] = config
            expected_schedule.extend((metric, sid) for sid in config['session_ids'])
        require(len(expected_schedule) == 40
                and [(r['metric'], r['session_id']) for r in campaign['sessions']] == expected_schedule,
                'campaign_schedule_not_all_and_only_40_ordered_sessions')
        require(sum(2 * (self.configs[m]['warmup_pairs'] + self.configs[m]['observation_pairs'])
                    for m, _ in expected_schedule) == 432, 'unexpected_planned_attempt_count')
        require(sum(self.configs[m]['observation_pairs'] for m, _ in expected_schedule) == 144,
                'unexpected_planned_pair_count')
        require(campaign['session_script_sha256'] == frozen['files_sha256']['artifacts/scripts/session_0012.py']
                and campaign['campaign_script_sha256'] == frozen['files_sha256']['artifacts/scripts/campaign_0012.py'],
                'campaign_successor_source_changed')
        actual_batch_paths = {path.resolve() for path in (self.campaign_dir / 'final').glob('*/batch.json')}
        expected_batch_paths = {self.campaign_dir / 'final' / sid / 'batch.json' for _, sid in expected_schedule}
        require(actual_batch_paths == expected_batch_paths, 'missing_or_extra_final_batch_files')
        paths_by_metric = defaultdict(list)
        failed_metrics = set()
        previous_finished = None
        for record in campaign['sessions']:
            metric, sid = record['metric'], record['session_id']
            self.context = sid
            try:
                config = self.configs[metric]
                require(Path(record['config']).resolve() == CONFIG_ROOT / (metric + '.json')
                        and record['config_sha256'] == sha_file(CONFIG_ROOT / (metric + '.json')),
                        'calendar_configuration_path_or_hash_changed')
                require((record['warmup_pairs'], record['observation_pairs'], record['idle_seconds'])
                        == (config['warmup_pairs'], config['observation_pairs'], config['session_idle_seconds']),
                        'calendar_counts_or_idle_changed')
                if previous_finished is not None:
                    require(timestamp(previous_finished) <= timestamp(record['idle_started_at_utc']),
                            'sessions_overlap_or_out_of_order')
                path = self.batch(record, config, frozen, original_apps)
                paths_by_metric[metric].append(path)
                previous_finished = self.read(path)['finished_at_utc']
                print(json.dumps({'audit_session': sid, 'status': 'passed'}), flush=True)
            except Exception as error:
                self.error(self.context, error)
                failed_metrics.add(metric)
                print(json.dumps({'audit_session': sid, 'status': 'failed', 'error': str(error)}), flush=True)
        if not self.errors:
            require(len(self.rows) == 432 and sum(r['included_in_final'] for r in self.rows) == 288,
                    'audited_final_totals_mismatch')
        for metric in METRICS:
            if metric in failed_metrics:
                continue
            try:
                require(len(paths_by_metric[metric]) == len(self.configs[metric]['session_ids']),
                        'metric_has_missing_audited_sessions')
                analysis = summarize_batches(paths_by_metric[metric], metric, 'final')
                analysis.update(scipy_version=scipy.__version__, numpy_version=numpy.__version__,
                                preliminary=True, new_acquisition_performed=False,
                                interpretation='IC amplo ou desfavorável não dispara recoleta.')
                self.analyses[metric] = analysis
                self.write('analysis_' + metric + '.json', analysis)
            except Exception as error:
                self.error('analysis/' + metric, error)
        if 'build' in self.analyses:
            retained = [r for r in self.rows if r['metric'] == 'build' and r['included_in_final']]
            paired = defaultdict(dict)
            summary = {}
            for variant in VARIANTS:
                rows = [r for r in retained if r['variant'] == variant]
                sizes = sorted({r['metrics']['bytes'] for r in rows})
                summary[variant] = {'artifacts': len(rows), 'unique_sizes_bytes': sizes,
                                    'unique_sizes_mb': [value / 1_000_000 for value in sizes],
                                    'distinct_file_hashes': len({r['apk_sha256'] for r in rows})}
            for row in retained:
                paired[(row['batch_id'], row['pair_id'])][row['variant']] = row['metrics']['bytes']
            differences = [{'batch_id': key[0], 'pair_id': key[1],
                            'difference_bytes': pair['multi_package'] - pair['single_package'],
                            'difference_mb': (pair['multi_package'] - pair['single_package']) / 1_000_000}
                           for key, pair in paired.items()]
            self.apk_summary = {'variants': summary, 'paired_size_differences': differences,
                                'ci95': None, 'note': 'Descrição dos artefatos retidos; sem inferência artificial sobre cópias.'}
            self.write('apk_descriptive.json', self.apk_summary)
        # Preserve a complete source inventory, including logs not directly parsed.
        # No campaign files are modified; no files are silently dropped on hash error.
        for path in sorted(self.campaign_dir.rglob('*')):
            if path.is_file():
                self.source(path)

    def finish(self):
        self.source(Path(__file__))
        status = 'passed' if not self.errors else 'failed'
        counts = {'scheduled_sessions': 40, 'audited_sessions': len(self.batches),
                  'planned_attempts_including_warmup': 432, 'audited_observations': len(self.rows),
                  'audited_retained_observations': sum(r['included_in_final'] for r in self.rows),
                  'audited_retained_pairs': sum(b['retained_pairs'] for b in self.batches),
                  'command_records_verified': self.command_total}
        result = {'status': status, 'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
                  'phase': 'offline_audit', 'campaign_dir': self.campaign_dir.relative_to(ROOT).as_posix(),
                  'new_measurements': 0, 'counts': counts, 'batches': self.batches,
                  'analyses_available': sorted(self.analyses), 'errors': self.errors,
                  'source_inventory': 'sources_sha256.json',
                  'limits': ['Auditoria baseada somente nos arquivos preservados.',
                             'Parsers e estimandos originais; IC pontuais, sem margem prática ou equivalência.',
                             'Condições ambientais disponíveis não demonstram ausência de toda carga de fundo.',
                             'A política de tela assistida não exige display_policy.restored=true.',
                             'Este relatório não substitui a análise detalhada de composição ZIP nem as auditorias 0013–0015.']}
        self.write('sources_sha256.json', self.sources)
        self.write('gaps.json', self.errors)
        self.write('audit.json', result)
        lines = ['# Auditoria offline da campanha assistida 0012', '',
                 '**Estado:** ' + ('Aprovada.' if status == 'passed' else 'Falhou; examinar as lacunas registradas.'), '',
                 f"Foram auditadas {counts['audited_sessions']}/40 sessões e {counts['audited_observations']}/432 observações, incluindo aquecimentos. "
                 f"Pares retidos auditados: {counts['audited_retained_pairs']}/144. Nenhuma medição nova foi realizada.", '',
                 '| Indicador | Sessões | Média pacote único | Média múltiplos pacotes | Diferença múltiplos − único | IC 95% pontual |',
                 '|---|---:|---:|---:|---:|---|']
        units = {'build': 's', 'cold-start': 'ms', 'memory': 'MB', 'navigation': 'ms'}
        labels = {'build': 'Build', 'cold-start': 'Cold start', 'memory': 'PSS', 'navigation': 'Navegação'}
        for metric in METRICS:
            if metric not in self.analyses:
                lines.append(f'| {labels[metric]} | — | — | — | — | Auditoria indisponível ou com falha |')
                continue
            analysis = self.analyses[metric]
            unit = units[metric]
            mean_single = statistics.mean(s['single'] for s in analysis['sessions'])
            mean_multi = statistics.mean(s['multi'] for s in analysis['sessions'])
            primary = analysis['primary_difference']
            ci = primary['ci95']
            ci_text = 'indisponível' if ci is None else f'[{ci[0]:.6f}; {ci[1]:.6f}] {unit}'
            lines.append(f"| {labels[metric]} | {primary['n']} | {mean_single:.6f} {unit} | {mean_multi:.6f} {unit} | {primary['mean']:.6f} {unit} | {ci_text} |")
        lines += ['', 'Esta é uma prévia com o plano analítico original: médias de diferenças pareadas por sessão, '
                  'peso igual e IC t pontuais. Os valores completos estão nos JSONs. IC amplo, contendo zero ou '
                  'desfavorável não justifica recoleta automática nem comprova equivalência.', '',
                  'O APK é descrito separadamente em `apk_descriptive.json`, quando a auditoria de build passa. '
                  'O tamanho usa MB decimal; não foi criado IC sobre cópias idênticas.', '',
                  'Fontes e hashes: `sources_sha256.json`. Verificações e contagens: `audit.json`. '
                  'Lacunas: `gaps.json` (lista vazia quando a auditoria passa).']
        if self.errors:
            lines += ['', 'Erros encontrados:', '']
            lines += ['- ' + item['context'] + ': ' + item['error'] for item in self.errors]
        (self.output / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return 0 if status == 'passed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New directory under artifacts/data, outside the campaign.')
    args = parser.parse_args()
    audit = OfflineAudit(args.campaign_dir, args.output)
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
    sys.exit(main())
