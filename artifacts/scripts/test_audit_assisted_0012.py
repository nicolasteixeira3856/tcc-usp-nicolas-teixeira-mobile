"""Offline regression checks; run only after benchmark acquisition has ended."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import audit_assisted_0012 as audit


class BuildAuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.apk = Path(self.temporary.name) / 'synthetic.apk'
        self.abis = ['armeabi-v7a', 'arm64-v8a', 'x86_64']
        self.make_apk(self.abis)
        self.check = audit.OfflineAudit.__new__(audit.OfflineAudit)
        self.check.source = Mock(return_value=self.apk)
        self.config = {'mode': 'release', 'apk_abis': self.abis,
                       'expected_snapshot_sha256': 'a' * 64}
        self.defines = audit.build_defines(self.config['expected_snapshot_sha256'])
        artifact = {'path': 'synthetic.apk', 'sha256': 'synthetic-sha', 'bytes': 123,
                    'artifact_mb': 123 / 1_000_000, 'build_seconds': 1.0,
                    'mode': 'release', 'abis': self.abis, 'defines': self.defines}
        self.row = {'variant': 'single_package', 'apk_sha256': artifact['sha256'],
                    'artifact': artifact,
                    'metrics': {key: artifact[key] for key in ('bytes', 'artifact_mb', 'build_seconds')}}
        cwd = str((audit.ROOT / audit.TARGETS['single_package']['cwd']).resolve())
        raw_commands = [
            ('flutter-clean', ['fvm', 'flutter', 'clean']),
            ('pub-get-offline', ['fvm', 'flutter', 'pub', 'get', '--offline']),
            ('build-apk', ['fvm', 'flutter', 'build', 'apk', '--release', '--no-pub',
                           '--target-platform=android-arm,android-arm64,android-x64',
                           *['--dart-define=' + value for value in self.defines]])]
        self.commands = [{'_index': index, '_label': label, 'command': command,
                          'exit_code': 0, 'timed_out': False, 'elapsed_ns': 1_000_000_000,
                          'cwd': cwd}
                         for index, (label, command) in enumerate(raw_commands, 1)]

    def make_apk(self, abis):
        with zipfile.ZipFile(self.apk, 'w') as archive:
            for abi in abis:
                archive.writestr('lib/' + abi + '/libapp.so', b'synthetic ABI entry')

    def test_should_accept_expected_defines_real_zip_abis_and_matching_variant_cwd(self):
        self.check.build_row(self.row, self.config, self.commands)

    def test_should_reject_empty_or_wrong_snapshot_defines_even_when_command_agrees(self):
        for values in ([], [*self.defines[:-1], 'TCC_SNAPSHOT_SHA256=' + 'b' * 64]):
            with self.subTest(defines=values):
                row, commands = deepcopy(self.row), deepcopy(self.commands)
                row['artifact']['defines'] = values
                commands[-1]['command'] = commands[-1]['command'][:7] + [
                    '--dart-define=' + value for value in values]
                with self.assertRaisesRegex(audit.AuditFailure, 'build_defines_not_frozen_expected_values'):
                    self.check.build_row(row, self.config, commands)

    def test_should_reject_duplicate_or_additional_command_defines(self):
        commands = deepcopy(self.commands)
        commands[-1]['command'].append('--dart-define=TCC_BENCHMARK_DATA=false')
        with self.assertRaisesRegex(audit.AuditFailure, 'build_defines_mismatch'):
            self.check.build_row(self.row, self.config, commands)

    def test_should_reject_missing_zip_abi_despite_complete_metadata(self):
        self.make_apk(['arm64-v8a'])
        with self.assertRaisesRegex(ValueError, 'unexpected_apk_abis'):
            self.check.build_row(self.row, self.config, self.commands)

    def test_should_reject_wrong_variant_cwd_for_each_build_stage(self):
        for index in range(3):
            with self.subTest(label=self.commands[index]['_label']):
                commands = deepcopy(self.commands)
                commands[index]['cwd'] = str((audit.ROOT / audit.TARGETS['multi_package']['cwd']).resolve())
                with self.assertRaisesRegex(audit.AuditFailure, 'build_command_cwd_does_not_match_variant'):
                    self.check.build_row(self.row, self.config, commands)


class ReadinessReceiptTests(unittest.TestCase):
    def setUp(self):
        self.check = audit.OfflineAudit.__new__(audit.OfflineAudit)
        self.ready = {'event': 'catalog_ready', 'synthetic': True}
        self.row = {'run_id': 'synthetic-run', 'pid': 123, 'readiness': self.ready,
                    'stabilization_started_at_utc': '2026-09-06T22:00:10+00:00'}
        self.config = {'expected_snapshot_sha256': 'a' * 64}
        self.commands = [self.command('2026-09-06T22:00:09+00:00', []),
                         self.command('2026-09-06T22:00:11+00:00', [self.ready])]
        self.parser = patch.object(audit, 'parse_events', side_effect=lambda output, *args: json.loads(output))
        self.validator = patch.object(audit, 'validate_ready', side_effect=lambda events, manifest: events[0] if events else None)
        self.parser.start()
        self.validator.start()
        self.addCleanup(self.parser.stop)
        self.addCleanup(self.validator.stop)

    @staticmethod
    def command(finished, events):
        return {'_label': 'instrument-events', 'finished_at_utc': finished,
                'exit_code': 0, 'timed_out': False, '_stdout': json.dumps(events)}

    def test_should_reject_readiness_only_received_after_stabilization_started(self):
        with self.assertRaisesRegex(audit.AuditFailure, 'readiness_not_received_before_stabilization'):
            self.check.readiness_before_wait(self.row, self.config, {}, self.commands)

    def test_should_accept_readiness_received_before_stabilization_started(self):
        self.commands[0]['_stdout'] = json.dumps([self.ready])
        self.check.readiness_before_wait(self.row, self.config, {}, self.commands)

    def test_should_reject_missing_receipt_before_stabilization_started(self):
        with self.assertRaisesRegex(audit.AuditFailure, 'no_event_receipt_before_stabilization'):
            self.check.readiness_before_wait(self.row, self.config, {}, self.commands[1:])


class ObservationInventoryTests(unittest.TestCase):
    def test_should_require_all_and_only_observation_files_declared_in_batch(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            rows = [{'run_id': 'synthetic-one'}, {'run_id': 'synthetic-two'}]
            for row in rows:
                (folder / ('observation-' + row['run_id'] + '.json')).write_text('{}', encoding='utf-8')
            audit.OfflineAudit.observation_files(folder, rows)
            orphan = folder / 'observation-synthetic-orphan.json'
            orphan.write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(audit.AuditFailure, 'missing_or_extra_observation_files'):
                audit.OfflineAudit.observation_files(folder, rows)
            orphan.unlink()
            (folder / 'observation-synthetic-two.json').unlink()
            with self.assertRaisesRegex(audit.AuditFailure, 'missing_or_extra_observation_files'):
                audit.OfflineAudit.observation_files(folder, rows)


if __name__ == '__main__':
    unittest.main()
