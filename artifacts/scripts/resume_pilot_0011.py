"""Retoma somente sessões ainda não medidas, conforme emenda de setup preservada."""
import json
import argparse
import subprocess
import sys
import time

from benchmark_runtime import ROOT, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recovery', default='pilot_setup_recovery.json')
    args = parser.parse_args()
    recovery = json.loads((folder / args.recovery).read_text(encoding='utf-8'))
    path = folder / recovery.get('execution_filename', 'pilot_execution_v2_resume1.json')
    if path.exists():
        raise SystemExit('Recovery execution exists; no silent repetition.')
    state = {'status': 'running', 'started_at_utc': utc_now(), 'sessions': []}
    write_json(path, state)
    for item in recovery['remaining_sessions']:
        metric, batch_id = item['metric'], item['batch_id']
        record = dict(item, idle_started_at_utc=utc_now(), idle_seconds=60)
        state['sessions'].append(record); write_json(path, state)
        print('Idle before ' + batch_id, flush=True); time.sleep(60)
        command = [sys.executable, '-B', 'artifacts/scripts/run_benchmark_protocol.py', '--metric', metric,
                   '--config', f'artifacts/data/refactor/0011/pilot_v2_{metric}.json', '--phase', 'pilot',
                   '--batch-id', batch_id, '--serial', 'XXXXXXXXXXX',
                   '--output-root', 'artifacts/data/refactor/0011/runs',
                   '--prepared-from', 'artifacts/data/refactor/0010/prepared_apps.json']
        record.update(started_at_utc=utc_now(), command=command); write_json(path, state)
        with (folder / (batch_id + '.stdout.log')).open('xb') as out, (folder / (batch_id + '.stderr.log')).open('xb') as err:
            result = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
        record.update(finished_at_utc=utc_now(), exit_code=result.returncode)
        if result.returncode:
            state.update(status='stopped_on_failure', finished_at_utc=utc_now()); write_json(path, state)
            raise SystemExit('Stopped on ' + batch_id + '; evidence preserved.')
        print('Passed ' + batch_id, flush=True); write_json(path, state)
    state.update(status='passed', finished_at_utc=utc_now()); write_json(path, state)


if __name__ == '__main__':
    main()
