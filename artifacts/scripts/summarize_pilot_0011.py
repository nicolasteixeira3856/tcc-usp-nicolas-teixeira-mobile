"""Audita os lotes piloto registrados e produz o dimensionamento, sem coletar dados."""
import json
from pathlib import Path
import statistics

import scipy

from analyze_protocol_v2 import FIELDS, sample_size, summarize_batches
from benchmark_runtime import ROOT, experiment_hashes, sha_file, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    output = folder / 'pilot_validation.json'
    if output.exists():
        raise SystemExit('Pilot validation already exists; preserve it.')
    design = json.loads((folder / 'pilot_design_v2.json').read_text(encoding='utf-8'))
    execution = json.loads((folder / design['execution_filename']).read_text(encoding='utf-8'))
    recovery = json.loads((folder / 'pilot_setup_recovery.json').read_text(encoding='utf-8'))
    resumed = json.loads((folder / 'pilot_execution_v2_resume1.json').read_text(encoding='utf-8'))
    resumed2 = json.loads((folder / 'pilot_execution_v2_resume2.json').read_text(encoding='utf-8'))
    if execution['status'] != 'stopped_on_failure' or resumed['status'] != 'stopped_on_failure' or resumed2['status'] != 'passed':
        raise ValueError('Registered execution/recovery incomplete')
    completed = [s for run in [execution, resumed, resumed2] for s in run['sessions'] if s.get('exit_code') == 0]
    if len(completed) != 12 or any(s['exit_code'] != 0 for s in completed):
        raise ValueError('Registered complete sessions missing')
    failed = json.loads((ROOT / recovery['failed_setup_path']).read_text(encoding='utf-8'))
    if failed['observations']:
        raise ValueError('Setup recovery must not replace measured observations')
    recovery2 = json.loads((folder / 'pilot_setup_recovery_2.json').read_text(encoding='utf-8'))
    if json.loads((ROOT / recovery2['failed_setup_path']).read_text(encoding='utf-8'))['observations']:
        raise ValueError('Second recovery replaced observations')
    initial = json.loads((folder / 'pilot_code_v2_receipt.json').read_text(encoding='utf-8'))['code_sha256']
    if initial != experiment_hashes():
        raise ValueError('Collector/application bytes changed after pilot registration')
    analyses, manifests, memory_changes, apk_values = {}, {}, [], {}
    for metric in FIELDS:
        paths = [folder / f'runs/pilot/{s["batch_id"]}/batch.json' for s in completed if s['metric'] == metric]
        result = summarize_batches(paths, metric, 'pilot')
        result.update(scipy_version=scipy.__version__, sample_size=sample_size(result, design))
        analyses[metric] = result
        write_json(folder / f'analysis_{metric}.json', result)
        for path in paths:
            batch = json.loads(path.read_text(encoding='utf-8'))
            if (batch['status'] != 'passed' or not batch['session_complete'] or batch['code_sha256'] != initial
                    or metric != 'build' and not batch['physical_android_validated']):
                raise ValueError('Invalid or nonphysical pilot session')
            expected = 2 * sum(design['metrics'][metric].values())
            if len(batch['observations']) != expected or any(r['included_in_final'] for r in batch['observations']):
                raise ValueError('Wrong attempt count or final inclusion')
            # Todas as saídas de comando são preservadas e conferidas por hash.
            commands = path.parent / 'commands'
            for command_path in commands.glob('*.json'):
                command = json.loads(command_path.read_text(encoding='utf-8'))
                if 'stdout_sha256' not in command:
                    continue  # amostras de CPU têm seu próprio formato, sem comando externo.
                for channel in ['stdout', 'stderr']:
                    if sha_file(commands / command[channel]) != command[channel + '_sha256']:
                        raise ValueError('Raw command output changed')
            for row in batch['observations']:
                individual = json.loads((path.parent / f'observation-{row["run_id"]}.json').read_text(encoding='utf-8'))
                if individual != row:
                    raise ValueError('Observation copy differs from batch')
                if metric == 'memory':
                    before = row['metrics']['total_pss_mb']; after = row['memory_later_diagnostic']['metrics']['total_pss_mb']
                    memory_changes.append({'session': batch['batch_id'], 'run_id': row['run_id'],
                                           'variant': row['variant'], 'warmup': row['warmup'],
                                           'at_10s_mb': before, 'later_mb': after, 'change_mb': after - before})
                if metric == 'build':
                    apk_values.setdefault(row['variant'], []).append({'bytes': row['metrics']['bytes'], 'sha256': row['apk_sha256']})
            manifests[path.relative_to(ROOT).as_posix()] = sha_file(path)
    write_json(folder / 'memory_stability_diagnostic.json', memory_changes)
    write_json(folder / 'apk_pilot_stability.json', {key: {'observations': len(values),
               'distinct_bytes': sorted({v['bytes'] for v in values}), 'distinct_sha256': sorted({v['sha256'] for v in values})}
               for key, values in apk_values.items()})
    validation = {'status': 'passed', 'phase': 'pilot', 'created_at_utc': utc_now(),
                  'physical_android_validated': True, 'code_sha256': initial,
                  'snapshot_sha256': json.loads((folder / 'pilot_v2_memory.json').read_text())['expected_snapshot_sha256'],
                  'registered_design_path': (folder / 'pilot_design_v2.json').relative_to(ROOT).as_posix(),
                  'registered_design_sha256': sha_file(folder / 'pilot_design_v2.json'),
                  'pilot_batches_sha256': manifests, 'valid_sessions': 12, 'attempts': 126,
                  'retained_pilot_pairs': 42, 'warmup_observations': 42, 'included_in_final': 0,
                  'calibration_excluded': 'artifacts/data/refactor/0011/runs/pilot/build-pilot-s01/batch.json',
                  'setup_recovery': 'artifacts/data/refactor/0011/pilot_setup_recovery.json',
                  'setup_recovery_2': 'artifacts/data/refactor/0011/pilot_setup_recovery_2.json',
                  'analyses_sha256': {f'analysis_{m}.json': sha_file(folder / f'analysis_{m}.json') for m in FIELDS},
                  'sample_sizes': {m: a['sample_size'] for m, a in analyses.items()}}
    write_json(output, validation)
    print(json.dumps({'status': 'passed', 'sessions_by_metric': {m: a['sample_size']['chosen']['sessions'] for m, a in analyses.items()}}, indent=2))


if __name__ == '__main__':
    main()
