"""Executa uma única métrica do calendário final congelado, mediante autorização do plano correspondente."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from benchmark_runtime import ROOT, utc_now, write_json
from collect_benchmark_v2 import checked_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metric', choices=['build', 'cold-start', 'memory', 'navigation'], required=True)
    parser.add_argument('--serial')
    parser.add_argument('--prepared-from', type=Path)
    parser.add_argument('--output-root', type=Path, default=ROOT / 'artifacts/data/benchmark_runs_v2')
    args = parser.parse_args()
    config_path = ROOT / f'docs/benchmarks/protocol_v2/{args.metric}.json'
    config = checked_config(config_path, 'final')
    if args.metric != 'build' and (args.serial != config['expected_device']['serial'] or args.prepared_from is None):
        raise SystemExit('Runtime requires frozen serial and a verified prepared-app manifest from 0012.')
    root = args.output_root.resolve()
    if not root.is_relative_to(ROOT / 'artifacts/data'):
        raise SystemExit('Output must stay under artifacts/data')
    root.mkdir(parents=True, exist_ok=True)
    schedule = root / f'final-{args.metric}-execution.json'
    if schedule.exists() or any((root / 'final' / sid).exists() for sid in config['session_ids']):
        raise SystemExit('Scheduled execution already exists; preserve evidence and review interruption, never silently replace.')
    state = {'phase': 'final', 'metric': args.metric, 'started_at_utc': utc_now(), 'status': 'running', 'sessions': []}
    write_json(schedule, state)
    for session in config['session_ids']:
        record = {'session': session, 'idle_started_at_utc': utc_now(), 'idle_seconds': config['session_idle_seconds']}
        state['sessions'].append(record); write_json(schedule, state)
        print('Repouso antes de ' + session, flush=True)
        time.sleep(config['session_idle_seconds'])
        command = [sys.executable, '-B', str(ROOT / 'artifacts/scripts/run_benchmark_protocol.py'),
                   '--metric', args.metric, '--config', str(config_path), '--phase', 'final',
                   '--batch-id', session, '--output-root', str(root)]
        if args.serial:
            command += ['--serial', args.serial]
        if args.prepared_from:
            command += ['--prepared-from', str(args.prepared_from.resolve())]
        record.update(started_at_utc=utc_now(), command=command); write_json(schedule, state)
        result = subprocess.run(command, cwd=ROOT)
        record.update(finished_at_utc=utc_now(), exit_code=result.returncode)
        # Observações inválidas não são substituídas; o calendário segue as tentativas fixas.
        # Falha de setup/conectividade exige inspeção, sem repetição automática.
        batch_path = root / 'final' / session / 'batch.json'
        batch = json.loads(batch_path.read_text(encoding='utf-8')) if batch_path.exists() else {}
        record['batch_status'] = batch.get('status')
        if result.returncode and batch.get('status') != 'failed_observations':
            state.update(status='interrupted_review_required', finished_at_utc=utc_now())
            write_json(schedule, state)
            raise SystemExit('Technical interruption preserved; document remaining scheduled sessions before resuming.')
        write_json(schedule, state)
    state.update(status='attempts_completed', finished_at_utc=utc_now())
    write_json(schedule, state)


if __name__ == '__main__':
    main()
