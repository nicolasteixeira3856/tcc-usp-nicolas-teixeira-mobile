"""Controles do protocolo 2.0.0: ambiente, exclusividade, congelamento e sessão."""

from contextlib import contextmanager
import ctypes
import json
import math
import os
from pathlib import Path
import re
import time
import zipfile

from benchmark_runtime import ROOT, InvalidObservation, experiment_hashes, sha_file, utc_now, write_json


@contextmanager
def exclusive_collection():
    path = ROOT / 'artifacts/data/.benchmark-v2.lock'
    try:
        stream = path.open('x', encoding='utf-8')
    except FileExistsError as error:
        raise InvalidObservation('collection_lock_exists_review_owner_before_removing') from error
    try:
        with stream:
            json.dump({'host_pid': os.getpid(), 'created_at_utc': utc_now()}, stream)
        yield
    finally:
        path.unlink()


def verify_final_receipt(config_path, config):
    relative = config.get('freeze_manifest')
    if not relative:
        raise InvalidObservation('final_requires_freeze_manifest')
    path = ROOT / relative
    receipt = json.loads(path.read_text(encoding='utf-8'))
    if receipt.get('status') != 'frozen' or receipt.get('protocol_version') != config['protocol_version']:
        raise InvalidObservation('invalid_freeze_receipt')
    files = receipt.get('files_sha256', {})
    key = config_path.resolve().relative_to(ROOT).as_posix()
    if files.get(key) != sha_file(config_path):
        raise InvalidObservation('final_configuration_not_frozen')
    for name, digest in files.items():
        target = (ROOT / name).resolve()
        if not target.is_relative_to(ROOT) or not target.is_file() or sha_file(target) != digest:
            raise InvalidObservation('frozen_file_changed:' + name)
    if receipt.get('code_sha256') != experiment_hashes():
        raise InvalidObservation('frozen_experiment_changed')
    return sha_file(path)


def require_scheduled_session(config, metric, batch_id, phase):
    if phase == 'final':
        if config.get('metric') != metric or batch_id not in config.get('session_ids', []):
            raise InvalidObservation('final_metric_or_session_not_scheduled')
        if config.get('memory_diagnostic_later_seconds', 0):
            raise InvalidObservation('pilot_diagnostic_disallowed_in_final')


def verify_apk_abis(path, expected):
    with zipfile.ZipFile(path) as archive:
        actual = sorted({name.split('/')[1] for name in archive.namelist()
                         if name.startswith('lib/') and name.endswith('.so')})
    if actual != sorted(expected):
        raise InvalidObservation('unexpected_apk_abis:' + ','.join(actual))
    return actual


def cpu_times():
    idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise InvalidObservation('host_cpu_times_unavailable')
    return idle.value, kernel.value + user.value


def host_condition(config, runner, label):
    policy = config.get('environment_limits')
    if not policy:
        return None
    samples = []
    deadline = time.monotonic() + policy.get('host_cpu_wait_max_seconds', 3)
    while True:
        before = cpu_times()
        time.sleep(policy['host_cpu_window_seconds'])
        after = cpu_times()
        elapsed = after[1] - before[1]
        if elapsed <= 0:
            raise InvalidObservation('invalid_host_cpu_interval')
        load = 100 * (1 - (after[0] - before[0]) / elapsed)
        samples.append({'at_utc': utc_now(), 'cpu_percent': load})
        if not math.isfinite(load) or load <= policy['host_cpu_max_percent'] or time.monotonic() >= deadline:
            break
    _, power, _ = runner.run(['powercfg', '/getactivescheme'], label=label + '-power-plan')
    result = {'at_utc': utc_now(), 'cpu_percent': load,
              'samples': samples,
              'window_seconds': policy['host_cpu_window_seconds'],
              'power_plan_guid': policy['host_power_plan_guid']}
    write_json(runner.folder / (label + '-host-condition.json'), result)
    if policy['host_power_plan_guid'].lower() not in power.lower():
        raise InvalidObservation('host_power_plan_changed')
    if not math.isfinite(load) or not 0 <= load <= policy['host_cpu_max_percent']:
        raise InvalidObservation('host_cpu_above_limit:' + str(load))
    return result


def parse_device_conditions(battery, thermal, policy):
    def scalar(name):
        values = re.findall(r'(?m)^\s*' + name + r':\s*(\S+)\s*$', battery)
        if len(values) != 1:
            raise InvalidObservation('unknown_battery_' + name)
        return values[0]
    result = {'battery_percent': int(scalar('level')), 'battery_temperature_c': int(scalar('temperature')) / 10,
              'usb_powered': scalar('USB powered') == 'true'}
    status = re.findall(r'(?m)^\s*Thermal Status:\s*(\d+)\s*$', thermal)
    if len(status) != 1:
        raise InvalidObservation('unknown_thermal_status')
    result['thermal_status'] = int(status[0])
    if (not result['usb_powered'] or result['battery_percent'] < policy['battery_min_percent']
            or not policy['battery_temp_min_c'] <= result['battery_temperature_c'] <= policy['battery_temp_max_c']
            or result['thermal_status'] != policy['thermal_status']):
        raise InvalidObservation('android_environment_out_of_bounds:' + json.dumps(result))
    return result


def device_condition(android, config, label):
    policy = config.get('environment_limits')
    if not policy:
        return None
    _, battery, _ = android.call('shell', 'dumpsys', 'battery', label=label + '-battery')
    _, thermal, _ = android.call('shell', 'dumpsys', 'thermalservice', label=label + '-thermal')
    return parse_device_conditions(battery, thermal, policy)


def require_device_configuration(android, metadata, config):
    expected = config.get('expected_device')
    if not expected:
        return
    if metadata['serial'] != expected['serial'] or metadata['properties'] != expected['properties']:
        raise InvalidObservation('android_identity_changed')
    for name, command in [('resolution', ['shell', 'wm', 'size']), ('density', ['shell', 'wm', 'density'])]:
        _, output, _ = android.call(*command, label='require-' + name)
        if output.strip() != expected[name]:
            raise InvalidObservation('android_' + name + '_changed')
    for name, expected_value in expected['settings_system'].items():
        _, output, _ = android.call('shell', 'settings', 'get', 'system', name, label='require-' + name)
        if output.strip() != expected_value:
            raise InvalidObservation('android_setting_changed:' + name)


def require_layout(ready, config):
    for name, expected in config.get('expected_layout', {}).items():
        if ready.get(name) != expected:
            raise InvalidObservation('frozen_layout_changed:' + name)


def finalize_eligibility(batch):
    """A unidade primária é a sessão completa, incluindo aquecimento válido."""
    expected = 2 * (batch['configuration']['warmup_pairs'] + batch['configuration']['observation_pairs'])
    rows = batch['observations']
    complete = batch['status'] == 'passed' and len(rows) == expected and all(r['valid'] for r in rows)
    batch['session_complete'] = complete
    for row in rows:
        row['included_in_final'] = complete and batch['phase'] == 'final' and not row['warmup']
        row['primary_session_eligible'] = complete and not row['warmup']
