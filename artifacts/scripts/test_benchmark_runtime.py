"""Testes de falhas e fronteiras; números sintéticos não são observações de desempenho."""
import copy
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmark_runtime import (ROOT, EVENT_PREFIX, CHUNK_PREFIX, CommandRunner, InvalidObservation,
    clean_environment, parse_am_start, parse_events, parse_meminfo, parse_pid,
    validate_navigation, validate_ready)
from collect_benchmark_v2 import Android, checked_config, device_metadata, display_guard, require_usable_display
from serve_benchmark_inputs import DEFAULT_SNAPSHOT, load_snapshot


class CollectorContractTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.sha, _ = load_snapshot(DEFAULT_SNAPSHOT)
        self.manifest['_folder'] = str(DEFAULT_SNAPSHOT.relative_to(ROOT))
        products = json.loads((DEFAULT_SNAPSHOT / self.manifest['responses'][0]['path']).read_bytes())
        response = self.manifest['responses'][0]
        self.events = [self.event('session_start', 1, 1), self.event('http_end', 2, 10,
            path='/products', status=200, body_bytes=response['bytes'], advertised_sha256=response['sha256']),
            self.event('catalog_ready', 3, 20, contract='catalog-ready-v1', generation=1,
                status='success', catalog_ids=self.manifest['catalog_ids'], visible_ids=[1],
                visible_urls=[products['products'][0]['thumbnail']], visible_image_rects=[[10, 100, 80, 80]],
                viewport=[0, 80, 400, 720], screen=[400, 800], device_pixel_ratio=3,
                text_scale_at_14=1, scroll_offset=0, images_decoded=True, post_frame_check=2),
            self.event('navigation_complete', 4, 51, product_id=1, start_monotonic_us=30,
                first_frame_monotonic_us=50, navigation_latency_us=20, boundary='details_loading_post_frame_callback'),
            self.event('http_start', 5, 60, path='/products/1')]

    def event(self, kind, seq, us, **fields):
        return dict(schema_version=2, event=kind, sequence=seq, monotonic_us=us,
                    run_id='test', pid=123, snapshot_sha256=self.sha, clock_id='clock1', **fields)

    def parse(self, events):
        return parse_events('\n'.join(EVENT_PREFIX + json.dumps(e) for e in events), 'test', 123, self.sha)

    def test_should_parse_cold_start_with_optional_android_fields(self):
        actual = parse_am_start('Status: ok\nLaunchState: COLD\nTotalTime: 321\nWaitTime: 340\n')
        self.assertEqual(actual['total_time_ms'], 321)
        self.assertIsNone(actual['this_time_ms'])
        self.assertIsNone(parse_am_start('Status: ok\nTotalTime: 12\n')['launch_state_reported'])

    def test_should_reject_missing_duplicate_or_warm_start(self):
        for value in ['Status: ok\n', 'Status: ok\nTotalTime: 0\n', 'Status: ok\nTotalTime: 2\nTotalTime: 3\n',
                      'Status: ok\nTotalTime: 2\nLaunchState: WARM\n', 'Warning: Activity already running\nStatus: ok\nTotalTime: 2\n']:
            with self.subTest(value=value), self.assertRaises(InvalidObservation):
                parse_am_start(value)

    def test_should_preserve_kib_and_convert_decimal_mb(self):
        raw = 'Applications Memory Usage (in Kilobytes):\n** MEMINFO in pid 123 [pkg] **\nTOTAL PSS: 1024 TOTAL RSS: 2048\n'
        actual = parse_meminfo(raw, 123, 'pkg')
        self.assertEqual(actual['total_pss_bytes'], 1048576)
        self.assertEqual(actual['total_pss_mb'], 1.048576)
        self.assertEqual(actual['total_rss_mb'], 2.097152)
        self.assertIsNone(parse_meminfo(raw.replace('TOTAL RSS: 2048', ''), 123, 'pkg')['total_rss_kib'])
        for bad in [raw.replace('TOTAL PSS: 1024', ''), raw.replace('pid 123', 'pid 124'),
                    raw.replace('[pkg]', '[other]'), raw.replace('Kilobytes', 'Bytes'), raw + 'TOTAL PSS: 2',
                    raw.replace('PSS: 1024', 'PSS: 1024.5')]:
            with self.subTest(raw=bad), self.assertRaises(InvalidObservation):
                parse_meminfo(bad, 123, 'pkg')

    def test_should_parse_historical_meminfo_without_rewriting_it(self):
        source = ROOT / 'artifacts/data/memory_raw/20260817T210854-0300/warmup_round_01_order_1_baseline.txt'
        actual = parse_meminfo(source.read_text(encoding='utf-8-sig'), 7720, 'br.usp.tcc.tcc_baseline_app')
        self.assertEqual(actual['total_pss_kib'], 118763)
        self.assertEqual(actual['total_rss_kib'], 197764)

    def test_should_require_one_pid_and_accept_absence(self):
        self.assertIsNone(parse_pid(''))
        self.assertEqual(parse_pid('123\n'), 123)
        for bad in ['123 124', '-1', '0', 'unauthorized']:
            with self.subTest(value=bad), self.assertRaises(InvalidObservation):
                parse_pid(bad)

    def test_should_ignore_stale_runs_and_deduplicate_identical_events(self):
        stale = dict(self.events[0], run_id='older', pid=456)
        self.assertEqual(self.parse([stale, *self.events, self.events[1]]), self.events)

    def test_should_reassemble_chunks_and_never_accept_incomplete_readiness(self):
        ready = self.events[2]
        encoded = base64.b64encode(json.dumps(ready).encode()).decode()
        parts = [encoded[i:i+480] for i in range(0, len(encoded), 480)]
        chunks = [dict(run_id='test', pid=123, sequence=3, part=i, total=len(parts), payload=p) for i, p in enumerate(parts)]
        prefix = '\n'.join(EVENT_PREFIX + json.dumps(e) for e in self.events[:2]) + '\n'
        def parse(values):
            return parse_events(prefix + '\n'.join(CHUNK_PREFIX + json.dumps(c) for c in values), 'test', 123, self.sha)
        self.assertEqual(parse(chunks), self.events[:3])
        self.assertIsNone(validate_ready(parse(chunks[:-1]), self.manifest))
        self.assertEqual(parse([*chunks, chunks[0]]), self.events[:3])
        for bad in [[*chunks, dict(chunks[0], payload='wrong')], [dict(c, pid=999) for c in chunks]]:
            with self.assertRaises(InvalidObservation):
                parse(bad)

    def test_should_reject_mixed_identity_clock_gaps_and_conflicts(self):
        for index, key, value in [(1, 'pid', 456), (1, 'clock_id', 'other'), (1, 'snapshot_sha256', 'x'),
                                  (1, 'sequence', 9), (1, 'monotonic_us', 0), (0, 'event', 'catalog_ready')]:
            bad = copy.deepcopy(self.events)
            bad[index][key] = value
            with self.subTest(key=key), self.assertRaises(InvalidObservation):
                self.parse(bad)
        with self.assertRaises(InvalidObservation):
            self.parse([*self.events, dict(self.events[1], status=500)])
        for raw in ['{', '[]']:
            with self.subTest(raw=raw), self.assertRaises(InvalidObservation):
                parse_events(EVENT_PREFIX + raw, 'test', 123, self.sha)

    def test_should_require_decoded_visible_images_and_verified_catalog(self):
        ready = validate_ready(self.events[:3], self.manifest)
        self.assertEqual(ready['visible_ids'], [1])
        self.assertIsNone(validate_ready(self.events[:2], self.manifest))
        for key, value in [('images_decoded', False), ('visible_ids', [999]), ('visible_ids', [[]]),
                           ('visible_urls', ['https://external']), ('scroll_offset', 1), ('generation', 0),
                           ('viewport', [0, 0, 900, 900]), ('post_frame_check', 1), ('device_pixel_ratio', 0),
                           ('visible_image_rects', [[0, 0, 10, 10]])]:
            bad = copy.deepcopy(self.events[:3]); bad[2][key] = value
            with self.subTest(key=key), self.assertRaises(InvalidObservation):
                validate_ready(bad, self.manifest)
        for bad in [self.events[:3] + [self.event('catalog_invalid', 4, 30)],
                    self.events[:3] + [self.event('http_error', 4, 30)]]:
            with self.assertRaises(InvalidObservation):
                validate_ready(bad, self.manifest)
        bad = copy.deepcopy(self.events[:3]); bad[1]['advertised_sha256'] = 'wrong'
        with self.assertRaises(InvalidObservation):
            validate_ready(bad, self.manifest)

    def test_should_require_product_match_and_http_after_navigation(self):
        ready = self.events[2]
        result = validate_navigation(self.events, ready, 1)
        self.assertEqual(result['navigation_latency_us'], 20)
        self.assertIsNone(validate_navigation(self.events[:4], ready, 1))
        for index, key, value in [(3, 'product_id', 2), (3, 'navigation_latency_us', 21),
                                  (3, 'boundary', 'content_ready'), (4, 'monotonic_us', 40)]:
            bad = copy.deepcopy(self.events); bad[index][key] = value
            with self.subTest(key=key), self.assertRaises(InvalidObservation):
                validate_navigation(bad, ready, 1)
        with self.assertRaises(InvalidObservation):
            validate_navigation(self.events + [self.event('catalog_invalidated', 6, 25)], ready, 1)

    def test_should_drop_credentials_proxies_and_java_injection(self):
        values, report = clean_environment({'Path': 'safe', 'FAKE_TOKEN': 'secret', 'HTTPS_PROXY': 'secret', 'JAVA_TOOL_OPTIONS': 'secret'})
        self.assertEqual(set(values), {'Path', 'PYTHONUTF8', 'PYTHONDONTWRITEBYTECODE'})
        self.assertEqual(report['dropped_count'], 3)
        self.assertNotIn('secret', json.dumps(report))

    def test_should_preserve_output_and_mark_timed_out_owned_command(self):
        with tempfile.TemporaryDirectory() as temp:
            runner = CommandRunner(temp)
            with self.assertRaises(InvalidObservation):
                runner.run([sys.executable, '-u', '-c', 'import time; print("before-timeout"); time.sleep(5)'], timeout=.2)
            self.assertTrue(runner.records[0]['timed_out'])
            self.assertIn('before-timeout', (Path(temp) / runner.records[0]['stdout']).read_text())
            with self.assertRaises(InvalidObservation):
                runner.run(['tcc-does-not-exist-0010'])
            self.assertIsNone(runner.records[1]['exit_code'])

    def test_should_refuse_draft_protocol_for_final(self):
        draft = ROOT / 'docs/benchmarks/protocol_v2_draft.json'
        self.assertEqual(checked_config(draft, 'validation')['schema_version'], 2)
        with self.assertRaises(InvalidObservation):
            checked_config(draft, 'final')

    def test_should_reject_unauthorized_selected_device_without_auto_selection(self):
        runner = unittest.mock.Mock()
        runner.run.return_value = ({}, 'List of devices attached\nchosen unauthorized\nother device model:test\n', '')
        with self.assertRaisesRegex(InvalidObservation, 'not_authorized'):
            device_metadata(Android('adb', 'chosen', runner), False)
        self.assertEqual(runner.run.call_count, 1)

    def test_should_reject_pid_query_failure_even_with_empty_output(self):
        android = Android('adb', 'chosen', unittest.mock.Mock())
        with patch.object(android, 'call', return_value=({'exit_code': 1, 'timed_out': False}, '', 'device offline')):
            with self.assertRaises(InvalidObservation):
                android.pid('pkg')

    def test_should_restore_display_setting_even_when_keyguard_is_locked(self):
        android = unittest.mock.Mock()
        def call(*args, **kwargs):
            if args[:4] == ('shell', 'settings', 'get', 'global'):
                output = '0\n'
            elif args == ('shell', 'dumpsys', 'power'):
                output = '  mWakefulness=Awake\n'
            elif args == ('shell', 'dumpsys', 'window', 'policy'):
                output = '  showing=true\n'
            else:
                output = ''
            return {'exit_code': 0, 'timed_out': False}, output, ''
        android.call.side_effect = call
        batch = {}
        with self.assertRaisesRegex(InvalidObservation, 'keyguard'):
            with display_guard(android, batch):
                self.fail('Locked phone cannot enter a measurement')
        self.assertTrue(batch['display_policy']['restored'])
        self.assertEqual(android.call.call_args.args, ('shell', 'settings', 'put', 'global', 'stay_on_while_plugged_in', '0'))

    def test_should_refuse_asleep_display_before_launching(self):
        android = unittest.mock.Mock()
        android.call.return_value = ({}, 'mWakefulness=Dozing\n', '')
        with self.assertRaisesRegex(InvalidObservation, 'not_awake'):
            require_usable_display(android)


if __name__ == '__main__':
    unittest.main()
