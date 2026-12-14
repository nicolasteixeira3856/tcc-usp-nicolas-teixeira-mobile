"""Analytical regression tests: units, pairing, eligibility and session inference."""
import copy
import math
from pathlib import Path
import statistics
import tempfile
import unittest

from analyze_campaign_0017 import (converted, descriptives, execute, independent_check,
                                   interval, make_pairs, make_sessions, summarize)


def observation(session, pair, variant, value, warmup=False, order=1):
    return {'metric': 'build', 'session': session, 'pair_id': pair, 'variant': variant,
            'value': value, 'warmup': warmup, 'included_in_final': not warmup, 'valid': True,
            'order_in_pair': order, 'source_period': 'original', 'protocol_version': '2.0.1',
            'unit': 's', 'run_id': '-'.join((session, pair, variant)),
            'started_at_utc': session + pair}


def observations(differences):
    rows = []
    for session, values in enumerate(differences):
        for pair, difference in enumerate(values):
            for variant, value, order in [('single_package', 10, 1), ('multi_package', 10 + difference, 2)]:
                rows.append(observation(str(session), str(pair), variant, value, order=order))
    return rows


class AnalysisTests(unittest.TestCase):
    def test_should_convert_decimal_mb_from_kib_instead_of_mib(self):
        self.assertEqual(converted('memory', 1024), 1.048576)
        self.assertNotEqual(converted('memory', 1024), 1)

    def test_should_preserve_microseconds_until_presentation(self):
        self.assertEqual(converted('navigation', 10901), 10.901)
        self.assertEqual(converted('build', 36614055500), 36.6140555)
        self.assertEqual(converted('cold-start', 121), 121)

    def test_should_reject_nonfinite_and_nonpositive_measurements(self):
        for value in (0, -1, math.nan, math.inf, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                converted('build', value)

    def test_should_use_multiple_minus_single_sign(self):
        self.assertEqual(make_pairs(observations([[2]]))[0]['difference_multi_minus_single'], 2)

    def test_should_reject_missing_counterpart(self):
        with self.assertRaisesRegex(ValueError, 'Missing counterpart'):
            make_pairs(observations([[2]])[:1])

    def test_should_reject_duplicate_run(self):
        rows = observations([[2]])
        with self.assertRaisesRegex(ValueError, 'Duplicate run'):
            make_pairs(rows + rows[:1])

    def test_should_reject_duplicate_variant_with_other_run(self):
        rows = observations([[2]])
        duplicate = dict(rows[0], run_id='unique')
        with self.assertRaisesRegex(ValueError, 'Duplicate/unknown'):
            make_pairs(rows + [duplicate])

    def test_should_reject_mixed_pair_unit_or_period(self):
        for field, value in [('unit', 'ms'), ('source_period', 'continuation')]:
            rows = observations([[2]])
            rows[0][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'Mixed pair'):
                make_pairs(rows)

    def test_should_reject_invalid_or_promoted_warmup(self):
        for field, value in [('valid', False), ('warmup', True)]:
            rows = observations([[2]])
            for row in rows:
                row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_pairs(rows)

    def test_should_reject_same_order_for_both_variants(self):
        rows = observations([[2]])
        rows[1]['order_in_pair'] = 1
        with self.assertRaisesRegex(ValueError, 'Invalid pair order'):
            make_pairs(rows)

    def test_should_exclude_warmup_without_removing_it_from_dataset(self):
        rows = observations([[2], [4]])
        for variant, value, order in [('single_package', 1, 1), ('multi_package', 1000, 2)]:
            rows.append(observation('0', 'warmup', variant, value, warmup=True, order=order))
        pairs = make_pairs(rows)
        sessions = make_sessions(pairs)
        self.assertEqual(len(pairs), 3)
        self.assertEqual([s['paired_difference_mean'] for s in sessions], [2, 4])

    def test_should_weight_sessions_equally_even_with_different_pair_counts(self):
        rows = observations([[1], [5, 5, 5]])
        sessions = make_sessions(make_pairs(rows))
        self.assertEqual(statistics.mean(s['paired_difference_mean'] for s in sessions), 3)
        self.assertNotEqual(statistics.mean([1, 5, 5, 5]), 3)

    def test_should_keep_large_valid_values_without_outlier_exclusion(self):
        sessions = make_sessions(make_pairs(observations([[1, 1000], [2, 3]])))
        self.assertEqual(sessions[0]['paired_difference_mean'], 500.5)

    def test_should_not_provide_primary_ci_with_fewer_than_six_sessions(self):
        self.assertIsNone(interval([1, 2, 3, 4, 5], minimum=6)['ci95'])
        self.assertIsNotNone(interval([1, 2, 3, 4, 5, 6], minimum=6)['ci95'])

    def test_should_match_known_student_interval(self):
        result = interval([1, 2, 3, 4, 5, 6], minimum=6)
        # t(0.975,5)=2.5705818356, sample SD=sqrt(3.5), SE=sqrt(3.5/6).
        half = 2.570581835636314 * math.sqrt(3.5 / 6)
        self.assertAlmostEqual(result['ci95'][0], 3.5 - half, places=10)
        self.assertAlmostEqual(result['ci95'][1], 3.5 + half, places=10)

    def test_should_calculate_sample_sd_and_inclusive_quartiles(self):
        d = descriptives([1, 2, 3, 4])
        self.assertAlmostEqual(d['sd'], math.sqrt(5 / 3))
        self.assertEqual((d['q1'], d['median'], d['q3']), (1.75, 2.5, 3.25))

    def test_should_match_independent_vectorized_formula(self):
        sessions = make_sessions(make_pairs(observations([[1], [2], [4], [-2], [0], [3]])))
        result = {'metric': 'build', 'primary_difference': interval([1, 2, 4, -2, 0, 3], minimum=6)}
        self.assertEqual(independent_check(result, sessions)['status'], 'passed')
        changed = copy.deepcopy(result)
        changed['primary_difference']['mean'] += 1
        with self.assertRaisesRegex(ValueError, 'Independent mean'):
            independent_check(changed, sessions)

    def test_should_preserve_odd_session_only_in_adjacent_block_diagnostic(self):
        rows = observations([[1], [2], [3], [4], [5], [6], [7]])
        for session in range(7):
            for variant, value, order in [('single_package', 10, 1), ('multi_package', 11, 2)]:
                rows.append(observation(str(session), 'warmup', variant, value, warmup=True, order=order))
        pairs = make_pairs(rows)
        result = summarize('build', rows, pairs, make_sessions(pairs))
        self.assertEqual(result['primary_difference']['n'], 7)
        self.assertEqual(result['diagnostics']['adjacent_session_blocks_sensitivity']['n'], 3)
        self.assertEqual(result['diagnostics']['omitted_last_if_odd'], '6')
        self.assertEqual(result['primary_difference']['mean'], 4)

    def test_should_never_overwrite_existing_analysis_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'already exists'):
                execute(Path(folder))


if __name__ == '__main__':
    unittest.main(verbosity=2)
