"""Reproduce the thesis numbers offline from the portable 0022 evidence kit.

No local project imports, Office, Flutter, ADB, network requests, new measurements
or APK binaries. The APK size/composition audit here concerns recorded values;
reopening binaries and full acquisition-validity audits need the main repository.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import statistics as stats
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy
import scipy
from scipy.stats import t

ROOT = Path(__file__).resolve().parents[2]
BASE = 'artifacts/data/refactor/0017/analysis-01'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def descriptives(values):
    values = list(values)
    q1, _, q3 = stats.quantiles(values, n=4, method='inclusive')
    return {'n': len(values), 'mean': stats.mean(values), 'median': stats.median(values),
            'sd': stats.stdev(values), 'min': min(values), 'max': max(values),
            'q1': q1, 'q3': q3, 'iqr': q3-q1}


def interval(values):
    values = list(values)
    n, mean, sd = len(values), stats.mean(values), stats.stdev(values)
    half = float(t.ppf(.975, n-1)) * sd / math.sqrt(n)
    return {'n': n, 'mean': mean, 'sd': sd, 'ci95': [mean-half, mean+half]}


def reproduce(output):
    if output.exists():
        raise FileExistsError(f'Refusing to overwrite {output}')
    output.mkdir(parents=True)
    checks = []
    numeric_comparisons = 0
    consumed = {}

    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def source(rel, expected=None):
        path = (ROOT / rel).resolve()
        require(path.is_relative_to(ROOT), f'Source escaped kit root: {rel}')
        require(path.is_file(), f'Missing source: {rel}')
        name = path.relative_to(ROOT).as_posix()
        if name not in consumed:
            consumed[name] = {'bytes': path.stat().st_size, 'sha256': sha(path)}
        if expected:
            require(consumed[name]['sha256'] == expected, f'SHA mismatch: {name}')
        return path

    def equal(actual, expected, label):
        nonlocal numeric_comparisons
        if isinstance(actual, dict):
            for key, value in actual.items():
                equal(value, expected[key], f'{label}.{key}')
        elif isinstance(actual, list):
            require(len(actual) == len(expected), f'List length: {label}')
            for i, (a, b) in enumerate(zip(actual, expected)):
                equal(a, b, f'{label}[{i}]')
        elif isinstance(actual, (float, int)) and not isinstance(actual, bool):
            require(math.isfinite(float(actual)) and math.isclose(float(actual), float(expected),
                    abs_tol=1e-10, rel_tol=1e-11), f'Numeric mismatch: {label}: {actual} != {expected}')
            numeric_comparisons += 1
        else:
            require(actual == expected, f'Mismatch: {label}: {actual} != {expected}')

    manifest = read_json(source('MANIFEST.json'))
    for rel, item in manifest['files'].items():
        path = source(rel, item['sha256'])
        require(path.stat().st_size == item['bytes'], f'Size mismatch: {rel}')
    checks.append({'name': 'Every packaged payload matches manifest', 'passed': True,
                   'files': len(manifest['files'])})
    require(platform.python_version() == '3.14.5' and numpy.__version__ == '2.5.2'
            and scipy.__version__ == '1.18.1',
            'Use frozen Python 3.14.5, NumPy 2.5.2 and SciPy 1.18.1; no implicit package installation.')

    original = read_csv(source(BASE + '/observations.csv'))
    previous = read_json(source(BASE + '/summary.json'))
    extracted, artifact_sizes = [], []
    for row in original:
        for name in ('batch', 'observation', 'configuration', 'source_campaign', 'raw', 'command'):
            source(row[name+'_path'], row[name+'_sha256'])
        observation = read_json(source(row['observation_path']))
        command = read_json(source(row['command_path']))
        raw_text = source(row['raw_path']).read_text(encoding='utf-8-sig')
        require(command['exit_code'] == 0, f'Unsuccessful primary command: {row["run_id"]}')
        for key in ('metric', 'variant', 'pair_id', 'run_id'):
            require(row[key] == observation[key], f'Observation metadata mismatch: {key}')
        for key in ('warmup', 'valid', 'included_in_final'):
            require((row[key] == 'True') == observation[key], f'Eligibility mismatch: {key}')
        metric = row['metric']
        if metric == 'build':
            raw = int(command['elapsed_ns'])
            value = raw / 1_000_000_000
            artifact_sizes.append({'variant': row['variant'], 'bytes': observation['artifact']['bytes'],
                                   'warmup': observation['warmup'], 'sha256': observation['artifact']['sha256']})
        elif metric == 'cold-start':
            match = re.search(r'^TotalTime:\s*(\d+)\s*$', raw_text, re.MULTILINE)
            require(match is not None, 'Missing TotalTime')
            raw = int(match[1])
            value = raw
        elif metric == 'memory':
            match = re.search(r'TOTAL PSS:\s*(\d+)', raw_text)
            require(match is not None, 'Missing TOTAL PSS')
            raw = int(match[1])
            value = raw * 1024 / 1_000_000
            equal(raw * 1024, row['raw_bytes'], 'memory bytes')
        elif metric == 'navigation':
            events = [json.loads(s.split('TCC_BENCHMARK_EVENT|', 1)[1])
                      for s in raw_text.splitlines() if 'TCC_BENCHMARK_EVENT|' in s]
            events = [e for e in events if e['run_id'] == row['run_id']]
            navigation = [e for e in events if e['event'] == 'navigation_complete']
            require(len(navigation) == 1, 'Ambiguous navigation completion')
            event = navigation[0]
            raw = event['first_frame_monotonic_us']-event['start_monotonic_us']
            equal(raw, event['navigation_latency_us'], 'navigation raw interval')
            require(event['boundary'] == 'details_loading_post_frame_callback', 'Different boundary')
            require(any(e['event'] == 'http_start' and e['path'] == '/products/1'
                        and e['clock_id'] == event['clock_id']
                        and e['monotonic_us'] > event['first_frame_monotonic_us'] for e in events),
                    'Missing HTTP start strictly after navigation interval')
            value = raw / 1000
        else:
            raise ValueError(metric)
        equal(raw, row['raw_value'], 'raw value')
        equal(value, row['value'], 'converted value')
        extracted.append(dict(row, value=value))
    require(len(extracted) == 432, 'Wrong number of observations')
    checks.append({'name': 'All raw values, conversions and eligibility match recorded observations',
                   'passed': True, 'observations': len(extracted)})

    grouped = defaultdict(dict)
    for row in extracted:
        key = (row['metric'], row['session'], row['pair_id'])
        require(row['variant'] not in grouped[key], 'Duplicate pair member')
        grouped[key][row['variant']] = row
    pairs, session_rows, figures, summaries = [], [], [], {}
    for (metric, session, pair), variants in grouped.items():
        require(set(variants) == {'single_package', 'multi_package'}, 'Incomplete pair')
        u, m = variants['single_package'], variants['multi_package']
        require(u['warmup'] == m['warmup'] and u['included_in_final'] == m['included_in_final'],
                'Inconsistent pair inclusion')
        pairs.append({'metric': metric, 'session': session, 'pair_id': pair,
                      'warmup': u['warmup'], 'included_in_final': u['included_in_final'],
                      'single': u['value'], 'multi': m['value'],
                      'difference_multi_minus_single': m['value']-u['value'], 'unit': u['unit'],
                      'first_variant': min(variants.values(), key=lambda r: int(r['order_in_pair']))['variant'],
                      'source_period': u['source_period'], 'protocol_version': u['protocol_version'],
                      'single_run_id': u['run_id'], 'multi_run_id': m['run_id'],
                      'started_at_utc': min(u['started_at_utc'], m['started_at_utc'])})
    pairs.sort(key=lambda p: p['started_at_utc'])
    published_pairs = read_csv(source(BASE + '/pairs.csv'))
    lookup = {(p['metric'], p['session'], p['pair_id']): p for p in published_pairs}
    for pair in pairs:
        equal(pair, lookup[(pair['metric'], pair['session'], pair['pair_id'])], 'published pair')
    require(len(pairs) == 216 and sum(p['included_in_final'] == 'True' for p in pairs) == 144,
            'Wrong pair counts')

    for metric in ('build', 'cold-start', 'memory', 'navigation'):
        all_pairs = [p for p in pairs if p['metric'] == metric]
        kept = [p for p in all_pairs if p['included_in_final'] == 'True']
        sessions = sorted({p['session'] for p in kept})
        session_data = []
        for session in sessions:
            subset = [p for p in kept if p['session'] == session]
            session_data.append({'metric': metric, 'session': session, 'retained_pairs': len(subset),
                                 'single_mean': stats.mean(p['single'] for p in subset),
                                 'multi_mean': stats.mean(p['multi'] for p in subset),
                                 'paired_difference_mean': stats.mean(p['difference_multi_minus_single'] for p in subset),
                                 'unit': subset[0]['unit'], 'source_period': subset[0]['source_period'],
                                 'protocol_version': subset[0]['protocol_version'],
                                 'started_at_utc': min(p['started_at_utc'] for p in subset)})
        session_rows.extend(session_data)
        differences = [p['paired_difference_mean'] for p in session_data]
        single = stats.mean(p['single_mean'] for p in session_data)
        multi = stats.mean(p['multi_mean'] for p in session_data)
        summary = {'attempts': len(all_pairs)*2,
                   'warmup_observations': (len(all_pairs)-len(kept))*2,
                   'retained_observations': len(kept)*2,
                   'retained_pairs': len(kept), 'complete_sessions': len(sessions),
                   'single_session_mean': single, 'multi_session_mean': multi,
                   'primary_difference': interval(differences),
                   'descriptive_ratio_of_session_means': multi/single,
                   'descriptive_relative_difference_percent': 100*(multi/single-1),
                   'variant_descriptives': {v: descriptives(p[field] for p in kept)
                                           for v, field in [('single_package', 'single'), ('multi_package', 'multi')]},
                   'warmup_descriptives': {v: descriptives(p[field] for p in all_pairs if p['warmup'] == 'True')
                                          for v, field in [('single_package', 'single'), ('multi_package', 'multi')]},
                   'pair_difference_descriptives': descriptives(p['difference_multi_minus_single'] for p in kept)}
        left_out = [stats.mean(differences[:i]+differences[i+1:]) for i in range(len(differences))]
        blocks = [stats.mean(differences[i:i+2]) for i in range(0, len(differences), 2)]
        summary['diagnostics'] = {
            'leave_one_session_out_mean_range': [min(left_out), max(left_out)],
            'adjacent_session_blocks_sensitivity': interval(blocks),
            'difference_by_first_variant': {v: descriptives(p['difference_multi_minus_single']
                for p in kept if p['first_variant'] == v) for v in ('single_package', 'multi_package')}}
        equal(summary, previous['metrics'][metric], metric)
        summaries[metric] = summary
        chart_metric = metric.replace('-', '_')
        for i, pair in enumerate(kept, 1):
            for variant in ('single', 'multi'):
                figures.append({'chart_id': chart_metric+'_pairs', 'point_type': variant,
                                'x': i, 'y': pair[variant], 'lower': '', 'upper': '',
                                'session': pair['session'], 'pair_id': pair['pair_id']})
        for i, session in enumerate(session_data, 1):
            figures.append({'chart_id': chart_metric+'_difference', 'point_type': 'session',
                            'x': i, 'y': session['paired_difference_mean'], 'lower': '', 'upper': '',
                            'session': session['session'], 'pair_id': ''})
        ci = summary['primary_difference']['ci95']
        figures.append({'chart_id': chart_metric+'_difference', 'point_type': 'estimate',
                        'x': len(sessions)+2, 'y': summary['primary_difference']['mean'],
                        'lower': ci[0], 'upper': ci[1], 'session': '', 'pair_id': ''})

    published_sessions = read_csv(source(BASE + '/sessions.csv'))
    lookup = {(r['metric'], r['session']): r for r in published_sessions}
    for session in session_rows:
        equal(session, lookup[(session['metric'], session['session'])], 'published session')
    require(len(session_rows) == 40, 'Wrong session count')
    checks.append({'name': 'Pairs, session means, descriptives, primary CIs, ratios and prespecified sensitivities agree',
                   'passed': True, 'pairs_with_warmups': len(pairs), 'sessions': len(session_rows)})

    apk = {}
    for variant in ('single_package', 'multi_package'):
        subset = [r for r in artifact_sizes if r['variant'] == variant]
        unique = sorted({r['bytes'] for r in subset})
        require(len(unique) == 1, 'APK size is not constant within variant')
        apk[variant] = {'all_builds': len(subset), 'retained_builds': sum(not r['warmup'] for r in subset),
                        'unique_sizes_bytes': unique, 'unique_hashes': len({r['sha256'] for r in subset}),
                        'mb': [x/1_000_000 for x in unique]}
    apk['difference_bytes'] = apk['multi_package']['unique_sizes_bytes'][0]-apk['single_package']['unique_sizes_bytes'][0]
    apk['difference_mb'] = apk['difference_bytes']/1_000_000
    apk['relative_difference_percent'] = 100*apk['difference_bytes']/apk['single_package']['unique_sizes_bytes'][0]
    equal(apk, previous['apk'], 'recorded APK values')
    composition = read_csv(source('artifacts/data/refactor/0017/apk-01/runtime_composition.csv'))
    for variant in ('single', 'multi'):
        total = sum(int(r[variant+'_compressed_bytes']) for r in composition)
        equal(total, apk[variant+'_package']['unique_sizes_bytes'][0], 'recorded APK composition sum')
    for i, variant in enumerate(('single_package', 'multi_package'), 1):
        figures.append({'chart_id': 'apk_size', 'point_type': variant, 'x': i,
                        'y': apk[variant]['mb'][0], 'lower': '', 'upper': '', 'session': '', 'pair_id': ''})
    for i, row in enumerate(composition, 1):
        equal(int(row['multi_compressed_bytes'])-int(row['single_compressed_bytes']),
              row['delta_compressed_bytes'], 'recorded component delta')
        figures.append({'chart_id': 'apk_composition_detailed_delta', 'point_type': row['category'], 'x': i,
                        'y': int(row['delta_compressed_bytes'])/1_000_000,
                        'lower': '', 'upper': '', 'session': '', 'pair_id': ''})
    categories = {row['category']: row for row in composition}
    apk_groups = [
        ('Motor Flutter', {'flutter_engine'}),
        ('Código Dart AOT', {'dart_aot'}),
        ('Assets', {'flutter_assets', 'other_assets'}),
        ('Demais componentes', set(categories)-{'flutter_engine', 'dart_aot', 'flutter_assets', 'other_assets'})]
    for i, (label, members) in enumerate(apk_groups, 1):
        for variant in ('single', 'multi'):
            value = sum(int(categories[c][variant+'_compressed_bytes']) for c in members)/1_000_000
            figures.append({'chart_id': 'apk_composition', 'point_type': variant+' / '+label,
                            'x': i, 'y': value, 'lower': '', 'upper': '', 'session': '', 'pair_id': ''})
    checks.append({'name': 'Recorded APK sizes and components reproduce published values; binaries intentionally omitted',
                   'passed': True, 'binary_hashes_reverified': False})

    # Inspect only cached cell values in the already validated XLSX package.
    # This neither recalculates Excel nor verifies native graphical editability.
    workbook = source('artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx')
    chart_map = read_json(source('artifacts/data/refactor/0017/workbook-01/chart_map.json'))
    sns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    rns = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
    pns = '{http://schemas.openxmlformats.org/package/2006/relationships}Relationship'
    with zipfile.ZipFile(workbook) as archive:
        shared = ET.fromstring(archive.read('xl/sharedStrings.xml'))
        strings = [''.join(t.text or '' for t in si.findall('.//s:t', sns)) for si in shared]
        relationships = {r.get('Id'): r.get('Target') for r in
                         ET.fromstring(archive.read('xl/_rels/workbook.xml.rels')).findall(pns)}
        worksheets = {}
        for sheet in ET.fromstring(archive.read('xl/workbook.xml')).find('s:sheets', sns):
            target = relationships[sheet.get(rns)]
            part = target.lstrip('/') if target.startswith('/') else 'xl/'+target
            cells = {}
            for cell in ET.fromstring(archive.read(part)).findall('.//s:c', sns):
                v = cell.find('s:v', sns)
                if v is not None:
                    kind = cell.get('t', 'n')
                    if kind == 's':
                        value = strings[int(v.text)]
                    elif kind in ('n', 'b'):
                        value = float(v.text)
                    else:
                        value = v.text
                    cells[cell.get('r')] = value
            worksheets[sheet.get('name')] = cells
    checked_charts = []
    for chart in chart_map:
        cells = worksheets[chart['sheet']]
        if chart['kind'] == 'pairs':
            metric = chart['metric'].replace('_', '-')
            kept = [p for p in pairs if p['metric'] == metric and p['included_in_final'] == 'True']
            header_row = int(re.search(r'![A-Z]+(\d+):', chart['data_range'])[1])
            for i, pair in enumerate(kept, header_row+1):
                equal(pair['single'], cells[f'N{i}'], chart['id']+' single cached cell')
                equal(pair['multi'], cells[f'O{i}'], chart['id']+' multi cached cell')
        elif chart['kind'] == 'difference':
            metric = chart['metric'].replace('_', '-')
            first_row = int(re.search(r'![A-Z]+(\d+):', chart['session_range'])[1])
            subset = [r for r in session_rows if r['metric'] == metric]
            for i, session in enumerate(subset, first_row):
                equal(session['paired_difference_mean'], cells[f'R{i}'], chart['id']+' session cached cell')
            estimate = summaries[metric]['primary_difference']
            equal(estimate['mean'], cells[chart['estimate_cell'].split('!')[1]], chart['id']+' estimate cache')
            equal(estimate['mean']-estimate['ci95'][0], cells[chart['error_minus'].split('!')[1]], chart['id']+' error minus cache')
            equal(estimate['ci95'][1]-estimate['mean'], cells[chart['error_plus'].split('!')[1]], chart['id']+' error plus cache')
        elif chart['kind'] == 'size':
            equal(apk['single_package']['mb'][0], cells['D6'], 'APK size single cache')
            equal(apk['multi_package']['mb'][0], cells['D7'], 'APK size multi cache')
        elif chart['kind'] == 'composition':
            for i, (label, members) in enumerate(apk_groups, 6):
                require(label == cells[f'M{i}'], 'APK grouped label mismatch')
                for variant, column in [('single', 'N'), ('multi', 'O')]:
                    value = sum(int(categories[c][variant+'_compressed_bytes']) for c in members)/1_000_000
                    equal(value, cells[f'{column}{i}'], 'APK grouped composition cache')
        else:
            raise ValueError('Unrecognized chart kind: '+chart['kind'])
        checked_charts.append(chart['id'])
    require(len(checked_charts) == 10, 'Expected ten published charts')
    checks.append({'name': 'Recomputed values agree with the cached XLSX inputs of all ten published charts',
                   'passed': True, 'chart_ids': checked_charts,
                   'scope': 'Cell caches only; no Office recalculation, graphic rendering or editability assertion.'})

    for filename, data in [('pairs_recomputed.csv', pairs), ('sessions_recomputed.csv', session_rows),
                           ('figures_numerical.csv', figures)]:
        with (output/filename).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (output/'summary_recomputed.json').write_text(json.dumps({'metrics': summaries, 'apk': apk},
            ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    report = {'status': 'passed', 'plan': '0022', 'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'python': platform.python_version(), 'numpy': numpy.__version__, 'scipy': scipy.__version__,
              'root': str(ROOT), 'command': sys.argv, 'checks': checks,
              'numeric_comparisons': numeric_comparisons, 'consumed_files': len(consumed),
              'manifest_sha256': sha(ROOT/'MANIFEST.json'),
              'source_manifest_coverage': 'all packaged payload; excludes its own self-reference',
              'outputs': {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size}
                          for p in output.iterdir() if p.is_file()},
              'limitations': ['No new measurements or full acquisition-validity audit.',
                             'APK size/composition reproduced from original receipts and audited inventories, without binary reopening.',
                             'Numeric chart data only; no Office, visual chart/layout validation or PDF generation.',
                             'No equivalence, noninferiority or new practical margins inferred.']}
    (output/'reproduction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'status': 'passed', 'numeric_comparisons': numeric_comparisons,
                      'packaged_payload_files': len(manifest['files']), 'output': str(output)}, ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'reproduction-output')
    args = parser.parse_args()
    reproduce(args.output.resolve())
