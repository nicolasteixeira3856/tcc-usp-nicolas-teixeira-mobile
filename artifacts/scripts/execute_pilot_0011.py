"""Executa somente o calendário piloto registrado em 0011, sem repetição de lotes."""
import json
import argparse
from pathlib import Path
import subprocess
import sys
import time

from benchmark_runtime import ROOT, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design', type=Path, required=True)
    args = parser.parse_args()
    design = json.loads(args.design.read_text(encoding='utf-8'))
    schedule = folder / design['execution_filename']
    if schedule.exists():
        raise SystemExit('Execution already exists; inspect it instead of silently repeating.')
    state = {'started_at_utc': utc_now(), 'status': 'running', 'sessions': []}
    write_json(schedule, state)
    for metric in ['build', 'cold-start', 'memory', 'navigation']:
        for index in range(1, design['sessions'] + 1):
            batch_id = f'{metric}-{design["id_prefix"]}-s{index:02d}'
            record = {'batch_id': batch_id, 'metric': metric, 'idle_started_at_utc': utc_now(),
                      'idle_seconds': design['session_idle_seconds']}
            state['sessions'].append(record); write_json(schedule, state)
            print('Idle before ' + batch_id, flush=True)
            time.sleep(design['session_idle_seconds'])
            command = [sys.executable, '-B', 'artifacts/scripts/run_benchmark_protocol.py',
                       '--metric', metric, '--config', f'artifacts/data/refactor/0011/{design["config_prefix"]}{metric}.json',
                       '--phase', 'pilot', '--batch-id', batch_id, '--serial', design['serial'],
                       '--output-root', 'artifacts/data/refactor/0011/runs']
            if metric != 'build':
                command += ['--prepared-from', 'artifacts/data/refactor/0010/prepared_apps.json']
            record.update(started_at_utc=utc_now(), command=command)
            write_json(schedule, state)
            with (folder / (batch_id + '.stdout.log')).open('xb') as out, (folder / (batch_id + '.stderr.log')).open('xb') as err:
                result = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
            record.update(finished_at_utc=utc_now(), exit_code=result.returncode)
            if result.returncode:
                state.update(status='stopped_on_failure', finished_at_utc=utc_now())
                write_json(schedule, state)
                raise SystemExit('Stopped on ' + batch_id + '; inspect preserved raw evidence.')
            print('Passed ' + batch_id, flush=True)
            write_json(schedule, state)
    state.update(status='passed', finished_at_utc=utc_now())
    write_json(schedule, state)


if __name__ == '__main__':
    main()
