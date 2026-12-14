"""Synthetic continuation checks: no ADB, Flutter, builds or device acquisition."""
from argparse import Namespace
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import continue_campaign_0023 as continuation

base = continuation.base


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.data = self.root / 'artifacts/data'
        self.data.mkdir(parents=True)
        self.configs = self.root / 'configs'
        self.configs.mkdir()
        self.original_dir = self.data / 'original'
        self.original_dir.mkdir()
        self.executor = self.root / 'synthetic_executor.py'
        self.executor.write_text('# This file is hashed, never executed.\n', encoding='utf-8')
        for module, name, value in ((continuation, 'ROOT', self.root),
                                    (base, 'ROOT', self.root),
                                    (base, 'SESSION_SCRIPT', self.executor)):
            binding = patch.object(module, name, value)
            binding.start()
            self.addCleanup(binding.stop)
        self.output = io.StringIO()
        capture = redirect_stdout(self.output)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)
        apps = {}
        for variant in ('single_package', 'multi_package'):
            path = self.root / (variant + '.apk')
            path.write_bytes(variant.encode())
            apps[variant] = {'path': path.name, 'bytes': path.stat().st_size, 'sha256': base.sha(path)}
        self.prepared = self.write(self.root / 'prepared.json', {'apps': apps})
        sessions = []
        for metric, count in (('build', 8), ('cold-start', 12), ('memory', 8), ('navigation', 12)):
            ids = [f'{metric}-v2-s{i:02}' for i in range(1, count + 1)]
            self.write(self.configs / (metric + '.json'), {
                'metric': metric, 'status': 'frozen', 'protocol_version': '2.0.1',
                'mode': 'release', 'session_ids': ids, 'session_idle_seconds': 60,
                'warmup_pairs': 2, 'observation_pairs': 4,
                'expected_device': {'serial': 'synthetic-device'}})
            sessions.extend({'session_id': sid, 'metric': metric,
                             'status': 'not_started' if sid in continuation.ALLOWED else 'passed'}
                            for sid in ids)
        # The original s04 only entered idle. This is not consumed acquisition.
        sessions[31]['status'] = 'interrupted_review_required'
        sessions[31]['idle_started_at_utc'] = '2026-09-07T01:00:00+00:00'
        self.original = self.write(self.original_dir / 'campaign.json', {
            'status': 'interrupted_review_required', 'error': 'CampaignError:campaign_cancel_requested',
            'sessions': sessions})
        self.cancel = self.write(self.original_dir / 'cancel.request', {'reason': 'author requested rest'})
        self.original_bytes = self.original.read_bytes()
        self.cancel_bytes = self.cancel.read_bytes()
        original_identity = patch.object(continuation, 'ORIGINAL_SHA', base.sha(self.original))
        original_identity.start()
        self.addCleanup(original_identity.stop)
        self.counts = self.write(self.root / 'counts.json', {'status': 'partial_checkpoint_verified'})
        self.sources = self.write(self.root / 'sources.json', {
            self.relative(self.original): {'sha256': base.sha(self.original)},
            self.relative(self.cancel): {'sha256': base.sha(self.cancel)}})
        frozen_files = {self.relative(p): base.sha(p) for p in self.configs.glob('*.json')}
        frozen_files[self.relative(self.prepared)] = base.sha(self.prepared)
        self.freeze = self.write(self.root / 'base_freeze.json', {
            'files_sha256': frozen_files, 'code_sha256': {self.relative(self.executor): base.sha(self.executor)}})
        self.manifest = self.write(self.root / 'continuation_manifest.json', {
            'status': 'frozen', 'allowed_session_ids': list(continuation.ALLOWED),
            'files_sha256': {self.relative(self.executor): base.sha(self.executor)},
            'original_campaign': self.ref(self.original), 'cancellation': self.ref(self.cancel),
            'checkpoint': {'counts': self.ref(self.counts), 'sources': self.ref(self.sources)},
            'base_freeze': self.ref(self.freeze),
            'configuration': self.ref(self.configs / 'navigation.json'),
            'prepared_from': self.ref(self.prepared), 'session_script': self.ref(self.executor),
            'frozen_at_utc': '2026-09-07T12:00:00+00:00'})
        self.args = Namespace(manifest=self.manifest, campaign_id='synthetic-continuation',
            serial='synthetic-device', adb=None, output_root=self.data / 'runs',
            session_timeout_seconds=60, campaign_timeout_seconds=600, cleanup_grace_seconds=2)
        self.transitions = []

    def relative(self, path):
        return path.relative_to(self.root).as_posix()

    def ref(self, path):
        return {'path': self.relative(path), 'sha256': base.sha(path)}

    @staticmethod
    def write(path, value):
        base.atomic_json(path, value)
        return path

    def modify_manifest(self, modifier):
        value = base.read_json(self.manifest)
        modifier(value)
        self.write(self.manifest, value)

    def idle(self, folder, seconds, deadline):
        self.assertEqual(seconds, 60)
        self.assertGreater(deadline, time.monotonic())
        state = base.read_json(folder / 'campaign.json')
        self.transitions.append(('idle', state['current_session']))

    def fake_session(self, command, folder, record, state, persist, *limits):
        self.assertEqual(command[command.index('--serial') + 1], 'synthetic-device')
        self.assertEqual(command[command.index('--metric') + 1], 'navigation')
        self.assertEqual(command[command.index('--batch-id') + 1], record['session_id'])
        self.assertEqual(command[2], str(self.executor))
        self.assertIn('--assisted', command)
        self.assertEqual(record['status'], 'running')
        self.assertEqual(state['owner_pid'], base.os.getpid())
        self.transitions.append(('run', record['session_id']))
        batch = folder / 'final' / record['session_id'] / 'batch.json'
        batch.parent.mkdir(parents=True)
        self.write(batch, {'batch_id': record['session_id'], 'metric': 'navigation',
            'phase': 'final', 'protocol_version': '2.0.1', 'configuration_sha256': record['config_sha256'],
            'status': 'passed', 'session_complete': True, 'observations': [{'valid': True}] * 12})
        return {'exit_code': 0}

    def run_fake(self, session=None):
        with patch.object(base, 'idle', side_effect=self.idle), patch.object(
                base, 'run_session', side_effect=session or self.fake_session) as run:
            result = continuation.run_continuation(self.args)
        return result, run

    def assert_original_preserved(self):
        self.assertEqual(self.original.read_bytes(), self.original_bytes)
        self.assertEqual(self.cancel.read_bytes(), self.cancel_bytes)

    def test_should_validate_original_idle_and_run_only_nine_positions_serially(self):
        continuation.validate_manifest(self.manifest)
        (folder, state), run = self.run_fake()
        self.assertEqual(run.call_count, 9)
        self.assertEqual(self.transitions, [(kind, sid) for sid in continuation.ALLOWED for kind in ('idle', 'run')])
        self.assertEqual(state['status'], 'attempts_completed')
        self.assertEqual([r['session_id'] for r in state['sessions']], continuation.ALLOWED)
        self.assertTrue(all(r['status'] == 'passed' for r in state['sessions']))
        self.assertFalse((folder / 'cancel.request').exists())
        self.assertFalse((self.data / '.campaign-0012.lock').exists())
        self.assert_original_preserved()

    def test_should_reject_changed_status_duplicate_or_consumed_allowed_ids(self):
        original = self.manifest.read_bytes()
        cases = [('status', 'draft'), ('allowed_session_ids', continuation.ALLOWED + [continuation.ALLOWED[0]]),
                 ('allowed_session_ids', ['navigation-v2-s03'] + continuation.ALLOWED[1:])]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.manifest.write_bytes(original)
                self.modify_manifest(lambda m: m.update({key: value}))
                with self.assertRaisesRegex(base.CampaignError, 'calendar_or_status_changed'):
                    continuation.validate_manifest(self.manifest)

    def test_should_reject_original_hash_tampering_and_new_identity(self):
        self.write(self.original, {'status': 'attempts_completed', 'sessions': []})
        with self.assertRaisesRegex(base.CampaignError, 'source_changed'):
            continuation.validate_manifest(self.manifest)
        self.modify_manifest(lambda m: m.update(original_campaign=self.ref(self.original)))
        with self.assertRaisesRegex(base.CampaignError, 'original_checkpoint_identity_changed'):
            continuation.validate_manifest(self.manifest)

    def test_should_reject_checkpoint_tampering_even_if_counts_still_claim_verified(self):
        self.write(self.counts, {'status': 'partial_checkpoint_verified', 'tamper': True})
        with self.assertRaisesRegex(base.CampaignError, 'source_changed'):
            continuation.validate_manifest(self.manifest)

    def test_should_reject_checkpoint_source_tampering_and_unverified_checkpoint(self):
        self.write(self.sources, {'invented': {'sha256': '0' * 64}})
        with self.assertRaisesRegex(base.CampaignError, 'source_changed'):
            continuation.validate_manifest(self.manifest)
        self.modify_manifest(lambda m: m['checkpoint'].update(sources=self.ref(self.sources)))
        self.write(self.counts, {'status': 'unverified'})
        self.modify_manifest(lambda m: m['checkpoint'].update(counts=self.ref(self.counts)))
        with self.assertRaisesRegex(base.CampaignError, 'checkpoint_not_verified'):
            continuation.validate_manifest(self.manifest)

    def test_should_reject_changed_frozen_inputs_and_executor_disagreement(self):
        configuration = self.configs / 'memory.json'
        configuration.write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(base.CampaignError, 'source_changed'):
            continuation.validate_manifest(self.manifest)
        frozen = base.read_json(self.freeze)
        frozen['files_sha256'][self.relative(configuration)] = base.sha(configuration)
        self.write(self.freeze, frozen)
        replacement = self.root / 'other_executor.py'
        replacement.write_text('# never executed\n', encoding='utf-8')
        self.modify_manifest(lambda m: m.update(base_freeze=self.ref(self.freeze), session_script=self.ref(replacement)))
        with self.assertRaisesRegex(base.CampaignError, 'executor_disagrees'):
            continuation.validate_manifest(self.manifest)

    def test_should_reject_wrong_serial_before_any_session(self):
        self.args.serial = 'another-device'
        with patch.object(base, 'run_session') as run:
            with self.assertRaisesRegex(base.CampaignError, 'Serial disagrees'):
                continuation.run_continuation(self.args)
        run.assert_not_called()
        self.assert_original_preserved()

    def test_should_refuse_existing_output_without_modifying_it(self):
        folder = self.args.output_root / self.args.campaign_id
        folder.mkdir(parents=True)
        marker = folder / 'preserve.txt'
        marker.write_text('original', encoding='utf-8')
        with self.assertRaisesRegex(base.CampaignError, 'destination_must_be_new'):
            continuation.run_continuation(self.args)
        self.assertEqual(marker.read_text(), 'original')

    def test_should_refuse_position_consumed_in_another_batch(self):
        self.write(self.data / 'batch.json', {'batch_id': continuation.ALLOWED[0]})
        with self.assertRaisesRegex(base.CampaignError, 'already has evidence'):
            continuation.run_continuation(self.args)
        self.assertFalse((self.args.output_root / self.args.campaign_id).exists())

    def test_should_refuse_prior_execution_even_without_batch(self):
        path = self.data / 'previous-continuation'
        path.mkdir()
        self.write(path / 'campaign.json', {'sessions': [{'session_id': continuation.ALLOWED[0],
            'status': 'interrupted_review_required', 'execution': {'session_pid': 12345}}]})
        with self.assertRaisesRegex(base.CampaignError, 'prior_execution'):
            continuation.run_continuation(self.args)

    def test_should_refuse_orphan_process_log_even_without_campaign_or_batch(self):
        logs = self.data / 'previous-continuation/session-logs'
        logs.mkdir(parents=True)
        (logs / (continuation.ALLOWED[0] + '.stdout.log')).write_bytes(b'')
        with self.assertRaisesRegex(base.CampaignError, 'prior_process_log'):
            continuation.run_continuation(self.args)

    def test_should_refuse_orphan_final_observation_without_batch_or_campaign(self):
        previous = self.data / 'previous-continuation/final' / continuation.ALLOWED[0]
        previous.mkdir(parents=True)
        self.write(previous / 'observation.json', {'valid': True})
        with self.assertRaisesRegex(base.CampaignError, 'prior_files'):
            continuation.run_continuation(self.args)

    def test_should_stop_on_first_process_failure_and_preserve_remaining_positions(self):
        with patch.object(base, 'idle', side_effect=self.idle), patch.object(
                base, 'run_session', return_value={'exit_code': 1}) as run:
            with self.assertRaisesRegex(base.CampaignError, 'session_process_failed'):
                continuation.run_continuation(self.args)
        self.assertEqual(run.call_count, 1)
        folder = self.args.output_root / self.args.campaign_id
        state = base.read_json(folder / 'campaign.json')
        self.assertEqual(state['status'], 'interrupted_review_required')
        self.assertEqual([r['status'] for r in state['sessions']][1:], ['not_started'] * 8)
        self.assertTrue((folder / 'cancel.request').exists())
        self.assert_original_preserved()

    def test_should_stop_on_first_invalid_batch_despite_zero_process_exit(self):
        def invalid(*args):
            result = self.fake_session(*args)
            batch = args[1] / 'final' / args[2]['session_id'] / 'batch.json'
            value = base.read_json(batch)
            value['observations'][0]['valid'] = False
            self.write(batch, value)
            return result
        with patch.object(base, 'idle', side_effect=self.idle), patch.object(
                base, 'run_session', side_effect=invalid) as run:
            with self.assertRaisesRegex(base.CampaignError, 'incomplete_or_invalid'):
                continuation.run_continuation(self.args)
        self.assertEqual(run.call_count, 1)
        self.assert_original_preserved()

    def test_should_stop_if_manifest_changes_between_sessions(self):
        def changed(*args):
            result = self.fake_session(*args)
            self.modify_manifest(lambda m: m.update(tampered_after_first_session=True))
            return result
        with patch.object(base, 'idle', side_effect=self.idle), patch.object(
                base, 'run_session', side_effect=changed) as run:
            with self.assertRaisesRegex(base.CampaignError, 'continuation_manifest_changed'):
                continuation.run_continuation(self.args)
        self.assertEqual(run.call_count, 1)
        self.assert_original_preserved()

    def test_should_honor_own_cancel_without_removing_original_cancel(self):
        def cancel(folder, seconds, deadline):
            base.request_cancel(folder, 'synthetic interruption')
            base.check_control(folder, deadline)
        with patch.object(base, 'idle', side_effect=cancel), patch.object(base, 'run_session') as run:
            with self.assertRaisesRegex(base.CampaignError, 'cancel_requested'):
                continuation.run_continuation(self.args)
        run.assert_not_called()
        self.assert_original_preserved()

    def test_should_use_frozen_helper_to_preserve_real_child_pid_stdout_and_stderr(self):
        folder = self.data / 'synthetic-process'
        folder.mkdir()
        record = {'session_id': 'synthetic-child'}
        command = [sys.executable, '-B', '-c', "import sys; print('child output'); print('child diagnostic', file=sys.stderr)"]
        result = base.run_session(command, folder, record, {}, lambda: None, time.monotonic() + 10, 10, 2)
        self.assertEqual(result['exit_code'], 0)
        self.assertGreater(result['session_pid'], 0)
        self.assertIn('child output', Path(result['stdout']).read_text())
        self.assertIn('child diagnostic', Path(result['stderr']).read_text())
        self.assertEqual(result['stdout_sha256'], base.sha(result['stdout']))
        self.assertEqual(result['stderr_sha256'], base.sha(result['stderr']))
        self.assert_original_preserved()

    def test_should_use_frozen_helper_for_cooperative_timeout_and_keep_evidence(self):
        folder = self.data / 'synthetic-timeout'
        folder.mkdir()
        record = {'session_id': 'synthetic-child'}
        child = "import pathlib,time,sys; p=pathlib.Path(sys.argv[1]); print('waiting', flush=True)\nwhile not p.exists(): time.sleep(.01)"
        command = [sys.executable, '-B', '-c', child, str(folder / 'cancel.request')]
        with self.assertRaisesRegex(base.CampaignError, 'session_timeout'):
            base.run_session(command, folder, record, {}, lambda: None, time.monotonic() + 10, 0.1, 3)
        result = record['execution']
        self.assertGreater(result['session_pid'], 0)
        self.assertTrue((folder / 'cancel.request').exists())
        self.assertFalse(result['termination']['forced_termination'])
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['stdout_sha256'], base.sha(result['stdout']))
        self.assertEqual(result['stderr_sha256'], base.sha(result['stderr']))
        self.assert_original_preserved()


if __name__ == '__main__':
    unittest.main()
