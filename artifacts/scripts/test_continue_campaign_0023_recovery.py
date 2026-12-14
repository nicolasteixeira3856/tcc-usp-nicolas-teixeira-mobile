"""Synthetic tests for the one pinned, observation-free preparation exception."""
from argparse import Namespace
from pathlib import Path
import unittest
from unittest.mock import patch

import continue_campaign_0023_recovery as recovery
import test_continue_campaign_0023 as fixtures

base = recovery.base


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ContinuationTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        binding = patch.object(recovery, 'ROOT', f.root)
        binding.start()
        self.addCleanup(binding.stop)
        self.failed_dir = f.data / 'continuation-20260907'
        self.batch_dir = self.failed_dir / 'final' / recovery.EXCEPTION_ID
        commands = self.batch_dir / 'commands'
        commands.mkdir(parents=True)
        (self.batch_dir / '.gitignore').write_text('*.apk\n', encoding='utf-8')
        (self.batch_dir / '.gitattributes').write_text('* -text\n', encoding='utf-8')
        logs = self.failed_dir / 'session-logs'
        logs.mkdir()
        self.stdout = logs / (recovery.EXCEPTION_ID + '.stdout.log')
        self.stderr = logs / (recovery.EXCEPTION_ID + '.stderr.log')
        self.stdout.write_bytes(b'')
        self.stderr.write_text('Synthetic traceback\n' + recovery.EXPECTED_FAILURE + '\n', encoding='utf-8')
        for index, label in enumerate(recovery.PREFLIGHT_LABELS, 1):
            stem = f'{index:05}-{label}'
            f.write(commands / (stem + '.json'), {'command': ['synthetic-read-only', label],
                'exit_code': 0, 'stdout': stem + '.stdout.log', 'stderr': stem + '.stderr.log'})
            (commands / (stem + '.stdout.log')).write_bytes(b'')
            (commands / (stem + '.stderr.log')).write_bytes(b'')
        f.write(commands / 'preflight-host-condition.json', {'cpu_percent': 0})
        self.batch = f.write(self.batch_dir / 'batch.json', {
            'batch_id': recovery.EXCEPTION_ID, 'metric': 'navigation', 'phase': 'final',
            'protocol_version': '2.0.1', 'status': 'failed_preflight_or_setup', 'observations': [],
            'session_complete': False, 'physical_android_validated': False,
            'failure': recovery.EXPECTED_FAILURE, 'command_count': 26,
            'configuration_sha256': base.sha(f.configs / 'navigation.json')})
        records = [{'session_id': sid, 'status': 'not_started'} for sid in recovery.ALLOWED]
        records[0].update(status='interrupted_review_required', execution={
            'exit_code': 1, 'stdout': str(self.stdout), 'stderr': str(self.stderr),
            'stdout_sha256': base.sha(self.stdout), 'stderr_sha256': base.sha(self.stderr), 'session_pid': 12345})
        self.failed_campaign = f.write(self.failed_dir / 'campaign.json', {
            'campaign_id': 'continuation-20260907', 'status': 'interrupted_review_required',
            'error': 'CampaignError:session_process_failed:' + recovery.EXCEPTION_ID, 'sessions': records})
        self.failed_cancel = f.write(self.failed_dir / 'cancel.request', {'reason': 'failed preflight'})
        for name, value in [('FAILED_CAMPAIGN_SHA', base.sha(self.failed_campaign)), ('FAILED_BATCH_SHA', base.sha(self.batch))]:
            binding = patch.object(recovery, name, value)
            binding.start()
            self.addCleanup(binding.stop)
        self.manifest = f.root / 'recovery_manifest.json'
        parent = base.read_json(f.manifest)
        f.write(self.manifest, {**{k: parent[k] for k in ('original_campaign', 'cancellation', 'checkpoint',
            'configuration', 'session_script', 'base_freeze', 'prepared_from')},
            'status': 'frozen', 'kind': 'single_preflight_recovery_0023',
            'allowed_session_ids': list(recovery.ALLOWED), 'exception_session_id': recovery.EXCEPTION_ID,
            'prior_continuation_manifest': f.ref(f.manifest), 'files_sha256': {},
            'failed_preparation': self.exception()})
        self.args = Namespace(**vars(f.args))
        self.args.manifest = self.manifest
        self.args.campaign_id = 'recovery-synthetic'
        self.failed_bytes = {p: p.read_bytes() for p in self.failed_dir.rglob('*') if p.is_file()}

    def exception(self):
        f = self.fixture
        return {'campaign': f.ref(self.failed_campaign), 'cancellation': f.ref(self.failed_cancel),
            'batch': f.ref(self.batch), 'stdout': f.ref(self.stdout), 'stderr': f.ref(self.stderr),
            'files_sha256': {f.relative(p): base.sha(p) for p in self.failed_dir.rglob('*') if p.is_file()}}

    def refresh_synthetic_identity(self):
        # Negative semantic tests deliberately re-pin only their synthetic fixtures;
        # the production constants are immutable identities of the observed failure.
        recovery.FAILED_CAMPAIGN_SHA = base.sha(self.failed_campaign)
        recovery.FAILED_BATCH_SHA = base.sha(self.batch)
        m = base.read_json(self.manifest)
        m['failed_preparation'] = self.exception()
        self.fixture.write(self.manifest, m)

    def validate(self):
        return recovery.validate_recovery_manifest(self.manifest)

    def assert_sources_preserved(self):
        self.fixture.assert_original_preserved()
        self.assertTrue(all(p.read_bytes() == data for p, data in self.failed_bytes.items()))

    def test_should_allow_only_reviewed_empty_preflight_and_run_all_nine_serially(self):
        self.validate()
        f = self.fixture
        copied = f.data / 'interruption-copy'
        copied.mkdir()
        (copied / 'campaign.json').write_bytes(self.failed_campaign.read_bytes())
        with patch.object(base, 'idle', side_effect=f.idle), patch.object(base, 'run_session', side_effect=f.fake_session) as run:
            folder, state = recovery.run_continuation(self.args)
        self.assertEqual(run.call_count, 9)
        self.assertEqual(f.transitions, [(kind, sid) for sid in recovery.ALLOWED for kind in ('idle', 'run')])
        self.assertEqual(state['status'], 'attempts_completed')
        self.assertIn('recovery_manifest', state)
        self.assertFalse((folder / 'cancel.request').exists())
        self.assert_sources_preserved()

    def test_should_keep_frozen_v1_guard_refusing_this_execution(self):
        with self.assertRaisesRegex(base.CampaignError, 'already has evidence'):
            recovery.prior.run_continuation(self.fixture.args)
        self.assert_sources_preserved()

    def test_should_refuse_unfrozen_manifest_or_expanded_exception_scope(self):
        original = self.manifest.read_bytes()
        for key, value in [('status', 'draft'), ('exception_session_id', 'navigation-v2-s05'),
                           ('allowed_session_ids', recovery.ALLOWED + ['navigation-v2-s13'])]:
            with self.subTest(key=key):
                self.manifest.write_bytes(original)
                m = base.read_json(self.manifest)
                m[key] = value
                self.fixture.write(self.manifest, m)
                with self.assertRaisesRegex(base.CampaignError, 'status_or_scope_changed'):
                    self.validate()

    def test_should_reject_changed_failed_log_without_rewriting_history(self):
        self.stderr.write_text('tampered', encoding='utf-8')
        with self.assertRaisesRegex(base.CampaignError, 'source_changed'):
            self.validate()

    def test_should_reject_another_failed_campaign_even_with_manifest_hash_updated(self):
        campaign = base.read_json(self.failed_campaign)
        campaign['campaign_id'] = 'another-failure'
        self.fixture.write(self.failed_campaign, campaign)
        m = base.read_json(self.manifest)
        m['failed_preparation'] = self.exception()
        self.fixture.write(self.manifest, m)
        with self.assertRaisesRegex(base.CampaignError, 'wrong_failed_campaign_identity'):
            self.validate()

    def test_should_reject_any_observation_even_if_marked_invalid(self):
        batch = base.read_json(self.batch)
        batch['observations'] = [{'valid': False}]
        self.fixture.write(self.batch, batch)
        self.refresh_synthetic_identity()
        with self.assertRaisesRegex(base.CampaignError, 'not_zero_observation_preflight'):
            self.validate()

    def test_should_reject_install_command_even_without_observations(self):
        command = self.batch_dir / 'commands/00004-adb-version.json'
        value = base.read_json(command)
        value['command'] = ['adb', 'install', 'synthetic.apk']
        self.fixture.write(command, value)
        self.refresh_synthetic_identity()
        with self.assertRaisesRegex(base.CampaignError, 'install_or_attempt_command'):
            self.validate()

    def test_should_reject_session_events_even_if_empty_batch_remains(self):
        self.stdout.write_text('{"event":"install_started"}\n', encoding='utf-8')
        campaign = base.read_json(self.failed_campaign)
        campaign['sessions'][0]['execution']['stdout_sha256'] = base.sha(self.stdout)
        self.fixture.write(self.failed_campaign, campaign)
        self.refresh_synthetic_identity()
        with self.assertRaisesRegex(base.CampaignError, 'contains_session_events'):
            self.validate()

    def test_should_reject_added_event_file_and_exhaustive_inventory_changes(self):
        event = self.batch_dir / 'events.jsonl'
        event.write_bytes(b'')
        with self.assertRaisesRegex(base.CampaignError, 'inventory_changed'):
            self.validate()
        self.refresh_synthetic_identity()
        with self.assertRaisesRegex(base.CampaignError, 'observation_or_event_files'):
            self.validate()

    def test_should_reject_other_consumed_position_in_exception_campaign(self):
        campaign = base.read_json(self.failed_campaign)
        campaign['sessions'][1]['execution'] = {'exit_code': 1}
        self.fixture.write(self.failed_campaign, campaign)
        self.refresh_synthetic_identity()
        with self.assertRaisesRegex(base.CampaignError, 'other_positions_consumed'):
            self.validate()

    def test_should_reject_other_prior_execution_in_repository(self):
        folder = self.fixture.data / 'another-run'
        folder.mkdir()
        self.fixture.write(folder / 'campaign.json', {'sessions': [{'session_id': recovery.EXCEPTION_ID,
            'execution': {'exit_code': 1}}]})
        with self.assertRaisesRegex(base.CampaignError, 'prior_execution'):
            recovery.run_continuation(self.args)

    def test_should_reject_other_batch_or_orphan_observation(self):
        folder = self.fixture.data / 'another-run/final/navigation-v2-s05'
        folder.mkdir(parents=True)
        self.fixture.write(folder / 'observation.json', {'valid': False})
        with self.assertRaisesRegex(base.CampaignError, 'prior_files'):
            recovery.run_continuation(self.args)
        self.fixture.write(folder / 'batch.json', {'batch_id': 'navigation-v2-s05', 'observations': []})
        with self.assertRaisesRegex(base.CampaignError, 'prior_batch'):
            recovery.run_continuation(self.args)

    def test_should_reject_orphan_log_outside_the_exact_failed_preparation(self):
        folder = self.fixture.data / 'another-run/session-logs'
        folder.mkdir(parents=True)
        (folder / (recovery.EXCEPTION_ID + '.stdout.log')).write_bytes(b'')
        with self.assertRaisesRegex(base.CampaignError, 'prior_process_log'):
            recovery.run_continuation(self.args)

    def test_should_stop_recovery_on_first_new_failure_without_retry(self):
        f = self.fixture
        with patch.object(base, 'idle', side_effect=f.idle), patch.object(base, 'run_session', return_value={'exit_code': 1}) as run:
            with self.assertRaisesRegex(base.CampaignError, 'session_process_failed'):
                recovery.run_continuation(self.args)
        self.assertEqual(run.call_count, 1)
        folder = self.args.output_root / self.args.campaign_id
        state = base.read_json(folder / 'campaign.json')
        self.assertEqual(state['status'], 'interrupted_review_required')
        self.assertEqual([r['status'] for r in state['sessions']][1:], ['not_started'] * 8)
        self.assertTrue((folder / 'cancel.request').exists())
        self.assert_sources_preserved()

    def test_should_stop_if_first_new_batch_is_invalid_even_after_success_exit(self):
        f = self.fixture
        def invalid(*args):
            result = f.fake_session(*args)
            path = args[1] / 'final' / args[2]['session_id'] / 'batch.json'
            batch = base.read_json(path)
            batch['observations'][0]['valid'] = False
            f.write(path, batch)
            return result
        with patch.object(base, 'idle', side_effect=f.idle), patch.object(base, 'run_session', side_effect=invalid) as run:
            with self.assertRaisesRegex(base.CampaignError, 'incomplete_or_invalid'):
                recovery.run_continuation(self.args)
        self.assertEqual(run.call_count, 1)
        self.assert_sources_preserved()

    def test_should_refuse_existing_recovery_directory_and_wrong_serial(self):
        self.args.serial = 'wrong-device'
        with self.assertRaisesRegex(base.CampaignError, 'Serial disagrees'):
            recovery.run_continuation(self.args)
        self.args.serial = 'synthetic-device'
        folder = self.args.output_root / self.args.campaign_id
        folder.mkdir(parents=True)
        with self.assertRaisesRegex(base.CampaignError, 'destination_must_be_new'):
            recovery.run_continuation(self.args)

    def test_should_use_exact_amended_configuration_and_executor_without_mutating_frozen_globals(self):
        f = self.fixture
        old_executor = base.SESSION_SCRIPT
        new_executor = f.root / 'amended_executor.py'
        new_executor.write_text('# synthetic amended executor, never executed\n', encoding='utf-8')
        new_config = f.root / 'amended_navigation.json'
        config = base.read_json(f.configs / 'navigation.json')
        config.update(protocol_version='2.0.2', environment_limits={'battery_temp_min_c': None})
        f.write(new_config, config)
        new_freeze = f.root / 'amended_freeze.json'
        f.write(new_freeze, {'files_sha256': {f.relative(new_config): base.sha(new_config)},
            'code_sha256': {f.relative(new_executor): base.sha(new_executor)}})
        m = base.read_json(self.manifest)
        m.update(configuration=f.ref(new_config), session_script=f.ref(new_executor), base_freeze=f.ref(new_freeze))
        f.write(self.manifest, m)
        f.executor = new_executor
        def amended(*args):
            result = f.fake_session(*args)
            batch = args[1] / 'final' / args[2]['session_id'] / 'batch.json'
            value = base.read_json(batch)
            value['protocol_version'] = '2.0.2'
            f.write(batch, value)
            self.assertEqual(args[0][args[0].index('--config') + 1], str(new_config))
            return result
        with patch.object(base, 'idle', side_effect=f.idle), patch.object(base, 'run_session', side_effect=amended) as run:
            _, state = recovery.run_continuation(self.args)
        self.assertEqual(run.call_count, 9)
        self.assertEqual(state['protocol_version'], '2.0.2')
        self.assertEqual(state['session_script'], str(new_executor))
        self.assertEqual(base.SESSION_SCRIPT, old_executor)
        self.assertEqual(state['continuation_manifest'], state['recovery_manifest'])
        self.assert_sources_preserved()

    def test_should_reject_effective_executor_missing_from_new_freeze(self):
        alternate = self.fixture.root / 'unfrozen_executor.py'
        alternate.write_text('# never executed\n', encoding='utf-8')
        m = base.read_json(self.manifest)
        m['session_script'] = self.fixture.ref(alternate)
        self.fixture.write(self.manifest, m)
        with self.assertRaisesRegex(base.CampaignError, 'effective_input_not_in_freeze'):
            self.validate()


if __name__ == '__main__':
    unittest.main()
