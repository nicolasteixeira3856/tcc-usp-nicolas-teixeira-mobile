"""Synthetic tests of the explicit thermal-period reader and unchanged estimator."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import analyze_protocol_v2 as canonical
import audit_conditions_0023 as audit
import test_audit_continuation_0023 as prior_tests


class AmendedCalendarTests(unittest.TestCase):
    def setUp(self):
        fixture = prior_tests.CalendarTests()
        fixture.setUp()
        self.original, self.continuation, self.expected = fixture.original, fixture.continuation, fixture.expected
        self.continuation['protocol_version'] = '2.0.2'

    def test_should_accept_explicit_31_old_and_9_amended_versions(self):
        saved = deepcopy(self.original)
        old, new = audit.calendar_union(self.original, self.continuation, self.expected)
        self.assertEqual((len(old), len(new)), (31, 9))
        self.assertEqual(saved, self.original)

    def test_should_reject_unannounced_version_or_repeated_consumed_position(self):
        for change in ('version', 'session'):
            with self.subTest(change=change):
                state = deepcopy(self.continuation)
                if change == 'version':
                    state['protocol_version'] = '2.0.3'
                else:
                    state['sessions'][0]['session_id'] = 'navigation-v2-s03'
                with self.assertRaises(ValueError):
                    audit.calendar_union(self.original, state, self.expected)


class ConfigChangeTests(unittest.TestCase):
    def setUp(self):
        self.original = {
            'protocol_version': '2.0.1', 'status': 'frozen', 'purpose': 'original',
            'freeze_manifest': 'artifacts/data/refactor/0012/assisted-preparation/frozen_manifest.json',
            'session_ids': [f'navigation-v2-s{i:02d}' for i in range(1, 13)],
            'runtime_apk_sha256': {'single_package': 'same', 'multi_package': 'same'},
            'observation_pairs': 4,
            'environment_limits': {'battery_temp_min_c': 20, 'battery_temp_max_c': 35,
                                   'thermal_status': 0, 'battery_min_percent': 20, 'host_cpu_max_percent': 30},
        }
        self.changed = deepcopy(self.original)
        self.changed.update(protocol_version='2.0.2', purpose='approved removal of lower floor',
                            freeze_manifest=audit.CONDITIONS_FREEZE.relative_to(audit.ROOT).as_posix())
        self.changed['environment_limits']['battery_temp_min_c'] = None

    def test_should_accept_only_nullable_floor_and_identified_metadata(self):
        audit.allowed_configuration_change(self.original, self.changed)

    def test_should_reject_any_other_environmental_relaxation(self):
        for key, value in [('battery_temp_max_c', 36), ('thermal_status', 1),
                           ('battery_min_percent', 0), ('host_cpu_max_percent', 99)]:
            with self.subTest(key=key):
                changed = deepcopy(self.changed)
                changed['environment_limits'][key] = value
                with self.assertRaisesRegex(ValueError, 'unapproved_environment_change'):
                    audit.allowed_configuration_change(self.original, changed)

    def test_should_reject_new_binary_sample_size_or_missing_calendar(self):
        for key, value in [('runtime_apk_sha256', {}), ('observation_pairs', 5), ('session_ids', [])]:
            with self.subTest(key=key):
                changed = deepcopy(self.changed)
                changed[key] = value
                with self.assertRaisesRegex(ValueError, 'unapproved_configuration_change'):
                    audit.allowed_configuration_change(self.original, changed)

    def test_should_reject_unfrozen_config_and_additional_unknown_key(self):
        for change in ('unfrozen', 'additional'):
            changed = deepcopy(self.changed)
            if change == 'unfrozen':
                changed['status'] = 'prepared'
            else:
                changed['silent_adjustment'] = True
            with self.assertRaises(ValueError):
                    audit.allowed_configuration_change(self.original, changed)


class FailedPreparationInventoryTests(unittest.TestCase):
    def test_should_include_all_hidden_git_metadata_and_nested_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / 'failed-preparation'
            (folder / 'final/navigation-v2-s04').mkdir(parents=True)
            names = ['.gitignore', '.gitattributes', 'campaign.json',
                     'final/navigation-v2-s04/.gitattributes', 'final/navigation-v2-s04/batch.json']
            for name in names:
                (folder / name).write_text('synthetic', encoding='utf-8')
            with patch.object(audit, 'ROOT', root):
                actual = audit.failed_preparation_file_inventory(folder)
            self.assertEqual(actual, {'failed-preparation/' + name for name in names})


class EstimatorRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.paths, self.identities = [], {}
        first = datetime(2026, 9, 6, 22, tzinfo=timezone.utc)
        for index in range(12):
            sid = f'navigation-v2-s{index + 1:02d}'
            folder = self.root / ('original' if index < 3 else 'resumed') / sid
            folder.mkdir(parents=True)
            rows = []
            for pair in range(6):
                for variant in ('single_package', 'multi_package'):
                    value = 50 + pair + (index * index / 3 if variant == 'multi_package' else 0)
                    rows.append({'phase': 'final', 'batch_id': sid, 'pair_id': f'pair-{pair}',
                                 'variant': variant, 'warmup': pair < 2, 'valid': True, 'invalid_reasons': [],
                                 'order_in_pair': 1 if variant == 'single_package' else 2,
                                 'metrics': {'navigation_latency_ms': value}, 'included_in_final': pair >= 2})
            identity = {'code_sha256': {'same_experiment': 'hash'}, 'snapshot_sha256': 'same_snapshot',
                        'configuration_sha256': 'original_config', 'protocol_version': '2.0.1'}
            batch = {'phase': 'final', 'metric': 'navigation', 'batch_id': sid,
                     'started_at_utc': (first + timedelta(hours=index)).isoformat(),
                     **identity, 'session_complete': True, 'status': 'passed',
                     'configuration': {'observation_pairs': 4}, 'observations': rows}
            path = folder / 'batch.json'
            path.write_text(json.dumps(batch), encoding='utf-8')
            self.paths.append(path)
            self.identities[sid] = identity

    def compare(self):
        with patch.object(canonical, 'ROOT', self.root), patch.object(audit, 'ROOT', self.root):
            old = canonical.summarize_batches(self.paths, 'navigation', 'final')
            new = audit.analyze_allowed_conditions(self.paths, self.identities)
        for key, value in old.items():
            self.assertEqual(new[key], value, key)
        self.assertEqual(new['primary_difference']['n'], 12)
        self.assertEqual(len(new['sources_sha256']), 12)
        return old

    def test_should_match_every_canonical_output_when_config_is_uniform(self):
        self.compare()

    def test_should_preserve_all_numerical_outputs_across_explicit_3_plus_9_configs(self):
        expected = self.compare()
        saved_hashes = {}
        for path in self.paths[3:]:
            batch = json.loads(path.read_text())
            batch.update(configuration_sha256='amended_config', protocol_version='2.0.2')
            path.write_text(json.dumps(batch), encoding='utf-8')
            self.identities[batch['batch_id']] = {key: batch[key] for key in self.identities[batch['batch_id']]}
        for path in self.paths:
            saved_hashes[path] = audit.sha_file(path)
        with patch.object(audit, 'ROOT', self.root):
            result = audit.analyze_allowed_conditions(self.paths, self.identities)
        for key in ('sessions', 'primary_difference', 'pairs_including_warmup', 'leave_one_session_out_mean_range',
                    'adjacent_session_blocks_sensitivity', 'descriptive_ratio_of_session_means'):
            self.assertEqual(expected[key], result[key], key)
        self.assertEqual(saved_hashes, {path: audit.sha_file(path) for path in self.paths})
        self.assertEqual(sum(v['protocol_version'] == '2.0.2' for v in result['configuration_by_session'].values()), 9)

    def test_should_reject_changed_snapshot_or_unregistered_configuration(self):
        for key, value in [('snapshot_sha256', 'wrong'), ('configuration_sha256', 'unregistered'),
                           ('protocol_version', '2.0.3'), ('code_sha256', {'changed': 'hash'})]:
            with self.subTest(key=key):
                identities = deepcopy(self.identities)
                identities['navigation-v2-s04'][key] = value
                with patch.object(audit, 'ROOT', self.root), self.assertRaisesRegex(ValueError, 'analysis_identity_does_not_match_allowed_period'):
                    audit.analyze_allowed_conditions(self.paths, identities)

    def test_should_reject_duplicate_or_missing_session(self):
        for paths in (self.paths + [self.paths[0]], self.paths[:-1]):
            with patch.object(audit, 'ROOT', self.root), self.assertRaises(ValueError):
                audit.analyze_allowed_conditions(paths, self.identities)


if __name__ == '__main__':
    unittest.main()
