"""Testes sintéticos do sucessor 0012; não iniciam Flutter, ADB ou medições."""
from argparse import Namespace
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import session_0012 as session


class SessionControlTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.control = session.CampaignControl(self.folder, 'synthetic-session')

    def test_should_stop_when_cancellation_is_requested(self):
        (self.folder / 'cancel.request').touch()
        with self.assertRaisesRegex(session.CampaignInterrupted, 'cancel_requested'):
            self.control.check()

    def campaign_state(self, **overrides):
        value = {'schema_version': 1, 'mode': 'assisted', 'campaign_id': 'synthetic-campaign',
                 'owner_pid': os.getpid(), 'status': 'running'}
        value.update(overrides)
        session.atomic_json(self.folder / 'campaign.json', value)

    def test_should_reject_missing_or_dead_campaign_owner(self):
        with self.assertRaisesRegex(session.CampaignInterrupted, 'campaign_state_missing'):
            self.control.check()
        self.campaign_state(owner_pid=123)
        with patch.object(session, 'process_alive', return_value=False):
            with self.assertRaisesRegex(session.CampaignInterrupted, 'owner_not_alive'):
                self.control.check()

    def test_should_accept_real_owner_without_awake_or_gate_files(self):
        self.campaign_state()
        self.control.check()
        self.assertEqual(set(p.name for p in self.folder.iterdir()), {'campaign.json'})

    def test_should_reject_inactive_or_non_assisted_campaign(self):
        for changed in ({'status': 'stopped'}, {'mode': 'automated'}, {'campaign_id': ''}, {'schema_version': 2}):
            with self.subTest(changed=changed):
                self.campaign_state(**changed)
                with self.assertRaisesRegex(session.CampaignInterrupted, 'not_active_assisted'):
                    self.control.check()

    def test_should_reject_changed_owner_identity_after_first_check(self):
        self.campaign_state()
        self.control.check()
        self.campaign_state(campaign_id='replacement-campaign')
        with self.assertRaisesRegex(session.CampaignInterrupted, 'owner_or_identity_changed'):
            self.control.check()

    def test_should_publish_events_without_creating_acknowledgement_gates(self):
        self.control.publish('install_started', variant='single_package')
        event = self.control.publish('install_verified', variant='single_package')
        self.assertEqual(json.loads((self.folder / 'session-event.json').read_text(encoding='utf-8')), event)
        events = [json.loads(line) for line in (self.folder / 'events.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([event['state'] for event in events], ['install_started', 'install_verified'])
        self.assertFalse(any(self.folder.glob('gate*')))

    def test_should_stop_wait_when_owner_dies(self):
        with patch.object(self.control, 'check', side_effect=session.CampaignInterrupted('owner_died')):
            with self.assertRaisesRegex(session.CampaignInterrupted, 'owner_died'):
                self.control.sleep(60)

    def test_should_verify_process_arguments_instead_of_process_name(self):
        record = {'exit_code': 0, 'timed_out': False, 'stdout': 'synthetic.stdout.log'}
        android = Mock()
        android.call.return_value = (record,
            '  PID NAME ARGS\n17635 app_process app_process /data/local/tmp/.studio com.android.tools.screensharing.Main --socket=synthetic\n', '')
        with self.assertRaisesRegex(session.CampaignInterrupted, 'mirroring_active'):
            session.require_no_mirroring(android, 'test')
        android.call.return_value = (record, '  PID NAME ARGS\n', '')
        self.assertFalse(session.require_no_mirroring(android, 'test')['present'])
        android.call.return_value = (record, '', '')
        with self.assertRaisesRegex(session.CampaignInterrupted, 'check_unavailable'):
            session.require_no_mirroring(android, 'test')

    def test_should_allow_cleanup_even_when_campaign_is_cancelled(self):
        runner = session.CampaignCommandRunner(self.folder / 'commands', self.control)
        (self.folder / 'cancel.request').touch()
        with session.cleanup_commands(runner):
            runner.check_campaign()
        with self.assertRaisesRegex(session.CampaignInterrupted, 'cancel_requested'):
            runner.check_campaign()

    def test_should_preserve_command_record_and_terminate_only_owned_process_on_cancel(self):
        control = Mock()
        control.check.side_effect = [None, session.CampaignInterrupted('cancel_during_command')]
        runner = session.CampaignCommandRunner(self.folder / 'commands', control)
        process = Mock(pid=76543)
        process.wait.return_value = 1
        with patch.object(session.subprocess, 'Popen', return_value=process), patch.object(
                session.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as terminate:
            with self.assertRaisesRegex(session.CampaignInterrupted, 'cancel_during_command'):
                runner.run(['synthetic-executable'], label='synthetic')
        self.assertEqual(len(runner.records), 1)
        self.assertEqual(runner.records[0]['host_pid'], 76543)
        self.assertEqual(runner.records[0]['interruption_reason'], 'cancel_during_command')
        self.assertTrue((self.folder / 'commands/00001-synthetic.json').exists())
        if session.os.name == 'nt':
            self.assertEqual(terminate.call_args.args[0], ['taskkill', '/PID', '76543', '/T', '/F'])

    def test_should_record_command_timeout(self):
        control = Mock()
        runner = session.CampaignCommandRunner(self.folder / 'commands', control)
        process = Mock(pid=76543)
        process.wait.return_value = 1
        with patch.object(session.subprocess, 'Popen', return_value=process), patch.object(
                session.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            with self.assertRaisesRegex(session.InvalidObservation, 'timeout=True'):
                runner.run(['synthetic-install'], timeout=0, label='synthetic-install')
        self.assertTrue(runner.records[0]['timed_out'])

    def test_should_terminate_owned_command_and_persist_logs_before_reraising_keyboard_interrupt(self):
        cleanup_outcomes = [None]
        if session.os.name == 'nt':
            cleanup_outcomes.append(subprocess.TimeoutExpired(['taskkill'], 15))
        for index, cleanup_error in enumerate(cleanup_outcomes):
            with self.subTest(cleanup_error=cleanup_error):
                folder = self.folder / ('keyboard-' + str(index))
                runner = session.CampaignCommandRunner(folder, Mock())
                process = Mock(pid=76543)
                original_interrupt = KeyboardInterrupt('synthetic_interrupt')
                process.wait.side_effect = [original_interrupt, 1]
                with patch.object(session.subprocess, 'Popen', return_value=process), patch.object(
                        session.subprocess, 'run', return_value=SimpleNamespace(returncode=0),
                        side_effect=cleanup_error) as terminate:
                    with self.assertRaises(KeyboardInterrupt) as caught:
                        runner.run(['synthetic-executable'], label='synthetic-keyboard')
                self.assertIs(caught.exception, original_interrupt)
                self.assertEqual(process.wait.call_count, 2)
                self.assertEqual(process.wait.call_args.kwargs['timeout'], 10)
                self.assertEqual(len(runner.records), 1)
                record = json.loads((folder / '00001-synthetic-keyboard.json').read_text(encoding='utf-8'))
                self.assertEqual(record['interruption_reason'], 'keyboard_interrupt')
                self.assertEqual(record['host_pid'], 76543)
                self.assertEqual(record['exit_code'], 1)
                self.assertIn('stdout_sha256', record)
                self.assertIn('stderr_sha256', record)
                if session.os.name == 'nt':
                    self.assertEqual(terminate.call_args.args[0], ['taskkill', '/PID', '76543', '/T', '/F'])
                    self.assertEqual(terminate.call_args.kwargs['timeout'], 15)
                    if cleanup_error:
                        self.assertTrue(record['owned_tree_cleanup_unverified'])
                        process.kill.assert_called_once()
                else:
                    process.kill.assert_called_once()

    def test_should_preserve_record_when_owned_tree_cleanup_times_out(self):
        if session.os.name != 'nt':
            self.skipTest('Windows owned-tree cleanup contract')
        runner = session.CampaignCommandRunner(self.folder / 'commands', Mock())
        process = Mock(pid=76543)
        process.wait.return_value = 1
        with patch.object(session.subprocess, 'Popen', return_value=process), patch.object(
                session.subprocess, 'run', side_effect=subprocess.TimeoutExpired(['taskkill'], 15)):
            with self.assertRaises(session.InvalidObservation):
                runner.run(['synthetic-install'], timeout=0, label='synthetic-install')
        self.assertTrue(runner.records[0]['owned_tree_cleanup_unverified'])
        self.assertIn('owned_tree_termination_error', runner.records[0])
        process.kill.assert_called_once()

    def test_should_publish_install_identity_before_installation_can_wait_or_fail(self):
        android = Mock()
        events = []
        android.runner.control.publish.side_effect = lambda state, **fields: events.append((state, fields))

        def fail_install(*args, **kwargs):
            self.assertEqual(events[0][0], 'install_started')
            self.assertEqual(events[0][1]['variant'], 'single_package')
            self.assertEqual(events[0][1]['package'], 'br.usp.tcc.singlepackage')
            self.assertEqual(events[0][1]['timeout_seconds'], 120)
            raise session.InvalidObservation('synthetic_install_timeout')

        android.call.side_effect = fail_install
        prepared = {'apps': {'single_package': {'path': 'synthetic.apk', 'sha256': 'a' * 64}}}
        with self.assertRaisesRegex(session.InvalidObservation, 'synthetic_install_timeout'):
            session.install_and_verify(android, prepared)
        android.call.assert_called_once()

    def test_should_refuse_final_use_with_old_frozen_protocol(self):
        path = session.ROOT / 'docs/benchmarks/protocol_v2/build.json'
        with self.assertRaisesRegex(session.InvalidObservation, 'successor_requires_protocol_2_0_1'):
            session.checked_config(path, 'final')

    def test_should_only_read_display_policy_without_energy_or_input_commands(self):
        record = {'exit_code': 0, 'timed_out': False}
        for value in ['15', '7', 'null']:
            with self.subTest(value=value):
                android = Mock()
                android.runner.cleanup_mode = False
                android.call.return_value = (record, value + '\n', '')
                batch = {}
                with patch.object(session, 'require_usable_display') as usable:
                    with session.display_guard(android, batch):
                        pass
                usable.assert_called_once_with(android)
                android.call.assert_called_once_with('shell', 'settings', 'get', 'global',
                    'stay_on_while_plugged_in', label='display-setting-before')
                self.assertFalse(batch['display_policy']['changed_by_session'])
                self.assertFalse(batch['display_policy']['restoration_required'])
                self.assertEqual(batch['display_policy']['original_stay_on_while_plugged_in'], value)

    def test_should_require_explicit_assisted_mode_before_creating_batch_files(self):
        with self.assertRaisesRegex(session.CampaignInterrupted, 'explicit_assisted_mode_required'):
            session.run_batch(Namespace())

    def test_should_parse_assisted_cli_without_awake_or_acknowledgement_arguments(self):
        argv = ['session_0012.py', '--assisted', '--campaign-dir', str(self.folder),
                '--metric', 'build', '--config', str(self.folder / 'config.json'),
                '--batch-id', 'synthetic-cli', '--phase', 'validation', '--preflight-only']
        with patch.object(sys, 'argv', argv), patch.object(session, 'exclusive_collection',
                return_value=nullcontext()), patch.object(session, 'run_batch',
                return_value=(self.folder, {'status': 'preflight_passed'})) as run:
            session.main()
        self.assertTrue(run.call_args.args[0].assisted)
        self.assertEqual(run.call_args.args[0].campaign_dir, self.folder)


class StopObservationTests(unittest.TestCase):
    def test_should_persist_first_invalid_observation_and_never_start_next_attempt(self):
        with tempfile.TemporaryDirectory(dir=session.ROOT / 'artifacts/data') as temporary:
            root = Path(temporary)
            args = Namespace(batch_id='synthetic-stop', config=root / 'config.json', phase='validation',
                             metric='build', output_root=root, campaign_dir=root, preflight_only=False,
                             assisted=True)
            config = {'snapshot': 'artifacts/data/benchmark_inputs/dummyjson-v1',
                      'protocol_version': '2.0.1', 'expected_snapshot_sha256': 'snapshot',
                      'warmup_pairs': 1, 'observation_pairs': 2, 'mode': 'release'}
            session.atomic_json(args.config, config)

            class FakeRunner:
                def __init__(self, folder, control):
                    self.folder, self.control = folder, control
                    self.environment_policy, self.records, self.cleanup_mode = {}, [], False

                def run(self, command, **kwargs):
                    if command[:2] == ['fvm', 'flutter']:
                        return {}, json.dumps({'frameworkVersion': '3.44.1', 'dartSdkVersion': '3.12.1'}), ''
                    return {}, '{}', ''

                def check_campaign(self):
                    pass

            with patch.object(session, 'checked_config', return_value=config), patch.object(
                    session, 'experiment_hashes', return_value={}), patch.object(session, 'load_snapshot',
                    return_value=({}, 'snapshot', {})), patch.object(session, 'CampaignCommandRunner', FakeRunner), patch.object(
                    session, 'host_condition', return_value=None), patch.object(session, 'build_one',
                    side_effect=session.InvalidObservation('synthetic_build_failure')) as build:
                with self.assertRaisesRegex(session.ObservationInterrupted, 'synthetic_build_failure'):
                    session.run_batch(args)
            self.assertEqual(build.call_count, 1)
            batch = json.loads((root / 'validation/synthetic-stop/batch.json').read_text(encoding='utf-8'))
            self.assertEqual(batch['status'], 'interrupted_invalid_observation')
            self.assertEqual(len(batch['observations']), 1)
            self.assertFalse(batch['session_complete'])
            self.assertFalse(batch['observations'][0]['included_in_final'])
            self.assertTrue((root / 'validation/synthetic-stop' /
                            ('observation-' + batch['failed_run_id'] + '.json')).exists())


if __name__ == '__main__':
    unittest.main()
