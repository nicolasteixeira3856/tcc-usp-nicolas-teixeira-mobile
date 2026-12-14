"""Revalidate 12 navigation sessions from preserved files, without acquisition.

Uses the frozen instrumental validators and the explicit two-condition adapter.
Adds final chunk completeness, positive duration and cross-receipt consistency.
No estimator, chart, subprocess, device connection or source mutation is run.
"""
import argparse
import base64
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from audit_assisted_0012 import (ROOT, ORIGINAL_APPS, require, seconds_between,
                                 sha_file, timestamp)
from audit_conditions_0023 import ConditionsAudit, allowed_configuration_change
from benchmark_runtime import (CHUNK_PREFIX, EVENT_PREFIX, one_event, parse_events,
                               validate_navigation)

COMBINED = ROOT / 'artifacts/data/refactor/0023/audit-conditions-01/combined_manifest.json'
COMBINED_SHA256 = 'c6f1e27e3ef8bfec9d7e659738cbb661c191453cc1c6e67c320e1d40a64e20f7'
ORIGINAL = ROOT / 'artifacts/data/benchmark_runs_v2_1/assisted-20260906'
CONTINUATION = ROOT / 'artifacts/data/benchmark_runs_v2_1/continuation-20260907-recovery01'
SESSION_IDS = [f'navigation-v2-s{i:02d}' for i in range(1, 13)]


def fragment_inventory(text, run_id, pid, snapshot, *, final):
    """Canonical validation plus explicit detection of incomplete final chunks."""
    events = parse_events(text, run_id, pid, snapshot)
    groups = {}
    direct_records = 0
    for line in text.splitlines():
        prefix = CHUNK_PREFIX if CHUNK_PREFIX in line else EVENT_PREFIX
        if prefix not in line:
            continue
        value = json.loads(line.split(prefix, 1)[1])
        if value.get('run_id') != run_id:
            continue
        if prefix == EVENT_PREFIX:
            direct_records += 1
            continue
        group = groups.setdefault(value['sequence'], {'total': value['total'], 'parts': {}})
        group['parts'][value['part']] = value['payload']
    incomplete = [seq for seq, group in groups.items() if len(group['parts']) != group['total']]
    require(not final or not incomplete, 'incomplete_final_event_chunks:' + str(incomplete))
    return events, {'chunk_groups': len(groups), 'chunk_sequences': sorted(groups),
                    'chunk_parts': sum(len(g['parts']) for g in groups.values()),
                    'direct_records': direct_records, 'incomplete_sequences': incomplete, '_groups': groups}


def strict_navigation(events, ready, target, saved):
    result = validate_navigation(events, ready, target)
    require(result is not None, 'navigation_events_incomplete')
    require(result['navigation_latency_us'] > 0, 'non_positive_navigation_duration')
    require(result == saved, 'reextracted_navigation_differs_from_saved_metrics')
    session = one_event(events, 'session_start')
    require(session is not None and session.get('controlled_data') is True,
            'controlled_data_not_confirmed_by_session_start')
    success = [e for e in events if e['event'] == 'catalog_state' and e.get('status') == 'success']
    require(len(success) == 1 and success[0]['monotonic_us'] < ready['monotonic_us'],
            'catalog_success_not_confirmed_before_readiness')
    require(result['start_monotonic_us'] - ready['monotonic_us'] >= 10_000_000,
            'same_clock_wait_shorter_than_ten_seconds')
    return result


