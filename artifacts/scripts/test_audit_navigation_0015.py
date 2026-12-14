"""Mutation tests of preserved navigation events; no device or source mutation."""
import base64
import copy
import json
from pathlib import Path
import unittest

from audit_navigation_0015 import (ROOT, CHUNK_PREFIX, EVENT_PREFIX, fragment_inventory,
                                  retained_pairs, strict_navigation, validate_receipt_history,
                                  verify_server_requests)


class NavigationAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT / 'artifacts/data/benchmark_runs_v2_1/assisted-20260906/final/navigation-v2-s01'
        cls.batch = json.loads((folder / 'batch.json').read_text(encoding='utf-8'))
        cls.row = cls.batch['observations'][0]
        cls.folder = folder
        cls.snapshot = cls.batch['snapshot_sha256']

    def events(self):
        return copy.deepcopy(self.row['events'])

    @staticmethod
    def text(events):
        return '\n'.join(EVENT_PREFIX + json.dumps(event) for event in events)

    def parse(self, events):
        return fragment_inventory(self.text(events), self.row['run_id'], self.row['pid'], self.snapshot, final=True)

    def test_should_reextract_real_navigation_exactly(self):
        parsed, _ = self.parse(self.events())
        self.assertEqual(strict_navigation(parsed, self.row['readiness'], 1, self.row['metrics']), self.row['metrics'])

    def test_should_reject_zero_duration_accepted_by_older_parser(self):
        events = self.events()
        end = events[6]
        end['first_frame_monotonic_us'] = end['start_monotonic_us']
        end['navigation_latency_us'] = 0
        with self.assertRaisesRegex(ValueError, 'non_positive_navigation_duration'):
            strict_navigation(events, self.row['readiness'], 1, self.row['metrics'])

    def test_should_reject_http_at_navigation_closing_event(self):
        events = self.events()
        events[7]['monotonic_us'] = events[6]['monotonic_us']
        with self.assertRaisesRegex(ValueError, 'detail_http_inside_navigation_window'):
            strict_navigation(events, self.row['readiness'], 1, self.row['metrics'])

    def test_should_reject_changed_pid(self):
        events = self.events()
        events[6]['pid'] += 1
        with self.assertRaisesRegex(ValueError, 'event_identity_mismatch'):
            self.parse(events)

    def test_should_reject_changed_snapshot(self):
        events = self.events()
        events[6]['snapshot_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'event_identity_mismatch'):
            self.parse(events)

    def test_should_reject_changed_clock(self):
        events = self.events()
        events[6]['clock_id'] = 'other-clock'
        with self.assertRaisesRegex(ValueError, 'inconsistent_clock'):
            self.parse(events)

    def test_should_reject_missing_event(self):
        events = self.events()
        del events[4]
        with self.assertRaisesRegex(ValueError, 'missing_event_sequence'):
            self.parse(events)

    def test_should_reject_nonmonotonic_events(self):
        events = self.events()
        events[7]['monotonic_us'] = events[6]['monotonic_us'] - 1
        with self.assertRaisesRegex(ValueError, 'non_monotonic_events'):
            self.parse(events)

    def incomplete_chunk(self):
        event = copy.deepcopy(self.row['events'][-1])
        event['sequence'] = 11
        payload = base64.b64encode(json.dumps(event).encode()).decode()
        return {'run_id': self.row['run_id'], 'pid': self.row['pid'], 'sequence': 11,
                'part': 0, 'total': 2, 'payload': payload[:len(payload)//2]}

    def test_should_reject_terminal_incomplete_chunk_hidden_by_old_parser(self):
        raw = self.text(self.events()) + '\n' + CHUNK_PREFIX + json.dumps(self.incomplete_chunk())
        with self.assertRaisesRegex(ValueError, 'incomplete_final_event_chunks'):
            fragment_inventory(raw, self.row['run_id'], self.row['pid'], self.snapshot, final=True)

    def test_should_preserve_transient_partial_chunk_for_later_completion(self):
        raw = self.text(self.events()) + '\n' + CHUNK_PREFIX + json.dumps(self.incomplete_chunk())
        events, info = fragment_inventory(raw, self.row['run_id'], self.row['pid'], self.snapshot, final=False)
        self.assertEqual(events, self.row['events'])
        self.assertEqual(info['incomplete_sequences'], [11])

    def test_should_reject_conflicting_chunk_duplicate(self):
        chunk = self.incomplete_chunk()
        conflicting = dict(chunk, payload='other')
        raw = self.text(self.events()) + '\n' + CHUNK_PREFIX + json.dumps(chunk) + '\n' + CHUNK_PREFIX + json.dumps(conflicting)
        with self.assertRaisesRegex(ValueError, 'conflicting_event_chunk'):
            fragment_inventory(raw, self.row['run_id'], self.row['pid'], self.snapshot, final=True)

    def test_should_reject_partial_terminal_event_lost_in_later_read(self):
        partial = self.text(self.events()) + '\n' + CHUNK_PREFIX + json.dumps(self.incomplete_chunk())
        with self.assertRaisesRegex(ValueError, 'partial_event_lost_before_final_receipt'):
            validate_receipt_history([(partial, {}), (self.text(self.events()), {})], self.row, self.snapshot)

    def test_should_accept_partial_event_completed_in_later_read(self):
        payload = base64.b64encode(json.dumps(self.events()[-1]).encode()).decode()
        chunk = dict(self.incomplete_chunk(), sequence=10, payload=payload[:len(payload)//2])
        partial = self.text(self.events()[:-1]) + '\n' + CHUNK_PREFIX + json.dumps(chunk)
        second = dict(chunk, part=1, payload=payload[len(payload)//2:])
        complete = partial + '\n' + CHUNK_PREFIX + json.dumps(second)
        events, _ = validate_receipt_history([(partial, {}), (complete, {})], self.row, self.snapshot)
        self.assertEqual(events, self.row['events'])

    def test_should_reject_chunk_payload_changed_between_reads(self):
        payload = base64.b64encode(json.dumps(self.events()[-1]).encode()).decode()
        chunk = dict(self.incomplete_chunk(), sequence=10, payload='changed')
        first = self.text(self.events()[:-1]) + '\n' + CHUNK_PREFIX + json.dumps(chunk)
        valid_first = dict(chunk, payload=payload[:len(payload)//2])
        second = dict(chunk, part=1, payload=payload[len(payload)//2:])
        final = self.text(self.events()[:-1]) + '\n' + CHUNK_PREFIX + json.dumps(valid_first) + '\n' + CHUNK_PREFIX + json.dumps(second)
        with self.assertRaisesRegex(ValueError, 'chunk_payload_changed_between_receipts'):
            validate_receipt_history([(first, {}), (final, {})], self.row, self.snapshot)

    def test_should_reject_changed_event_across_reads(self):
        first = self.events()
        first[4]['status'] = 'other'
        with self.assertRaisesRegex(ValueError, 'event_changed_between_receipts'):
            validate_receipt_history([(self.text(first), {}), (self.text(self.events()), {})], self.row, self.snapshot)

    def test_should_reject_missing_catalog_success(self):
        events = self.events()
        events[4]['status'] = 'loading'
        with self.assertRaisesRegex(ValueError, 'catalog_success_not_confirmed'):
            strict_navigation(events, self.row['readiness'], 1, self.row['metrics'])

    def test_should_reject_uncontrolled_data(self):
        events = self.events()
        events[0]['controlled_data'] = False
        with self.assertRaisesRegex(ValueError, 'controlled_data_not_confirmed'):
            strict_navigation(events, self.row['readiness'], 1, self.row['metrics'])

    def pair(self):
        return [dict(session_id=r['batch_id'], pair_id=r['pair_id'], variant=r['variant'],
                     order_in_pair=r['order_in_pair'], run_id=r['run_id'], included_in_final=True,
                     source_period='original', protocol_version='2.0.1', configuration_sha256=self.batch['configuration_sha256'],
                     snapshot_sha256=self.snapshot, started_at_utc=r['started_at_utc'], finished_at_utc=r['finished_at_utc'],
                     observation_path=str(self.folder / ('observation-' + r['run_id'] + '.json')),
                     navigation_latency_us=r['metrics']['navigation_latency_us']) for r in self.batch['observations'][4:6]]

    def test_should_reject_incomplete_retained_pair(self):
        with self.assertRaisesRegex(ValueError, 'missing_or_duplicate_variant'):
            retained_pairs(self.pair()[:1])

    def test_should_reject_pair_with_mixed_configuration(self):
        pair = self.pair()
        pair[1]['configuration_sha256'] = 'other'
        with self.assertRaisesRegex(ValueError, 'retained_pair_identity_conflict'):
            retained_pairs(pair)

    def test_should_reject_overlapping_pair_observations(self):
        pair = self.pair()
        pair[1]['started_at_utc'] = pair[0]['started_at_utc']
        with self.assertRaisesRegex(ValueError, 'retained_pair_observations_overlap'):
            retained_pairs(pair)

    def test_should_keep_real_pair_source_identifiers(self):
        pair = self.pair()
        result = retained_pairs(pair)
        self.assertEqual(result[0]['single_run_id'], pair[0]['run_id'])
        self.assertEqual(result[0]['multi_run_id'], pair[1]['run_id'])

    def test_should_reject_wrong_server_response_digest(self):
        manifest = json.loads((ROOT / 'artifacts/data/benchmark_inputs/dummyjson-v1/manifest.json').read_text())
        requests = [json.loads(line) for line in (self.folder / 'server-requests.jsonl').read_text().splitlines()]
        requests[0]['representation_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'server_snapshot_response_mismatch'):
            verify_server_requests(requests, [], manifest, self.snapshot)


if __name__ == '__main__':
    unittest.main()
