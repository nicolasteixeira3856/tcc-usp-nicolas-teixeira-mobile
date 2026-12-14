"""Synthetic regressions for the two-origin reader; no ADB, builds or real data."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_continuation_0023 as audit
import analyze_protocol_v2 as analysis


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.expected = [(metric, f'{metric}-v2-s{i:02d}')
                         for metric, count in [('build', 8), ('cold-start', 12), ('memory', 8), ('navigation', 12)]
                         for i in range(1, count + 1)]
        records = [{'metric': metric, 'session_id': sid, 'status': 'passed' if pos < 31 else 'not_started'}
                   for pos, (metric, sid) in enumerate(self.expected)]
        records[31].update(status='interrupted_review_required', idle_started_at_utc='2026-09-07T01:40:00+00:00')
        self.original = {'status': 'interrupted_review_required', 'error': 'CampaignError:campaign_cancel_requested',
                         'mode': 'assisted', 'protocol_version': '2.0.1', 'metric_order': list(audit.METRICS),
                         'sessions': records}
        self.continuation = {'status': 'attempts_completed', 'mode': 'assisted', 'protocol_version': '2.0.1',
                             'sessions': [dict(r, status='passed') for r in records[31:]]}

    def test_should_combine_31_and_9_without_mutating_interrupted_original(self):
        saved = deepcopy(self.original)
        old, new = audit.calendar_union(self.original, self.continuation, self.expected)
        self.assertEqual((len(old), len(new)), (31, 9))
        self.assertEqual(self.original, saved)
        self.assertEqual([(r['metric'], r['session_id']) for r in old + new], self.expected)

    def test_should_reject_original_forged_as_completed(self):
        self.original['status'] = 'attempts_completed'
        with self.assertRaisesRegex(ValueError, 'original_author_pause_not_preserved'):
            audit.calendar_union(self.original, self.continuation, self.expected)

    def test_should_reject_repetition_of_consumed_or_duplicate_position(self):
        for sid in ('navigation-v2-s03', 'navigation-v2-s05'):
            with self.subTest(sid=sid):
                new = deepcopy(self.continuation)
                new['sessions'][0]['session_id'] = sid
                with self.assertRaisesRegex(ValueError, 'continuation_not_all_and_only_nine_remaining_positions'):
                    audit.calendar_union(self.original, new, self.expected)

    def test_should_reject_missing_or_extra_session_and_failed_session(self):
        for change in ('missing', 'extra', 'failed'):
            with self.subTest(change=change):
                new = deepcopy(self.continuation)
                if change == 'missing':
                    new['sessions'].pop()
                elif change == 'extra':
                    new['sessions'].append(deepcopy(new['sessions'][0]))
                else:
                    new['sessions'][0]['status'] = 'failed'
                with self.assertRaisesRegex(ValueError, 'continuation_not_all_and_only_nine_remaining_positions'):
                    audit.calendar_union(self.original, new, self.expected)

    def test_should_reject_previous_execution_even_without_observation(self):
        for key in ('execution', 'batch', 'idle_finished_at_utc'):
            with self.subTest(key=key):
                old = deepcopy(self.original)
                old['sessions'][31][key] = {}
                with self.assertRaisesRegex(ValueError, 'original_remaining_positions_already_consumed_or_changed'):
                    audit.calendar_union(old, self.continuation, self.expected)

    def test_should_reject_incomplete_continuation_before_reading_data(self):
        self.continuation['status'] = 'interrupted_review_required'
        with self.assertRaisesRegex(ValueError, 'continuation_not_completed'):
            audit.calendar_union(self.original, self.continuation, self.expected)


class ProvenanceTests(unittest.TestCase):
    def test_should_require_freeze_before_continuation_started(self):
        manifest = {'allowed_session_ids': list(audit.REMAINING), 'frozen_at_utc': '2026-09-07T10:00:00+00:00'}
        state = {'started_at_utc': '2026-09-07T10:01:00+00:00',
                 'sessions': [{'idle_started_at_utc': '2026-09-07T10:01:01+00:00'}]}
        audit.frozen_before_observations(manifest, state)
        manifest['frozen_at_utc'] = '2026-09-07T10:02:00+00:00'
        with self.assertRaisesRegex(ValueError, 'continuation_started_before_manifest_freeze'):
            audit.frozen_before_observations(manifest, state)

    def test_should_reject_extra_batch_in_either_origin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wanted = root / 'final' / 'navigation-v2-s04'
            wanted.mkdir(parents=True)
            (wanted / 'batch.json').write_text('{}', encoding='utf-8')
            records = [{'session_id': 'navigation-v2-s04'}]
            audit.actual_batch_inventory(root, records)
            extra = root / 'final' / 'navigation-v2-s03'
            extra.mkdir()
            (extra / 'batch.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'missing_or_extra_batch_files'):
                audit.actual_batch_inventory(root, records)

    def test_should_reject_reference_redirected_to_other_campaign(self):
        checker = audit.ContinuationAudit.__new__(audit.ContinuationAudit)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(checker, 'source', return_value=root / 'other.json'):
                with self.assertRaisesRegex(ValueError, 'reference_path_changed'):
                    checker.reference({'path': 'wrong', 'sha256': 'wrong'}, root / 'expected.json')


class CanonicalAnalysisTests(unittest.TestCase):
    def test_should_use_all_12_sessions_from_two_roots_with_equal_session_weight(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = []
            started = datetime(2026, 9, 6, 22, tzinfo=timezone.utc)
            for index in range(12):
                sid = f'navigation-v2-s{index + 1:02d}'
                folder = root / ('original' if index < 3 else 'continuation') / sid
                folder.mkdir(parents=True)
                rows = []
                for pair in range(6):
                    for variant, value in [('single_package', 10), ('multi_package', 10 + index)]:
                        rows.append({'phase': 'final', 'batch_id': sid, 'pair_id': f'pair-{pair}',
                                     'variant': variant, 'warmup': pair < 2, 'valid': True, 'invalid_reasons': [],
                                     'order_in_pair': 1 if variant == 'single_package' else 2,
                                     'metrics': {'navigation_latency_ms': value}, 'included_in_final': pair >= 2})
                batch = {'phase': 'final', 'metric': 'navigation', 'batch_id': sid,
                         'started_at_utc': (started + timedelta(hours=index)).isoformat(),
                         'code_sha256': {'synthetic': 'hash'}, 'snapshot_sha256': 'snapshot',
                         'configuration_sha256': 'config', 'session_complete': True, 'status': 'passed',
                         'configuration': {'observation_pairs': 4}, 'observations': rows}
                path = folder / 'batch.json'
                path.write_text(json.dumps(batch), encoding='utf-8')
                paths.append(path)
            with patch.object(analysis, 'ROOT', root):
                result = audit.summarize_batches(paths, 'navigation', 'final')
            self.assertEqual(result['primary_difference']['n'], 12)
            self.assertEqual(result['primary_difference']['mean'], 5.5)
            self.assertEqual(len(result['sources_sha256']), 12)
            self.assertEqual(sum(not p['warmup'] for p in result['pairs_including_warmup']), 48)
            self.assertIsNotNone(result['primary_difference']['ci95'])
            self.assertTrue(result['pointwise_not_simultaneous'])
            self.assertIsNone(result['practical_margin'])


if __name__ == '__main__':
    unittest.main()