def validate_receipt_history(receipts, row, snapshot):
    """Earlier partial chunks may finish later; already decoded events cannot change."""
    require(bool(receipts), 'missing_event_receipts')
    seen = {}
    chunk_sequences_seen = set()
    chunk_history = {}
    summary = []
    for index, (text, reference) in enumerate(receipts):
        events, fragments = fragment_inventory(text, row['run_id'], row['pid'], snapshot,
                                               final=index == len(receipts) - 1)
        chunk_sequences_seen.update(fragments['chunk_sequences'])
        for seq, group in fragments.pop('_groups').items():
            prior = chunk_history.setdefault(seq, {'total': group['total'], 'parts': {}})
            require(prior['total'] == group['total'], 'chunk_total_changed_between_receipts')
            for part, payload in group['parts'].items():
                require(part not in prior['parts'] or prior['parts'][part] == payload,
                        'chunk_payload_changed_between_receipts')
                prior['parts'][part] = payload
        for event in events:
            seq = event['sequence']
            require(seq not in seen or seen[seq] == event, 'event_changed_between_receipts')
            seen[seq] = event
        summary.append(dict(reference, events=len(events), **fragments))
    require(events == row['events'], 'final_receipt_events_differ_from_observation')
    require(set(seen) == {e['sequence'] for e in events}, 'event_lost_between_receipts')
    require(chunk_sequences_seen.issubset({e['sequence'] for e in events}),
            'partial_event_lost_before_final_receipt')
    final_by_sequence = {e['sequence']: e for e in events}
    for seq, group in chunk_history.items():
        require(len(group['parts']) == group['total'], 'partial_event_never_completed_across_receipts')
        encoded = ''.join(group['parts'][part] for part in range(group['total']))
        reconstructed = json.loads(base64.b64decode(encoded, validate=True).decode('utf-8'))
        require(reconstructed == final_by_sequence[seq], 'reassembled_history_differs_from_final_event')
    return events, summary


def retained_pairs(rows):
    groups = defaultdict(list)
    runs = set()
    for row in rows:
        require(row['run_id'] not in runs, 'duplicate_run_in_traceability')
        runs.add(row['run_id'])
        if row['included_in_final']:
            groups[(row['session_id'], row['pair_id'])].append(row)
    pairs = []
    for (session, pair), items in groups.items():
        require(len(items) == 2 and {r['variant'] for r in items} == {'single_package', 'multi_package'},
                'missing_or_duplicate_variant_in_retained_pair')
        require({r['order_in_pair'] for r in items} == {1, 2}, 'retained_pair_order_conflict')
        for key in ('source_period', 'protocol_version', 'configuration_sha256', 'snapshot_sha256'):
            require(len({r[key] for r in items}) == 1, 'retained_pair_identity_conflict:' + key)
        ordered = sorted(items, key=lambda row: row['order_in_pair'])
        require(timestamp(ordered[0]['finished_at_utc']) <= timestamp(ordered[1]['started_at_utc']),
                'retained_pair_observations_overlap')
        single = next(r for r in items if r['variant'] == 'single_package')
        multi = next(r for r in items if r['variant'] == 'multi_package')
        pairs.append({'session_id': session, 'pair_id': pair, 'source_period': single['source_period'],
                      'protocol_version': single['protocol_version'],
                      'single_run_id': single['run_id'], 'multi_run_id': multi['run_id'],
                      'single_observation_path': single['observation_path'],
                      'multi_observation_path': multi['observation_path'],
                      'single_latency_us': single['navigation_latency_us'],
                      'multi_latency_us': multi['navigation_latency_us']})
    return pairs


def csv_file(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
                          if isinstance(v, (dict, list)) else v for k, v in row.items()} for row in rows)


def verify_server_requests(requests, rows, manifest, snapshot):
    routes = {r['endpoint']: r for r in manifest['responses'] + manifest['images']}
    assigned = defaultdict(list)
    require([r['sequence'] for r in requests] == list(range(1, len(requests) + 1)), 'server_sequence_gap')
    for request in requests:
        expected = routes.get(request['endpoint'])
        require(expected is not None and request['method'] == 'GET' and request['query_present'] is False
                and request['status'] == 200 and request['write_completed'] is True
                and request['body_bytes'] == expected['bytes']
                and request['representation_sha256'] == expected['sha256']
                and request['manifest_sha256'] == snapshot
                and request['snapshot_version'] == manifest['snapshot_version'], 'server_snapshot_response_mismatch')
        matches = [r for r in rows if timestamp(r['started_at_utc']) <= timestamp(request['time_utc'])
                   <= timestamp(r['finished_at_utc'])]
        require(len(matches) == 1, 'server_request_not_in_exactly_one_observation')
        assigned[matches[0]['run_id']].append(request)
    for row in rows:
        endpoints = [r['endpoint'] for r in assigned[row['run_id']]]
        require(endpoints.count('/products') == endpoints.count('/products/1') == 1,
                'server_catalog_or_detail_count_mismatch')
        expected_images = {url.removeprefix(manifest['base_url']) for url in row['visible_image_urls']}
        require(expected_images.issubset(endpoints), 'visible_image_missing_from_server_requests')
    return assigned


