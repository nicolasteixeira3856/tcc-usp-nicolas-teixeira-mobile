"""Contratos que impedem promover configuração/observações inadequadas a final."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from benchmark_runtime import InvalidObservation, sha_file, write_json
from benchmark_protocol import (finalize_eligibility, parse_device_conditions, require_layout,
    require_scheduled_session, verify_apk_abis, verify_final_receipt, host_condition)
from unittest.mock import Mock


class ProtocolTest(unittest.TestCase):
    def test_should_wait_out_transient_host_load_before_measurement(self):
        with tempfile.TemporaryDirectory() as temp:
            runner = Mock(); runner.folder = Path(temp); runner.run.return_value = ({}, 'plan-guid', '')
            policy = {'host_cpu_window_seconds': 3, 'host_cpu_wait_max_seconds': 30,
                      'host_cpu_max_percent': 20, 'host_power_plan_guid': 'plan-guid'}
            with patch('benchmark_protocol.cpu_times', side_effect=[(0, 1000), (10, 1100), (10, 1100), (100, 1200)]), patch('benchmark_protocol.time.sleep'):
                result = host_condition({'environment_limits': policy}, runner, 'sample')
            self.assertEqual(len(result['samples']), 2)
            self.assertAlmostEqual(result['cpu_percent'], 10)

    def test_should_exclude_entire_session_when_counterpart_or_warmup_fails(self):
        batch = {'phase': 'final', 'status': 'passed', 'configuration': {'warmup_pairs': 1, 'observation_pairs': 1},
                 'observations': [{'valid': True, 'warmup': i < 2} for i in range(4)]}
        finalize_eligibility(batch)
        self.assertEqual([r['included_in_final'] for r in batch['observations']], [False, False, True, True])
        for index in [0, 3]:
            bad = copy.deepcopy(batch); bad['observations'][index]['valid'] = False
            finalize_eligibility(bad)
            self.assertFalse(any(r['included_in_final'] for r in bad['observations']))
        batch['phase'] = 'pilot'; finalize_eligibility(batch)
        self.assertFalse(any(r['included_in_final'] for r in batch['observations']))
        batch['observations'].pop(); finalize_eligibility(batch)
        self.assertFalse(batch['session_complete'])

    def test_should_refuse_unscheduled_metric_session_and_final_diagnostic(self):
        config = {'metric': 'memory', 'session_ids': ['memory-s01']}
        require_scheduled_session(config, 'memory', 'memory-s01', 'final')
        for metric, session in [('build', 'memory-s01'), ('memory', 'memory-retry')]:
            with self.assertRaises(InvalidObservation):
                require_scheduled_session(config, metric, session, 'final')
        with self.assertRaises(InvalidObservation):
            require_scheduled_session(dict(config, memory_diagnostic_later_seconds=5), 'memory', 'memory-s01', 'final')

    def test_should_require_known_thermal_battery_and_usb_conditions(self):
        policy = {'battery_min_percent': 20, 'battery_temp_min_c': 20, 'battery_temp_max_c': 35, 'thermal_status': 0}
        raw = 'USB powered: true\nlevel: 84\ntemperature: 252\n'
        actual = parse_device_conditions(raw, 'Thermal Status: 0', policy)
        self.assertEqual(actual['battery_temperature_c'], 25.2)
        for battery, thermal in [(raw.replace('84', '19'), 'Thermal Status: 0'),
                                 (raw.replace('252', '351'), 'Thermal Status: 0'),
                                 (raw.replace('true', 'false'), 'Thermal Status: 0'),
                                 (raw, 'Thermal Status: 1'), (raw, '')]:
            with self.assertRaises(InvalidObservation):
                parse_device_conditions(battery, thermal, policy)

    def test_should_bind_final_config_and_analysis_files_to_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); config_path = root / 'config.json'; analysis = root / 'analysis.md'
            config = {'protocol_version': '2.0.0', 'freeze_manifest': 'receipt.json'}
            write_json(config_path, config); analysis.write_text('predefined analysis', encoding='utf-8')
            receipt = {'status': 'frozen', 'protocol_version': '2.0.0', 'code_sha256': {'source': 'hash'},
                       'files_sha256': {'config.json': sha_file(config_path), 'analysis.md': sha_file(analysis)}}
            write_json(root / 'receipt.json', receipt)
            with patch('benchmark_protocol.ROOT', root), patch('benchmark_protocol.experiment_hashes', return_value={'source': 'hash'}):
                self.assertEqual(verify_final_receipt(config_path, config), sha_file(root / 'receipt.json'))
                analysis.write_text('changed after result', encoding='utf-8')
                with self.assertRaisesRegex(InvalidObservation, 'frozen_file_changed'):
                    verify_final_receipt(config_path, config)
                write_json(config_path, dict(config, observation_pairs=999))
                with self.assertRaisesRegex(InvalidObservation, 'configuration_not_frozen'):
                    verify_final_receipt(config_path, config)

    def test_should_reject_changed_viewport_and_missing_apk_abi(self):
        require_layout({'visible_ids': [1, 2]}, {'expected_layout': {'visible_ids': [1, 2]}})
        with self.assertRaises(InvalidObservation):
            require_layout({'visible_ids': [1]}, {'expected_layout': {'visible_ids': [1, 2]}})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'artifact.apk'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('lib/arm64-v8a/libapp.so', 'test')
            self.assertEqual(verify_apk_abis(path, ['arm64-v8a']), ['arm64-v8a'])
            with self.assertRaises(InvalidObservation):
                verify_apk_abis(path, ['arm64-v8a', 'x86_64'])


if __name__ == '__main__':
    unittest.main()
