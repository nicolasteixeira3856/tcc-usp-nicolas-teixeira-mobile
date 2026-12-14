"""Prepare assisted campaign inputs before any final data, preserving 0011."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

from benchmark_runtime import ROOT, CommandRunner, experiment_hashes, sha_file, write_json
from collect_benchmark_v2 import Android, device_metadata, require_usable_display
from benchmark_protocol import require_device_configuration, device_condition, host_condition


def main():
    folder = ROOT / 'artifacts/data/refactor/0012/assisted-preparation'
    output = folder / 'environment'
    output.mkdir(parents=True, exist_ok=False)
    frozen_path = ROOT / 'artifacts/data/refactor/0011/frozen_manifest.json'
    frozen = json.loads(frozen_path.read_text(encoding='utf-8'))
    if sha_file(frozen_path) != '357a0ffec311293ae0bfccd30665518025bcf4344f3eb951d81596296b4e27a6':
        raise ValueError('original freeze changed')
    for name, digest in {**frozen['code_sha256'], **frozen['files_sha256']}.items():
        if sha_file(ROOT / name) != digest:
            raise ValueError('original frozen file changed: ' + name)
    if frozen['code_sha256'] != experiment_hashes():
        raise ValueError('experiment changed')
    runner = CommandRunner(output / 'commands')
    adb = Path.home() / 'AppData/Local/Android/sdk/platform-tools/adb.exe'
    android = Android(adb, 'XXXXXXXXXXX', runner)
    metadata = device_metadata(android, False)
    values = {}
    for name in ['screen_brightness', 'screen_brightness_mode', 'font_scale', 'peak_refresh_rate', 'min_refresh_rate']:
        values[name] = android.call('shell', 'settings', 'get', 'system', name, label='assisted-' + name)[1].strip()
    if values['screen_brightness_mode'] != '0' or not 1 <= int(values['screen_brightness']) <= 255:
        raise ValueError('manual brightness with documented internal range required')
    base = json.loads((ROOT / 'docs/benchmarks/protocol_v2/navigation.json').read_text(encoding='utf-8'))
    permitted = dict(base['expected_device']['settings_system'])
    permitted['screen_brightness'] = values['screen_brightness']
    if values != permitted:
        raise ValueError('other settings changed: ' + json.dumps(values))
    base['expected_device']['settings_system'] = values
    require_device_configuration(android, metadata, base)
    require_usable_display(android)
    condition = device_condition(android, base, 'assisted-preflight')
    host = host_condition(base, runner, 'assisted-preflight')
    command = "ps -A -o PID,NAME,ARGS | grep -E '^ *PID +NAME +ARGS|[c]om[.]android[.]tools[.]screensharing[.]Main'"
    record, stream, _ = android.call('shell', command, label='assisted-mirroring')
    if len(stream.strip().splitlines()) != 1 or 'PID' not in stream:
        raise ValueError('mirroring must be closed before campaign')
    stay = android.call('shell', 'settings', 'get', 'global', 'stay_on_while_plugged_in', label='assisted-stay-awake-read-only')[1].strip()
    receipt = {'created_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'passed',
               'mode': 'assisted', 'device': metadata, 'settings_system': values,
               'pilot_screen_brightness_internal': '136', 'final_screen_brightness_internal': values['screen_brightness'],
               'brightness_is_not_ui_percent': True, 'brightness_source': 'https://developer.android.com/reference/android/provider/Settings.System#SCREEN_BRIGHTNESS',
               'settings_changed_by_agent': False, 'stay_on_while_plugged_in': stay,
               'device_condition': condition, 'host_condition': host,
               'mirroring': {'present': False, 'stdout': record['stdout']},
               'frozen_files_verified': len({**frozen['code_sha256'], **frozen['files_sha256']}),
               'frozen_manifest_sha256': sha_file(frozen_path), 'final_observations': 0}
    write_json(output / 'receipt.json', receipt)
    config_dir = ROOT / 'docs/benchmarks/protocol_v2_1'
    config_dir.mkdir(exist_ok=False)
    (config_dir / '.gitattributes').write_text('*.json text eol=lf\n', encoding='utf-8', newline='\n')
    validation_dir = folder / 'validation-configs'
    validation_dir.mkdir()
    for metric in ['build', 'cold-start', 'memory', 'navigation']:
        config = json.loads((ROOT / f'docs/benchmarks/protocol_v2/{metric}.json').read_text(encoding='utf-8'))
        config.update(protocol_version='2.0.1', status='prepared_not_frozen',
            purpose='Campanha assistida de 0012; emenda operacional anterior aos dados finais.',
            freeze_manifest='artifacts/data/refactor/0012/assisted-preparation/frozen_manifest.json')
        config['expected_device']['settings_system'] = values
        config['assisted_execution'] = {'human_handles_screen_and_installation_prompts': True, 'pc_awake_guard': False, 'agent_gui_control': False,
            'stop_after_first_invalid_observation': True, 'session_command_poll_seconds': 0.25, 'install_timeout_seconds': 120,
            'pre_session_idle_seconds': config['session_idle_seconds'], 'post_install_extra_idle_seconds': 0}
        write_json(config_dir / (metric + '.json'), config)
        validation = dict(config)
        validation.update(status='validation_only', warmup_pairs=1, observation_pairs=1,
            purpose='Validação dirigida do executor assistido; fora da amostra final.')
        write_json(validation_dir / (metric + '.json'), validation)
    apps_path = ROOT / 'artifacts/data/refactor/0011/frozen_apps.json'
    apps = json.loads(apps_path.read_text(encoding='utf-8'))
    for app in apps['apps'].values():
        if sha_file(ROOT / app['path']) != app['sha256']:
            raise ValueError('frozen APK changed')
    apps['distribution_0012'] = {'source_manifest': apps_path.relative_to(ROOT).as_posix(), 'source_sha256': sha_file(apps_path),
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'note': 'Same frozen local files from 0010/0011, no rebuild or replacement.'}
    write_json(folder / 'prepared_apps.json', apps)
    print(json.dumps({'status': 'prepared_not_frozen', 'brightness_internal': values['screen_brightness'], 'settings_changed': False,
                      'device_condition': condition, 'frozen_files_verified': receipt['frozen_files_verified'], 'final_observations': 0}))


if __name__ == '__main__':
    main()