class NavigationAudit(ConditionsAudit):
    def __init__(self, combined, output):
        super().__init__(ORIGINAL, CONTINUATION, output)
        self.combined_path = combined
        self.trace = []
        self.receipts = []
        self.sessions = []
        self.command_cache = {}
        self.current_record = None
        self.server_requests_verified = 0
        self.started = datetime.now(timezone.utc).isoformat()

    def command_records(self, folder, expected_count):
        commands = super().command_records(folder, expected_count)
        self.command_cache[folder] = commands
        return commands

    def runtime_row(self, row, config, manifest, commands):
        super().runtime_row(row, config, manifest, commands)
        record = self.current_record
        folder = self.campaign_dir / 'final' / row['batch_id']
        receipts = []
        for command in commands:
            if command['_label'] == 'instrument-events':
                path = folder / 'commands' / command['stdout']
                receipts.append((command['_stdout'], {
                    'command_path': command['_path'].relative_to(ROOT).as_posix(),
                    'command_sha256': sha_file(command['_path']),
                    'raw_path': path.relative_to(ROOT).as_posix(), 'raw_sha256': command['stdout_sha256'],
                    'received_at_utc': command['finished_at_utc']}))
        events, receipt_summary = validate_receipt_history(receipts, row, config['expected_snapshot_sha256'])
        parsed = strict_navigation(events, row['readiness'], manifest['target_product_id'], row['metrics'])
        ready = one_event(events, 'catalog_ready')
        end = one_event(events, 'navigation_complete')
        http = next(e for e in events if e['event'] == 'http_start' and e.get('path') == '/products/1')
        received_before_wait = [r for r in receipt_summary
                               if timestamp(r['received_at_utc']) <= timestamp(row['stabilization_started_at_utc'])]
        require(bool(received_before_wait), 'missing_readiness_receipt_before_wait')
        tap = self.select(commands, 'tap-first-product')
        observation = folder / ('observation-' + row['run_id'] + '.json')
        final_raw = receipt_summary[-1]
        target_index = ready['visible_ids'].index(manifest['target_product_id'])
        item = {
            'session_id': row['batch_id'], 'pair_id': row['pair_id'], 'variant': row['variant'],
            'order_in_pair': row['order_in_pair'], 'run_id': row['run_id'], 'pid': row['pid'],
            'clock_id': parsed['clock_id'], 'source_period': record['source_period'],
            'protocol_version': row['protocol_version'], 'configuration_path': record['configuration']['path'],
            'configuration_sha256': record['configuration']['sha256'],
            'source_campaign_path': record['source_campaign']['path'],
            'source_campaign_sha256': record['source_campaign']['sha256'],
            'batch_path': record['batch_path'], 'batch_sha256': record['batch']['sha256'],
            'observation_path': observation.relative_to(ROOT).as_posix(), 'observation_sha256': sha_file(observation),
            'raw_path': final_raw['raw_path'], 'raw_sha256': final_raw['raw_sha256'],
            'final_event_command_path': final_raw['command_path'], 'final_event_command_sha256': final_raw['command_sha256'],
            'apk_sha256': row['apk_sha256'], 'snapshot_sha256': config['expected_snapshot_sha256'],
            'mode': config['mode'], 'serial': config['expected_device']['serial'],
            'started_at_utc': row['started_at_utc'], 'finished_at_utc': row['finished_at_utc'],
            'warmup': row['warmup'], 'valid': row['valid'], 'included_in_final': row['included_in_final'],
            'primary_session_eligible': row['primary_session_eligible'],
            'exclusion_reason': 'prespecified_warmup' if row['warmup'] else None,
            'readiness_sequence': ready['sequence'], 'readiness_monotonic_us': ready['monotonic_us'],
            'readiness_received_at_utc': received_before_wait[-1]['received_at_utc'],
            'readiness_receipt_path': received_before_wait[-1]['raw_path'],
            'readiness_receipt_sha256': received_before_wait[-1]['raw_sha256'],
            'catalog_status': ready['status'], 'catalog_ids': ready['catalog_ids'],
            'visible_ids': ready['visible_ids'], 'visible_image_urls': ready['visible_urls'],
            'visible_image_rects': ready['visible_image_rects'], 'viewport': ready['viewport'],
            'screen': ready['screen'], 'device_pixel_ratio': ready['device_pixel_ratio'],
            'text_scale_at_14': ready['text_scale_at_14'], 'scroll_offset': ready['scroll_offset'],
            'images_decoded': ready['images_decoded'], 'post_frame_check': ready['post_frame_check'],
            'target_product_id': manifest['target_product_id'], 'target_image_rect': ready['visible_image_rects'][target_index],
            'tap_physical_xy': row['tap_physical_xy'], 'tap_command_path': tap['_path'].relative_to(ROOT).as_posix(),
            'tap_command_sha256': sha_file(tap['_path']),
            'stabilization_started_at_utc': row['stabilization_started_at_utc'],
            'stabilization_finished_at_utc': row['stabilization_finished_at_utc'],
            'stabilization_seconds': seconds_between(row['stabilization_started_at_utc'], row['stabilization_finished_at_utc']),
            'ready_to_start_us': parsed['start_monotonic_us'] - ready['monotonic_us'],
            **parsed, 'unit': 'ms', 'navigation_complete_sequence': end['sequence'],
            'navigation_complete_monotonic_us': end['monotonic_us'],
            'navigation_boundary': end['boundary'], 'detail_http_start_sequence': http['sequence'],
            'detail_http_after_complete_us': http['monotonic_us'] - end['monotonic_us'],
            'event_count': len(events), 'first_event_sequence': events[0]['sequence'],
            'last_event_sequence': events[-1]['sequence'], 'event_receipts': len(receipts),
            'final_chunk_groups': receipt_summary[-1]['chunk_groups'],
            'final_chunk_parts': receipt_summary[-1]['chunk_parts'],
            'final_incomplete_sequences': receipt_summary[-1]['incomplete_sequences'],
            'transient_partial_receipts': sum(bool(r['incomplete_sequences']) for r in receipt_summary[:-1]),
            'environment_before': row['environment_before'], 'environment_after': row['environment_after'],
            'host_cpu_percent': row['host_condition']['cpu_percent'],
            'mirroring_before': row['mirroring_before'], 'mirroring_after': row['mirroring_after'],
            'process_absence_before_start': row['absence_before_start'],
        }
        self.trace.append(item)
        self.receipts.append({'session_id': row['batch_id'], 'run_id': row['run_id'], 'receipts': receipt_summary})

    def execute_navigation(self):
        self.context = 'input_provenance'
        self.source(self.combined_path, COMBINED_SHA256)
        combined = self.read(self.combined_path)
        require(combined['status'] == 'passed' and combined['schema_version'] == 1, 'combined_manifest_not_passed')
        records = [r for r in combined['sessions'] if r['metric'] == 'navigation']
        require([r['session_id'] for r in records] == SESSION_IDS, 'navigation_calendar_changed')
        inventory = self.read(self.combined_path.parent / combined['source_inventory'])
        campaigns = {}
        for name in ('original_campaign', 'continuation_campaign'):
            reference = combined[name]
            campaigns[reference['path']] = self.read(self.reference(reference))
        configs, freezes = {}, {}
        for record in records:
            reference = record['configuration']
            if reference['path'] not in configs:
                config = self.read(self.reference(reference))
                require(config['status'] == 'frozen' and config['mode'] == 'release', 'config_not_frozen_release')
                frozen = self.read(config['freeze_manifest'])
                require(frozen['status'] == 'frozen' and frozen['protocol_version'] == config['protocol_version'],
                        'config_freeze_identity_mismatch')
                for name, digest in {**frozen['files_sha256'], **frozen['code_sha256']}.items():
                    self.source(name, digest)
                require(reference['sha256'] == frozen['files_sha256'][reference['path']], 'configuration_not_in_freeze')
                configs[reference['path']], freezes[reference['path']] = config, frozen
        original_config, changed = (configs[r['configuration']['path']] for r in (records[0], records[-1]))
        allowed_configuration_change(original_config, changed)
        self.amended_config = changed
        recovery = self.read(self.reference(combined['continuation_manifest']))
        self.verify_failed_preparation(recovery)
        require(combined['excluded_preparations'] == [self.failed_preparation], 'excluded_preparation_changed')
        apps = self.read(ORIGINAL_APPS)
        self.source(combined['prepared_from']['path'], combined['prepared_from']['sha256'])
        for app in apps['apps'].values():
            self.source(app['path'], app['sha256'], app['bytes'])
        previous_finished = None
        for index, record in enumerate(records):
            self.context = record['session_id']
            expected_period, expected_protocol = ('original', '2.0.1') if index < 3 else ('continuation', '2.0.2')
            require(record['source_period'] == expected_period and record['protocol_version'] == expected_protocol,
                    'session_period_or_protocol_changed')
            campaign = campaigns[record['source_campaign']['path']]
            matching = [r for r in campaign['sessions'] if r['session_id'] == record['session_id']]
            require(len(matching) == 1, 'session_missing_or_duplicated_in_source_campaign')
            source_record = matching[0]
            require(source_record['batch']['sha256'] == record['batch']['sha256']
                    and self.path(source_record['batch']['path']) == self.path(record['batch']['path'])
                    and source_record['config_sha256'] == record['configuration']['sha256'],
                    'combined_session_differs_from_source_campaign')
            if previous_finished is not None:
                require(timestamp(previous_finished) <= timestamp(source_record['idle_started_at_utc']), 'sessions_overlap')
            self.campaign_dir = self.path(record['source_campaign']['path']).parent
            self.current_record = record
            config, freeze = configs[record['configuration']['path']], freezes[record['configuration']['path']]
            require(config['session_ids'] == SESSION_IDS and config['warmup_pairs'] == 2 and config['observation_pairs'] == 4,
                    'frozen_calendar_or_pair_counts_changed')
            batch_path = self.batch(source_record, config, freeze, apps)
            batch = self.read(batch_path)
            server_path = self.source(batch_path.parent / 'server-requests.jsonl')
            requests = [json.loads(line) for line in server_path.read_text(encoding='utf-8').splitlines() if line.strip()]
            snapshot_manifest = self.read(ROOT / config['snapshot'] / 'manifest.json')
            trace_rows = [r for r in self.trace if r['session_id'] == record['session_id']]
            assigned = verify_server_requests(requests, trace_rows, snapshot_manifest, config['expected_snapshot_sha256'])
            for trace_row in trace_rows:
                associated = assigned[trace_row['run_id']]
                trace_row.update(server_requests_path=server_path.relative_to(ROOT).as_posix(),
                                 server_requests_sha256=sha_file(server_path),
                                 server_request_sequences=[r['sequence'] for r in associated],
                                 server_request_count=len(associated))
            self.server_requests_verified += len(requests)
            previous_finished = batch['finished_at_utc']
            self.sessions.append({'session_id': record['session_id'], 'source_period': expected_period,
                'protocol_version': expected_protocol, 'configuration_sha256': record['configuration']['sha256'],
                'eligible': True, 'attempts': len(batch['observations']), 'warmup_observations': 4,
                'retained_observations': 8, 'retained_pairs': 4, 'invalid_observations': 0,
                'batch_path': record['batch_path'], 'batch_sha256': record['batch']['sha256'],
                'started_at_utc': batch['started_at_utc'], 'finished_at_utc': batch['finished_at_utc'],
                'preflight_condition': batch['device_preflight_condition']})
            print(json.dumps({'audited_session': record['session_id'], 'status': 'passed'}), flush=True)
        pairs = retained_pairs(self.trace)
        require(len(self.trace) == 144 and len(pairs) == 48
                and sum(r['warmup'] for r in self.trace) == 48
                and sum(r['included_in_final'] for r in self.trace) == 96, 'navigation_total_mismatch')
        require(all(sum(p['session_id'] == sid for p in pairs) == 4 for sid in SESSION_IDS), 'session_pair_count_mismatch')
        for name in ('audit_navigation_0015.py', 'audit_conditions_0023.py', 'audit_continuation_0023.py',
                     'audit_assisted_0012.py', 'benchmark_runtime.py', 'benchmark_protocol.py',
                     'continuation_conditions_0023.py', 'serve_benchmark_inputs.py'):
            self.source(ROOT / 'artifacts/scripts' / name)
        for name, saved in self.sources.items():
            if name in inventory:
                require(saved == inventory[name], 'source_changed_since_combined_audit:' + name)
            path = ROOT / name
            require(path.stat().st_size == saved['bytes'] and sha_file(path) == saved['sha256'],
                    'source_changed_during_navigation_audit:' + name)
        thermal = {}
        for period in ('original', 'continuation'):
            rows = [r for r in self.trace if r['source_period'] == period]
            temperatures = [r[key]['battery_temperature_c'] for r in rows for key in ('environment_before', 'environment_after')]
            thermal[period] = {'sessions': sum(s['source_period'] == period for s in self.sessions),
                'attempts': len(rows), 'temperature_before_after_c_range': [min(temperatures), max(temperatures)],
                'protocol_version': rows[0]['protocol_version']}
        summary = {'status': 'passed', 'plan': '0015', 'metric': 'navigation',
            'started_at_utc': self.started, 'finished_at_utc': datetime.now(timezone.utc).isoformat(),
            'input_combined_manifest': {'path': self.combined_path.relative_to(ROOT).as_posix(), 'sha256': COMBINED_SHA256},
            'sessions': len(self.sessions), 'attempts': len(self.trace), 'warmup_observations': 48,
            'retained_observations': 96, 'retained_pairs': len(pairs), 'invalid_observations': 0,
            'not_executed_scheduled_observations': 0, 'eligible_sessions': SESSION_IDS,
            'excluded_preparations': [self.failed_preparation], 'thermal_conditions': thermal,
            'command_records_verified': self.command_total,
            'navigation_command_records_verified': sum(b['command_count'] for b in self.batches),
            'event_receipts_verified': sum(len(r['receipts']) for r in self.receipts),
            'server_requests_verified': self.server_requests_verified,
            'events_reextracted_from_final_receipts': sum(r['event_count'] for r in self.trace),
            'final_incomplete_chunk_groups': 0, 'raw_metric_disagreements': 0,
            'sources_verified': len(self.sources), 'new_acquisition': False,
            'inferential_analysis_performed': False, 'recollection_required': False,
            'boundary': 'immediately_before_pushNamed_to_details_loading_post_frame_callback',
            'positive_duration_verified': True,
            'stabilization_seconds_range': [min(r['stabilization_seconds'] for r in self.trace), max(r['stabilization_seconds'] for r in self.trace)],
            'detail_http_after_complete_us_range': [min(r['detail_http_after_complete_us'] for r in self.trace), max(r['detail_http_after_complete_us'] for r in self.trace)],
            'ready_to_start_us_range': [min(r['ready_to_start_us'] for r in self.trace), max(r['ready_to_start_us'] for r in self.trace)],
            'command': [sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:]],
            'limits': ['No physical presentation, completed rasterization or animation is measured.',
                       'No remote detail availability or ADB input dispatch latency is measured.',
                       'Two acquisition periods and thermal conditions remain explicit; no causal thermal isolation.',
                       'Incomplete final chunks are rejected; earlier partial receipts may complete in a later read.',
                       'HTTP ordering uses the same instrument clock, not incomparable host server timestamps.']}
        for name, value in (('observations', self.trace), ('pairs', pairs), ('sessions', self.sessions)):
            self.write(name + '.json', value)
            csv_file(self.output / (name + '.csv'), value)
        self.write('event_receipts.json', self.receipts)
        self.write('audit.json', summary)
        self.write('findings.json', [])
        self.write('sources_sha256.json', self.sources)
        print(json.dumps(summary), flush=True)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--combined-manifest', type=Path, default=COMBINED)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit = NavigationAudit(args.combined_manifest.resolve(), args.output)
    try:
        audit.execute_navigation()
        return 0
    except Exception as error:
        audit.error(audit.context, error)
        audit.write('audit_failed.json', {'status': 'failed', 'errors': audit.errors, 'new_acquisition': False})
        audit.write('sources_sha256.json', audit.sources)
        raise


if __name__ == '__main__':
    sys.exit(main())
