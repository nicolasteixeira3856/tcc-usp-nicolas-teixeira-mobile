"""Four small technical validations, outside final calendars; no GUI/power control."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace

from benchmark_runtime import ROOT, utc_now
from benchmark_protocol import exclusive_collection
from session_0012 import atomic_json, CampaignControl, run_batch


def main():
    folder = ROOT / 'artifacts/data/refactor/0012/assisted-preparation/validation-campaign'
    folder.mkdir(parents=True, exist_ok=False)
    state = {'schema_version': 1, 'mode': 'assisted', 'campaign_id': '0012-assisted-validation',
             'owner_pid': os.getpid(), 'status': 'running', 'started_at_utc': utc_now(), 'sessions': []}
    path = folder / 'campaign.json'
    atomic_json(path, state)
    control = CampaignControl(folder, 'validation-coordinator')
    try:
        for metric in ['build', 'cold-start', 'memory', 'navigation']:
            config_path = ROOT / f'artifacts/data/refactor/0012/assisted-preparation/validation-configs/{metric}.json'
            config = json.loads(config_path.read_text(encoding='utf-8'))
            row = {'metric': metric, 'idle_started_at_utc': utc_now(), 'idle_seconds': config['session_idle_seconds']}
            state['sessions'].append(row)
            atomic_json(path, state)
            print(json.dumps({'validation': metric, 'state': 'pre_session_idle'}), flush=True)
            control.sleep(config['session_idle_seconds'])
            row['idle_finished_at_utc'] = utc_now()
            args = SimpleNamespace(metric=metric, config=config_path, phase='validation',
                batch_id='0012-assisted-' + metric, output_root=folder / 'runs', campaign_dir=folder,
                adb=Path.home() / 'AppData/Local/Android/sdk/platform-tools/adb.exe', serial='XXXXXXXXXXX',
                allow_emulator=False, assisted=True, preflight_only=False,
                prepared_from=ROOT / 'artifacts/data/refactor/0012/assisted-preparation/prepared_apps.json')
            with exclusive_collection():
                batch_folder, batch = run_batch(args)
            row.update(batch_path=(batch_folder / 'batch.json').relative_to(ROOT).as_posix(), status=batch['status'])
            atomic_json(path, state)
            if batch['status'] != 'passed' or not batch['session_complete']:
                raise RuntimeError('validation failed: ' + metric)
        state.update(status='completed', finished_at_utc=utc_now())
    except BaseException as error:
        state.update(status='interrupted', failure=repr(error), finished_at_utc=utc_now())
        raise
    finally:
        atomic_json(path, state)
        print(json.dumps({'validation_campaign': state['status']}), flush=True)


if __name__ == '__main__':
    main()
