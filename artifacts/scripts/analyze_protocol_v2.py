"""Estimação pré-especificada: diferenças pareadas agregadas por sessão operacional.

Piloto não entra na análise final. SciPy calcula quantis; nenhuma margem/teste de equivalência.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics

import scipy
import numpy
from scipy.stats import chi2, t

from benchmark_runtime import ROOT, sha_file, write_json

FIELDS = {'build': 'build_seconds', 'cold-start': 'total_time_ms',
          'memory': 'total_pss_mb', 'navigation': 'navigation_latency_ms'}


def interval(values, minimum=2):
    if not values:
        return {'n': 0, 'mean': None, 'sd': None, 'ci95': None}
    n = len(values); mean = statistics.mean(values)
    sd = statistics.stdev(values) if n >= 2 else None
    half = float(t.ppf(.975, n - 1)) * sd / math.sqrt(n) if n >= minimum else None
    return {'n': n, 'mean': mean, 'sd': sd,
            'ci95': [mean - half, mean + half] if half is not None else None}


def pair_rows(batch, allow_incomplete=False):
    groups = defaultdict(dict)
    for row in batch['observations']:
        if row['phase'] != batch['phase'] or row['batch_id'] != batch['batch_id']:
            raise ValueError('Mixed phase/session identity')
        group = groups[row['pair_id']]
        if row['variant'] in group:
            raise ValueError('Duplicate variant in pair')
        group[row['variant']] = row
    pairs = []
    for pair_id, group in groups.items():
        if set(group) != {'single_package', 'multi_package'}:
            if allow_incomplete and set(group) < {'single_package', 'multi_package'}:
                continue
            raise ValueError('Missing counterpart')
        single, multi = group['single_package'], group['multi_package']
        if single['warmup'] != multi['warmup'] or {single['order_in_pair'], multi['order_in_pair']} != {1, 2}:
            raise ValueError('Inconsistent pair warmup/order')
        if not single['valid'] or not multi['valid']:
            continue
        field = FIELDS[batch['metric']]
        values = [single['metrics'][field], multi['metrics'][field]]
        if any(not math.isfinite(v) for v in values):
            raise ValueError('Nonfinite value')
        pairs.append({'pair_id': pair_id, 'warmup': single['warmup'],
                      'single': values[0], 'multi': values[1], 'difference': values[1] - values[0],
                      'first_variant': 'single_package' if single['order_in_pair'] == 1 else 'multi_package'})
    return pairs


def summarize_batches(paths, metric, phase):
    sessions, all_pairs, invalid, session_statuses = [], [], [], []
    identities, hashes = set(), None
    sources = {}
    paths = sorted(paths, key=lambda p: json.loads(p.read_text(encoding='utf-8'))['started_at_utc'])
    for path in paths:
        batch = json.loads(path.read_text(encoding='utf-8'))
        if batch['phase'] != phase or batch['metric'] != metric:
            raise ValueError('Wrong phase or metric')
        if batch['batch_id'] in identities:
            raise ValueError('Duplicate session')
        identities.add(batch['batch_id'])
        sources[path.relative_to(ROOT).as_posix()] = sha_file(path)
        identity = (batch['code_sha256'], batch['snapshot_sha256'], batch['configuration_sha256'])
        if hashes is not None and identity != hashes:
            raise ValueError('Mixed code/snapshot/configuration')
        hashes = identity
        complete = batch.get('session_complete') and batch['status'] == 'passed'
        pairs = pair_rows(batch, allow_incomplete=not complete)
        counts = defaultdict(set)
        for row in batch['observations']:
            counts[row['pair_id']].add(row['variant'])
        session_statuses.append({'session': batch['batch_id'], 'status': batch['status'],
                                 'observations': len(batch['observations']), 'complete': bool(complete),
                                 'failure': batch.get('failure'), 'cleanup_failure': batch.get('cleanup_failure'),
                                 'unpaired_ids': [key for key, variants in counts.items()
                                                  if variants != {'single_package', 'multi_package'}]})
        for pair in pairs:
            all_pairs.append(dict(pair, session=batch['batch_id']))
        invalid += [{'session': batch['batch_id'], 'run_id': r['run_id'], 'reasons': r['invalid_reasons']}
                    for r in batch['observations'] if not r['valid']]
        if not complete:
            continue
        retained = [p for p in pairs if not p['warmup']]
        if len(retained) != batch['configuration']['observation_pairs']:
            raise ValueError('Incomplete session marked complete')
        if phase == 'final' and any(r['included_in_final'] != (not r['warmup']) for r in batch['observations']):
            raise ValueError('Wrong final eligibility')
        if phase != 'final' and any(r['included_in_final'] for r in batch['observations']):
            raise ValueError('Pilot promoted to final')
        sessions.append({'session': batch['batch_id'], 'pairs': len(retained),
                         **{k: statistics.mean(p[k] for p in retained) for k in ['single', 'multi', 'difference']}})
    differences = [s['difference'] for s in sessions]
    result = {'metric': metric, 'field': FIELDS[metric], 'phase': phase, 'sources_sha256': sources,
              'sessions': sessions, 'pairs_including_warmup': all_pairs, 'invalid_observations': invalid,
              'session_statuses': session_statuses,
              'primary_difference': interval(differences, minimum=6 if phase == 'final' else 2),
              'inference_condition': 'Conditional independent approximately normal session means; one host/device, no population-of-devices claim.',
              'pointwise_not_simultaneous': True, 'practical_margin': None}
    if len(sessions) >= 2:
        # Diagnósticos prespecificados; não excluem dados nem corrigem o efeito principal.
        result['leave_one_session_out_mean_range'] = [min(statistics.mean(differences[:i] + differences[i+1:]) for i in range(len(differences))),
                                                      max(statistics.mean(differences[:i] + differences[i+1:]) for i in range(len(differences)))]
        blocks = [statistics.mean(differences[i:i+2]) for i in range(0, len(differences) - 1, 2)]
        result['adjacent_session_blocks_sensitivity'] = {'blocks': blocks, 'omitted_last_if_odd': len(differences) % 2 == 1,
                                                         **interval(blocks, minimum=3)}
        smean = statistics.mean(s['single'] for s in sessions)
        mmean = statistics.mean(s['multi'] for s in sessions)
        result['descriptive_ratio_of_session_means'] = mmean / smean
    return result


def sample_size(result, design):
    values = [s['difference'] for s in result['sessions']]
    if len(values) != design['sessions'] or len(values) < 3:
        raise ValueError('Registered pilot sessions not complete')
    sd = statistics.stdev(values); df = len(values) - 1
    upper80 = sd * math.sqrt(df / float(chi2.ppf(.2, df)))
    upper95 = sd * math.sqrt(df / float(chi2.ppf(.05, df)))
    h = design['precision_targets'][result['field']]
    grid = []
    for n in range(design['final_sessions_min'], design['final_sessions_max'] + 1):
        factor = float(t.ppf(.975, n - 1)) / math.sqrt(n)
        grid.append({'sessions': n, 'half_width_nominal': factor * sd,
                     'half_width_upper80': factor * upper80, 'half_width_upper95': factor * upper95})
    chosen = next((row for row in grid if row['half_width_upper80'] <= h), grid[-1])
    return {'heuristic_precision_target': h, 'session_sd': sd, 'session_sd_upper80': upper80,
            'session_sd_upper95': upper95, 'grid': grid, 'chosen': chosen,
            'target_met_in_planning': chosen['half_width_upper80'] <= h,
            'basis': 'Preregistered precision rule with resource cap; not based on signed pilot effect.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=['pilot', 'final'], required=True)
    parser.add_argument('--metric', choices=list(FIELDS), required=True)
    parser.add_argument('--batches', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--pilot-design', type=Path)
    parser.add_argument('--config', type=Path, help='Configuração congelada obrigatória para final.')
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Output already exists; preserve earlier analysis.')
    if args.phase == 'final':
        from collect_benchmark_v2 import checked_config
        if args.config is None:
            raise SystemExit('Frozen configuration required for final analysis')
        config = checked_config(args.config, 'final')
        if config.get('analysis_versions') != {'scipy': scipy.__version__, 'numpy': numpy.__version__}:
            raise SystemExit('Analysis library versions differ from freeze')
        batches = [json.loads(p.read_text(encoding='utf-8')) for p in args.batches]
        if (config['metric'] != args.metric or sorted(b['batch_id'] for b in batches) != sorted(config['session_ids'])
                or any(b['configuration_sha256'] != sha_file(args.config) for b in batches)):
            raise SystemExit('All and only scheduled sessions with frozen configuration are required')
    result = summarize_batches([p.resolve() for p in args.batches], args.metric, args.phase)
    result['scipy_version'] = scipy.__version__
    if args.phase == 'pilot':
        if args.pilot_design is None:
            raise SystemExit('Pilot design required')
        result['sample_size'] = sample_size(result, json.loads(args.pilot_design.read_text(encoding='utf-8')))
    write_json(args.output, result)


if __name__ == '__main__':
    main()
