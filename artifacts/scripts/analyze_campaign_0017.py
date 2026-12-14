"""Reproduce the final campaign analysis from audited files, without acquisition.

The v2.0.0 estimator is unchanged. Session identities retain the permitted 2.0.1
and 2.0.2 configurations; the previous canonical reader cannot mix these hashes.
Inputs are immutable and an existing output directory is never overwritten.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import sys

import numpy as np
import scipy
from scipy.stats import t

from analyze_protocol_v2 import FIELDS, interval, pair_rows, summarize_batches
from audit_conditions_0023 import analyze_allowed_conditions, allowed_configuration_change
from benchmark_runtime import ROOT, parse_am_start, parse_events, parse_meminfo, validate_navigation

COMBINED = 'artifacts/data/refactor/0023/audit-conditions-01'
MANIFEST = COMBINED + '/combined_manifest.json'
MANIFEST_SHA = 'c6f1e27e3ef8bfec9d7e659738cbb661c191453cc1c6e67c320e1d40a64e20f7'
AUDITS = {
    'cold-start': ('artifacts/data/refactor/0013/audit', 'f7a785af30089ace7d30ec015e64e7d80511f0edbf3e6cd0a70b773fd318b01b'),
    'memory': ('artifacts/data/refactor/0014/audit', 'b5d183b879472d80474efa910a11ea1225f846bb4822606aa76aa32239f2149d'),
    'navigation': ('artifacts/data/refactor/0015/audit-03', 'acd42896ebaf1c3243f1ade0855e5770f233c9a0e9a4386e68d5e300ca28c0e8'),
}
UNITS = {'build': 's', 'cold-start': 'ms', 'memory': 'MB', 'navigation': 'ms'}
LABELS = {'build': 'Tempo de build', 'cold-start': 'Cold start do processo',
          'memory': 'TOTAL PSS no catálogo pronto', 'navigation': 'Navegação até callback pós-frame'}
EXPECTED = {'build': (8, 48, 16), 'cold-start': (12, 144, 48),
            'memory': (8, 96, 32), 'navigation': (12, 144, 48)}
PACKAGES = {'single_package': 'br.usp.tcc.singlepackage', 'multi_package': 'br.usp.tcc.multipackage'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Sources:
    """Record actual consumed bytes and enforce all supplied prior digests."""
    def __init__(self):
        self.actual = {}
        self.expected = {}

    def inventory(self, path):
        inventory = self.json(path)
        for name, value in inventory.items():
            digest = value['sha256'] if isinstance(value, dict) else value
            require(name not in self.expected or self.expected[name] == digest,
                    'Conflicting source inventories: ' + name)
            self.expected[name] = digest

    def source(self, path, expected=None):
        path = (ROOT / path).resolve()
        require(path.is_relative_to(ROOT), 'Source outside workspace')
        name = path.relative_to(ROOT).as_posix()
        if name not in self.actual:
            self.actual[name] = {'sha256': sha(path), 'bytes': path.stat().st_size}
        entry = self.actual[name]
        for digest in (expected, self.expected.get(name)):
            require(digest is None or entry['sha256'] == digest, 'Source digest changed: ' + name)
        return path

    def json(self, path, expected=None):
        return json.loads(self.source(path, expected).read_text(encoding='utf-8'))

    def csv(self, path):
        with self.source(path).open(encoding='utf-8-sig', newline='') as stream:
            return list(csv.DictReader(stream))


def close(a, b, label):
    require(math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-11), label)


def converted(metric, raw):
    require(isinstance(raw, (int, float)) and not isinstance(raw, bool)
            and math.isfinite(raw) and raw > 0, 'Invalid raw measurement')
    if metric == 'memory':
        return raw * 1024 / 1_000_000
    return raw / {'build': 1_000_000_000, 'cold-start': 1, 'navigation': 1000}[metric]


def descriptives(values):
    values = list(values)
    require(bool(values) and all(math.isfinite(x) for x in values), 'Invalid descriptive data')
    quartiles = statistics.quantiles(values, n=4, method='inclusive') if len(values) > 1 else values * 3
    return {'n': len(values), 'mean': statistics.mean(values), 'median': statistics.median(values),
            'sd': statistics.stdev(values) if len(values) > 1 else None,
            'min': min(values), 'max': max(values), 'q1': quartiles[0], 'q3': quartiles[2],
            'iqr': quartiles[2] - quartiles[0], 'quartile_method': 'linear inclusive (Excel PERCENTILE.INC)'}


def make_pairs(rows):
    groups = defaultdict(dict)
    runs = set()
    for row in rows:
        require(row['run_id'] not in runs, 'Duplicate run identity')
        runs.add(row['run_id'])
        key = (row['metric'], row['session'], row['pair_id'])
        require(row['variant'] in PACKAGES and row['variant'] not in groups[key], 'Duplicate/unknown pair variant')
        groups[key][row['variant']] = row
    pairs = []
    for (metric, session, pair), group in groups.items():
        require(set(group) == set(PACKAGES), 'Missing counterpart')
        single, multi = group['single_package'], group['multi_package']
        for field in ('warmup', 'included_in_final', 'source_period', 'protocol_version', 'unit'):
            require(single[field] == multi[field], 'Mixed pair ' + field)
        require({single['order_in_pair'], multi['order_in_pair']} == {1, 2}, 'Invalid pair order')
        require(single['unit'] == UNITS[metric], 'Invalid unit')
        require(all(x['valid'] for x in group.values()), 'Invalid attempt cannot be promoted')
        require(single['included_in_final'] == (not single['warmup']), 'Warmup/final mismatch')
        pairs.append({'metric': metric, 'session': session, 'pair_id': pair,
                      'warmup': single['warmup'], 'included_in_final': single['included_in_final'],
                      'single': single['value'], 'multi': multi['value'],
                      'difference_multi_minus_single': multi['value'] - single['value'],
                      'unit': single['unit'], 'first_variant': min(group, key=lambda v: group[v]['order_in_pair']),
                      'source_period': single['source_period'], 'protocol_version': single['protocol_version'],
                      'single_run_id': single['run_id'], 'multi_run_id': multi['run_id'],
                      'started_at_utc': min(x['started_at_utc'] for x in group.values())})
    return sorted(pairs, key=lambda row: row['started_at_utc'])


def make_sessions(pairs):
    groups = defaultdict(list)
    for pair in pairs:
        if pair['included_in_final']:
            groups[(pair['metric'], pair['session'])].append(pair)
    sessions = []
    for (metric, session), group in groups.items():
        sessions.append({'metric': metric, 'session': session, 'retained_pairs': len(group),
                         'single_mean': statistics.mean(p['single'] for p in group),
                         'multi_mean': statistics.mean(p['multi'] for p in group),
                         'paired_difference_mean': statistics.mean(p['difference_multi_minus_single'] for p in group),
                         'unit': UNITS[metric], 'source_period': group[0]['source_period'],
                         'protocol_version': group[0]['protocol_version'],
                         'started_at_utc': min(p['started_at_utc'] for p in group)})
    return sorted(sessions, key=lambda row: row['started_at_utc'])


def summarize(metric, rows, pairs, sessions):
    rows = [r for r in rows if r['metric'] == metric]
    pairs = [p for p in pairs if p['metric'] == metric]
    sessions = [s for s in sessions if s['metric'] == metric]
    retained = [p for p in pairs if p['included_in_final']]
    differences = [s['paired_difference_mean'] for s in sessions]
    primary = interval(differences, minimum=6)
    loo = [{'omitted_session': session['session'], 'mean': statistics.mean(differences[:i] + differences[i + 1:])}
           for i, session in enumerate(sessions)] if len(sessions) >= 2 else []
    blocks = [{'sessions': [s['session'] for s in sessions[i:i + 2]],
               'mean_difference': statistics.mean(differences[i:i + 2])}
              for i in range(0, len(sessions) - 1, 2)]
    single_mean = statistics.mean(s['single_mean'] for s in sessions)
    multi_mean = statistics.mean(s['multi_mean'] for s in sessions)
    orders = {variant: descriptives(p['difference_multi_minus_single'] for p in retained if p['first_variant'] == variant)
              for variant in PACKAGES if any(p['first_variant'] == variant for p in retained)}
    return {'metric': metric, 'label': LABELS[metric], 'unit': UNITS[metric],
            'attempts': len(rows), 'warmup_observations': sum(r['warmup'] for r in rows),
            'retained_observations': sum(r['included_in_final'] for r in rows),
            'retained_pairs': len(retained), 'complete_sessions': len(sessions),
            'primary_difference': primary, 'primary_unit': 'equal-weight operational session means',
            'single_session_mean': single_mean, 'multi_session_mean': multi_mean,
            'descriptive_ratio_of_session_means': multi_mean / single_mean,
            'descriptive_relative_difference_percent': (multi_mean / single_mean - 1) * 100,
            'variant_descriptives': {v: descriptives(r['value'] for r in rows if r['variant'] == v and r['included_in_final']) for v in PACKAGES},
            'warmup_descriptives': {v: descriptives(r['value'] for r in rows if r['variant'] == v and r['warmup']) for v in PACKAGES},
            'pair_difference_descriptives': descriptives(p['difference_multi_minus_single'] for p in retained),
            'pointwise_not_simultaneous': True, 'practical_margin': None,
            'diagnostics': {'leave_one_session_out': loo,
                'leave_one_session_out_mean_range': [min(x['mean'] for x in loo), max(x['mean'] for x in loo)] if loo else None,
                'adjacent_session_blocks': blocks,
                'adjacent_session_blocks_sensitivity': interval([b['mean_difference'] for b in blocks], minimum=3),
                'omitted_last_if_odd': sessions[-1]['session'] if len(sessions) % 2 else None,
                'difference_by_first_variant': orders,
                'chronological_session_means': [{'session': s['session'], 'difference': s['paired_difference_mean'],
                    'started_at_utc': s['started_at_utc'], 'source_period': s['source_period']} for s in sessions],
                'incomplete_session_pairs': [], 'new_period_inference': False}}


def independent_check(result, sessions):
    """Separate vectorized formula, plus exact canonical output reconciliation."""
    selected = [s for s in sessions if s['metric'] == result['metric']]
    values = np.array([s['paired_difference_mean'] for s in selected], dtype=float)
    mean = float(np.sum(values) / values.size)
    sd = float(np.sqrt(np.sum((values - mean) ** 2) / (values.size - 1)))
    ci = t.interval(.95, df=values.size - 1, loc=mean, scale=sd / np.sqrt(values.size)) if len(values) >= 6 else None
    close(mean, result['primary_difference']['mean'], 'Independent mean mismatch')
    close(sd, result['primary_difference']['sd'], 'Independent SD mismatch')
    if ci:
        for a, b in zip(ci, result['primary_difference']['ci95']):
            close(float(a), b, 'Independent CI mismatch')
    return {'metric': result['metric'], 'status': 'passed', 'session_count': len(values),
            'independent_mean': mean, 'independent_sd': sd, 'independent_ci95': list(ci) if ci else None,
            'method': 'NumPy sum/squared residuals and scipy.stats.t.interval, separate from canonical statistics/ppf path'}


def read_observations(sources, manifest):
    audit_rows, audit_receipts = {}, {}
    for metric, (directory, digest) in AUDITS.items():
        receipt = sources.json(directory + '/audit.json', digest)
        require(receipt['status'] == 'passed' and not receipt['recollection_required'], 'Audit not eligible')
        require(receipt['attempts'] == EXPECTED[metric][1], 'Audit count mismatch')
        audit_receipts[metric] = receipt
        sources.inventory(directory + '/sources_sha256.json')
        records = sources.csv(directory + '/observations.csv')
        require(len({r['run_id'] for r in records}) == len(records) == EXPECTED[metric][1], 'Audit duplicate/missing rows')
        audit_rows[metric] = {r['run_id']: r for r in records}
    rows, batches, configs, apks = [], {}, {}, []
    for record in manifest['sessions']:
        metric, sid = record['metric'], record['session_id']
        require(record['eligible'] and record['status'] == 'passed', 'Combined session not eligible')
        batch_path = sources.source(record['batch']['path'], record['batch']['sha256'])
        batch = sources.json(batch_path)
        require(sid not in batches and batch['batch_id'] == sid and batch['metric'] == metric and batch['phase'] == 'final', 'Session identity mismatch')
        require(batch['status'] == 'passed' and batch['session_complete'] and not batch.get('cleanup_failure') and not batch.get('failure'), 'Session incomplete')
        config = sources.json(record['configuration']['path'], record['configuration']['sha256'])
        require(config == batch['configuration'] and batch['configuration_sha256'] == record['configuration']['sha256'], 'Configuration mismatch')
        require(config['analysis_versions'] == {'scipy': scipy.__version__, 'numpy': np.__version__}, 'Analysis version differs from freeze')
        require(config['protocol_version'] == batch['protocol_version'] == record['protocol_version'], 'Protocol mismatch')
        require(config['expected_snapshot_sha256'] == batch['snapshot_sha256'], 'Snapshot mismatch')
        require(config['status'] == 'frozen' and config['mode'] == 'release', 'Configuration not frozen release')
        sources.source(record['source_campaign']['path'], record['source_campaign']['sha256'])
        sources.source(config['freeze_manifest'])
        require(len(batch['observations']) == (config['warmup_pairs'] + config['observation_pairs']) * 2, 'Attempt count mismatch')
        canonical_pairs = pair_rows(batch)
        for i, pair in enumerate(canonical_pairs):
            expected_id = ('warmup-' + str(i + 1).zfill(3)) if i < config['warmup_pairs'] else ('final-' + str(i - config['warmup_pairs'] + 1).zfill(3))
            require(pair['pair_id'] == expected_id and pair['warmup'] == (i < config['warmup_pairs']), 'Pair calendar mismatch')
            require(pair['first_variant'] == ('single_package' if i % 2 == 0 else 'multi_package'), 'Alternation mismatch')
        batches[sid], configs[sid] = batch_path, config
        for row in batch['observations']:
            observation_path = batch_path.parent / ('observation-' + row['run_id'] + '.json')
            require(sources.json(observation_path) == row, 'Observation/batch mismatch')
            require(row['valid'] and row['invalid_reasons'] == [] and row['included_in_final'] == (not row['warmup'])
                    and row['primary_session_eligible'] == row['included_in_final'], 'Observation eligibility mismatch')
            base = {'metric': metric, 'session': sid, 'pair_id': row['pair_id'], 'variant': row['variant'],
                    'order_in_pair': row['order_in_pair'], 'warmup': row['warmup'], 'valid': row['valid'],
                    'included_in_final': row['included_in_final'], 'exclusion_reason': 'prespecified_warmup' if row['warmup'] else '',
                    'run_id': row['run_id'], 'pid': row.get('pid'), 'unit': UNITS[metric],
                    'source_period': record['source_period'], 'protocol_version': record['protocol_version'],
                    'started_at_utc': row['started_at_utc'], 'finished_at_utc': row['finished_at_utc'],
                    'batch_path': record['batch']['path'], 'batch_sha256': record['batch']['sha256'],
                    'observation_path': observation_path.relative_to(ROOT).as_posix(), 'observation_sha256': sha(observation_path),
                    'configuration_path': record['configuration']['path'], 'configuration_sha256': record['configuration']['sha256'],
                    'source_campaign_path': record['source_campaign']['path'], 'source_campaign_sha256': record['source_campaign']['sha256'],
                    'snapshot_sha256': batch['snapshot_sha256'], 'apk_sha256': row['apk_sha256'],
                    'raw_value': None, 'raw_unit': None, 'raw_bytes': None, 'raw_path': None, 'raw_sha256': None,
                    'command_path': None, 'command_sha256': None, 'clock_id': row.get('metrics', {}).get('clock_id'),
                    'host_cpu_percent_before': row['host_condition']['cpu_percent'],
                    'battery_temperature_before_c': row.get('environment_before', {}).get('battery_temperature_c'),
                    'battery_temperature_after_c': row.get('environment_after', {}).get('battery_temperature_c')}
            if metric == 'build':
                matches = [p for p in (batch_path.parent / 'commands').glob('*-build-apk.json')
                           if row['command_index_start'] <= int(p.name[:5]) <= row['command_index_end']]
                require(len(matches) == 1, 'Ambiguous build command')
                command_path = matches[0]
                command = sources.json(command_path)
                require(command['exit_code'] == 0 and not command['timed_out'], 'Unsuccessful build')
                raw = command['elapsed_ns']
                base.update(raw_value=raw, raw_unit='ns')
                apk = row['artifact']
                apk_path = sources.source(apk['path'], apk['sha256'])
                require(apk_path.stat().st_size == apk['bytes'] == row['metrics']['bytes'], 'APK bytes mismatch')
                close(apk['bytes'] / 1_000_000, row['metrics']['artifact_mb'], 'APK MB mismatch')
                apks.append({k: base[k] for k in ('session', 'pair_id', 'variant', 'run_id', 'warmup', 'included_in_final')} |
                            {'bytes': apk['bytes'], 'mb': apk['bytes'] / 1_000_000,
                             'path': apk['path'], 'sha256': apk['sha256'], 'abis': apk['abis'], 'mode': apk['mode']})
            else:
                previous = audit_rows[metric].get(row['run_id'])
                require(previous is not None and previous['variant'] == row['variant'], 'Missing audit row')
                require(previous.get('session', previous.get('session_id')) == sid, 'Audit session mismatch')
                raw_path = sources.source(previous['raw_path'], previous['raw_sha256'])
                raw_text = raw_path.read_text(encoding='utf-8')
                command_path = raw_path.with_name(raw_path.name.replace('.stdout.log', '.json'))
                command = sources.json(command_path)
                if metric == 'cold-start':
                    parsed = parse_am_start(raw_text)
                    raw = parsed['total_time_ms']
                    base.update(raw_value=raw, raw_unit='ms')
                elif metric == 'memory':
                    parsed = parse_meminfo(raw_text, row['pid'], PACKAGES[row['variant']])
                    raw = parsed['total_pss_kib']
                    require(raw * 1024 == row['metrics']['total_pss_bytes'], 'PSS bytes mismatch')
                    base.update(raw_value=raw, raw_unit='KiB', raw_bytes=raw * 1024)
                else:
                    events = parse_events(raw_text, row['run_id'], row['pid'], batch['snapshot_sha256'])
                    parsed = validate_navigation(events, row['readiness'], 1)
                    raw = parsed['navigation_latency_us']
                    base.update(raw_value=raw, raw_unit='us')
                for name, val in parsed.items():
                    if name in row['metrics']:
                        require(val == row['metrics'][name], 'Parsed metric mismatch ' + name)
                previous_value = float(previous.get('value', previous.get('navigation_latency_ms')))
                close(converted(metric, raw), previous_value, 'Prior audit value mismatch')
            base['value'] = converted(metric, raw)
            close(base['value'], row['metrics'][FIELDS[metric]], 'Unit conversion differs from collector')
            base['command_path'] = command_path.relative_to(ROOT).as_posix()
            base['command_sha256'] = sha(command_path)
            for stream in ('stdout', 'stderr'):
                sources.source(command_path.parent / command[stream], command[stream + '_sha256'])
            raw_path = command_path.parent / command['stdout']
            base['raw_path'], base['raw_sha256'] = raw_path.relative_to(ROOT).as_posix(), command['stdout_sha256']
            rows.append(base)
    for metric in EXPECTED:
        require(len([x for x in batches if x.startswith(metric + '-')]) == EXPECTED[metric][0], 'Missing scheduled session')
        config = next(c for c in configs.values() if c['metric'] == metric)
        require(set(config['session_ids']) == {sid for sid in batches if sid.startswith(metric + '-')}, 'Calendar incomplete')
    original = next(c for sid, c in configs.items() if sid == 'navigation-v2-s01')
    changed = next(c for sid, c in configs.items() if sid == 'navigation-v2-s04')
    allowed_configuration_change(original, changed)
    for record in manifest['excluded_preparations']:
        excluded = sources.json(record['batch']['path'], record['batch']['sha256'])
        require(not excluded['observations'], 'Excluded preparation has observations')
    return sorted(rows, key=lambda r: r['started_at_utc']), batches, apks, audit_receipts


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n')


def tables(output, name, rows):
    dump(output / (name + '.json'), rows)
    with (output / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in r.items()} for r in rows)


def execute(output):
    require(not output.exists(), 'Output already exists; preserve previous analysis')
    output.mkdir(parents=True)
    sources = Sources()
    started = datetime.now(timezone.utc).isoformat()
    try:
        manifest = sources.json(MANIFEST, MANIFEST_SHA)
        require(manifest['status'] == 'passed' and len(manifest['sessions']) == 40, 'Combined manifest not final')
        sources.inventory(COMBINED + '/sources_sha256.json')
        rows, batches, apks, audit_receipts = read_observations(sources, manifest)
        pairs = make_pairs(rows)
        sessions = make_sessions(pairs)
        require(len(rows) == 432 and len(pairs) == 216 and len(sessions) == 40, 'Final totals mismatch')
        metrics, checks = {}, []
        for metric, (k, attempts, retained) in EXPECTED.items():
            result = summarize(metric, rows, pairs, sessions)
            require((result['complete_sessions'], result['attempts'], result['retained_pairs']) == (k, attempts, retained), 'Metric totals mismatch')
            paths = [p for sid, p in batches.items() if sid.startswith(metric + '-')]
            if metric == 'navigation':
                identities = {sid: {key: sources.json(p)[key] for key in ('code_sha256', 'snapshot_sha256', 'configuration_sha256', 'protocol_version')}
                              for sid, p in batches.items() if sid.startswith('navigation-')}
                canonical = analyze_allowed_conditions(paths, identities)
            else:
                canonical = summarize_batches(paths, metric, 'final')
            prior = sources.json(COMBINED + '/analysis_' + metric + '.json')
            for candidate in (canonical, prior):
                require(result['primary_difference'] == candidate['primary_difference'], 'Canonical primary result changed')
                require(result['descriptive_ratio_of_session_means'] == candidate['descriptive_ratio_of_session_means'], 'Canonical ratio changed')
                require(result['diagnostics']['leave_one_session_out_mean_range'] == candidate['leave_one_session_out_mean_range'], 'Canonical influence changed')
                for name in ('n', 'mean', 'sd', 'ci95'):
                    require(result['diagnostics']['adjacent_session_blocks_sensitivity'][name] == candidate['adjacent_session_blocks_sensitivity'][name], 'Canonical block sensitivity changed')
            checks.append(independent_check(result, sessions) | {'canonical_and_0023_exact_match': True})
            metrics[metric] = result
        apk_summary = {v: {'all_builds': len([a for a in apks if a['variant'] == v]),
                          'retained_builds': len([a for a in apks if a['variant'] == v and a['included_in_final']]),
                          'unique_sizes_bytes': sorted({a['bytes'] for a in apks if a['variant'] == v}),
                          'unique_hashes': len({a['sha256'] for a in apks if a['variant'] == v}),
                          'mb': sorted({a['mb'] for a in apks if a['variant'] == v})} for v in PACKAGES}
        require(all(len(x['unique_sizes_bytes']) == 1 for x in apk_summary.values()), 'Variable APK sizes require descriptive review')
        size_delta = apk_summary['multi_package']['unique_sizes_bytes'][0] - apk_summary['single_package']['unique_sizes_bytes'][0]
        apk_summary.update({'difference_bytes': size_delta, 'difference_mb': size_delta / 1_000_000,
                            'relative_difference_percent': size_delta / apk_summary['single_package']['unique_sizes_bytes'][0] * 100,
                            'inferential_interval': None, 'descriptive_only': True,
                            'note': 'Universal release artifacts; repeated sizes do not imply identical bytes. Composition is a separate diagnostic.'})
        summary = {'status': 'passed', 'plan': '0017', 'input_manifest': {'path': MANIFEST, 'sha256': MANIFEST_SHA},
                   'metrics': metrics, 'apk': apk_summary, 'attempts': 432, 'warmup_observations': 144,
                   'retained_observations': 288, 'retained_pairs': 144, 'complete_sessions': 40,
                   'invalid_observations': [], 'incomplete_sessions': [], 'excluded_preparations': manifest['excluded_preparations'],
                   'navigation_thermal_conditions': audit_receipts['navigation']['thermal_conditions'],
                   'recollection_required': False, 'new_acquisition_performed': False,
                   'limits': ['IC pontuais de 95%, sem cobertura simultânea para quatro métricas.',
                       'Médias de sessão aproximadamente normais e independentes são pressupostos, não resultados comprovados.',
                       'Um host, um aparelho e duas implementações; sem inferência para todos os aplicativos ou aparelhos.',
                       'Alternância determinística não é randomização; sessões e caches podem manter dependência.',
                       'Navegação em dois períodos: três sessões em 2.0.1 e nove em 2.0.2, sem isolamento causal da temperatura.',
                       'Nenhuma margem prática, equivalência, TOST ou não inferioridade; IC contendo zero não prova ausência de custo.',
                       'PSS no instante predefinido não demonstra platô; navegação não mede apresentação física nem conteúdo pronto.']}
        tables(output, 'observations', rows)
        tables(output, 'pairs', pairs)
        tables(output, 'sessions', sessions)
        tables(output, 'apk_observations', apks)
        flat_summary = []
        for metric, result in metrics.items():
            d = result['primary_difference']
            flat_summary.append({'metric': metric, 'label': result['label'], 'unit': result['unit'],
                'sessions': d['n'], 'retained_pairs': result['retained_pairs'],
                'single_mean': result['single_session_mean'], 'multi_mean': result['multi_session_mean'],
                'difference': d['mean'], 'session_difference_sd': d['sd'],
                'ci95_lower': d['ci95'][0], 'ci95_upper': d['ci95'][1],
                'ci95_half_width': (d['ci95'][1] - d['ci95'][0]) / 2,
                'descriptive_ratio': result['descriptive_ratio_of_session_means'],
                'descriptive_relative_difference_percent': result['descriptive_relative_difference_percent']})
        tables(output, 'summary_table', flat_summary)
        dump(output / 'summary.json', summary)
        dump(output / 'independent_checks.json', checks)
        dump(output / 'data_dictionary.json', {
            'value': 'Unrounded numeric primary measurement in unit; retained rows are included_in_final=true.',
            'raw_value': 'Build elapsed_ns; cold start TotalTime in ms; PSS in KiB; navigation integer microseconds.',
            'conversions': {'build': 'elapsed_ns / 1000000000', 'cold-start': 'TotalTime ms unchanged',
                            'memory': 'TOTAL PSS KiB * 1024 / 1000000', 'navigation': 'latency us / 1000', 'APK': 'bytes / 1000000'},
            'raw_bytes': 'PSS integer bytes only; APK bytes are in apk_observations.',
            'difference_multi_minus_single': 'Positive values mean greater measured cost for multiple packages.',
            'primary_difference': 'Equal-weight mean paired difference per complete operational session; 95% pointwise Student t CI.',
            'dispersions': 'Sample SD (n-1); inclusive linear quartiles. Descriptive repetition counts do not become independent CI units.',
            'source_period': 'original or continuation, retained unchanged from combined manifest.',
            'datasets': {'observations': 432, 'pairs_including_warmup': 216, 'sessions': 40, 'apk_observations_including_warmup': 48}})
        lines = ['# Análise final da campanha — 0017', '',
                 'Os 432 registros (144 aquecimentos e 288 observações retidas) produziram 144 pares em 40 sessões completas. '
                 'Os aquecimentos e a preparação interrompida, sem observações, permanecem identificados e fora das estimativas.', '',
                 'Diferença: múltiplos pacotes menos pacote único. Médias com peso igual entre sessões; IC t pontuais de 95%.', '',
                 '| Indicador | Sessões | Pares | Único | Múltiplos | Diferença | IC 95% | Unidade |',
                 '|---|---:|---:|---:|---:|---:|---|---|']
        for row in flat_summary:
            lines.append(f"| {row['label']} | {row['sessions']} | {row['retained_pairs']} | {row['single_mean']:.6f} | {row['multi_mean']:.6f} | {row['difference']:+.6f} | [{row['ci95_lower']:.6f}; {row['ci95_upper']:.6f}] | {row['unit']} |")
        lines.extend(['', f"APK universal: {apk_summary['single_package']['mb'][0]:.6f} MB e {apk_summary['multi_package']['mb'][0]:.6f} MB; diferença exata de {size_delta} bytes ({size_delta / 1_000_000:.6f} MB). Não há IC para cópias de tamanho constante.", '',
                      'Os valores principais, razões e sensibilidades pré-especificadas coincidiram exatamente com o cálculo canônico e a saída preliminar de 0023. A conferência independente por fórmulas vetorizadas também passou.'])
        for metric, result in metrics.items():
            diag = result['diagnostics']; sensitivity = diag['adjacent_session_blocks_sensitivity']
            lines.extend(['', f"## {result['label']}", '',
                f"Faixa ao remover uma sessão por vez: {diag['leave_one_session_out_mean_range']}. A estimativa principal conserva todas as sessões. Agrupamento adjacente em {sensitivity['n']} blocos: média {sensitivity['mean']:.6f}, IC 95% {sensitivity['ci95']}. Nenhuma sessão foi omitida por número ímpar.",
                'Diferenças médias por ordem (diagnóstico descritivo): ' + '; '.join(f"{v}: {s['mean']:+.6f} {result['unit']} ({s['n']} pares)" for v, s in diag['difference_by_first_variant'].items()) + '.'])
        lines.extend(['', '## Limites', '', *['- ' + text for text in summary['limits']], '',
            'Nenhuma lacuna de aquisição foi identificada nas auditorias dos quatro coletores. Intervalos amplos e sinais incertos não motivaram reposição de observações. '
            'A composição e os diagnósticos de APK serão reconciliados no produto específico de 0017 antes do encerramento do plano.', '',
            'Os arquivos JSON/CSV preservam precisão; arredondamento acima é apenas de apresentação. A preparação térmica falhada e as duas condições constam de summary.json.'])
        (output / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
        for name in ('analyze_campaign_0017.py', 'analyze_protocol_v2.py', 'audit_conditions_0023.py', 'benchmark_runtime.py'):
            sources.source(ROOT / 'artifacts/scripts' / name)
        sources.source('docs/benchmarks/protocol_v2_analysis.md')
        dump(output / 'sources_sha256.json', sources.actual)
        dump(output / 'execution.json', {'status': 'passed', 'started_at_utc': started,
            'finished_at_utc': datetime.now(timezone.utc).isoformat(),
            'command': [sys.executable, '-B', str(Path(__file__).resolve()), '--output', str(output)],
            'versions': {'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__},
            'actual_consumed_sources_verified': len(sources.actual),
            'prior_audits_not_rerun': True, 'new_acquisition': False,
            'outputs_sha256': {p.name: sha(p) for p in sorted(output.iterdir()) if p.is_file()}})
        print(json.dumps({'status': 'passed', 'output': str(output), 'sessions': 40, 'attempts': 432, 'retained_pairs': 144, 'sources_verified': len(sources.actual)}))
    except Exception as error:
        dump(output / 'failure.json', {'status': 'failed', 'error': type(error).__name__ + ': ' + str(error),
                                     'new_acquisition': False, 'sources_verified': sources.actual})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    execute(parser.parse_args().output.resolve())


if __name__ == '__main__':
    main()
