"""Sucessor explícito 2.0.2 para a continuação de navegação de 0023.
A emenda retira somente o piso de temperatura da bateria, por autorização do
autor anterior às nove sessões restantes. Mantém instrumentação, marcos,
temporização, preparação, amostra, paridade e parada assistida de 2.0.1.
O executor e seus auxiliares anteriores permanecem intactos e vinculados.
"""

import argparse
from contextlib import contextmanager, ExitStack
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import threading
import time
import uuid
import ctypes
from datetime import datetime, timedelta, timezone

from benchmark_runtime import (ROOT, CommandRunner, InvalidObservation, experiment_hashes,
    one_event, parse_am_start, parse_events, parse_meminfo, parse_pid, sha_file,
    utc_now, validate_navigation, validate_ready, write_json as original_write_json)
from serve_benchmark_inputs import SnapshotServer, load_snapshot
from continuation_conditions_0023 import device_condition, require_temperature_amendment
from benchmark_protocol import (exclusive_collection, finalize_eligibility,
    host_condition, require_device_configuration, require_layout, require_scheduled_session,
    verify_apk_abis, verify_final_receipt)


class CampaignInterrupted(InvalidObservation):
    """Impedimento operacional que encerra a campanha, preservando a tentativa."""


class ObservationInterrupted(CampaignInterrupted):
    """Primeira observação inválida já persistida; nenhuma seguinte é iniciada."""


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        original_write_json(temporary, value)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


write_json = atomic_json


@contextmanager
def cleanup_commands(runner):
    previous = runner.cleanup_mode
    runner.cleanup_mode = True
    try:
        yield
    finally:
        runner.cleanup_mode = previous


def process_alive(pid):
    if type(pid) is not int or pid <= 0:
        return False
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE, leitura.
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 0x00000102
    finally:
        kernel.CloseHandle(handle)


class CampaignControl:
    def __init__(self, folder, batch_id):
        self.folder, self.batch_id = Path(folder), batch_id
        if not self.folder.is_dir():
            raise CampaignInterrupted('campaign_directory_missing')
        self.identity = None

    def check(self):
        if (self.folder / 'cancel.request').exists():
            raise CampaignInterrupted('campaign_cancel_requested')
        try:
            campaign = json.loads((self.folder / 'campaign.json').read_text(encoding='utf-8'))
        except (OSError, ValueError) as error:
            raise CampaignInterrupted('campaign_state_missing_or_invalid') from error
        if (not isinstance(campaign, dict) or campaign.get('schema_version') != 1
                or campaign.get('mode') != 'assisted'
                or campaign.get('status') not in ('preparing', 'running')
                or not isinstance(campaign.get('campaign_id'), str) or not campaign['campaign_id'].strip()):
            raise CampaignInterrupted('campaign_not_active_assisted')
        identity = campaign['campaign_id'], campaign.get('owner_pid')
        if self.identity is not None and identity != self.identity:
            raise CampaignInterrupted('campaign_owner_or_identity_changed')
        if not process_alive(campaign.get('owner_pid')):
            raise CampaignInterrupted('campaign_owner_not_alive')
        self.identity = identity

    def publish(self, state, **fields):
        event = {'state': state, 'batch_id': self.batch_id, 'at_utc': utc_now(), **fields}
        atomic_json(self.folder / 'session-event.json', event)
        with (self.folder / 'events.jsonl').open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        print(json.dumps({'campaign_event': event}, ensure_ascii=False), flush=True)
        return event

    def sleep(self, seconds):
        deadline = time.monotonic() + seconds
        while True:
            self.check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.25, remaining))


class CampaignCommandRunner(CommandRunner):
    """CommandRunner 0011 com polling de cancelamento/dono a cada 0,25 s.

Mantém comando/env/logs e cronômetro originais. Polling não redefine a janela;
o tempo continua incluindo o retorno observado pelo host, em ambas variantes.
Comandos de cleanup podem terminar mesmo após cancelamento/morte do dono.
"""
    def __init__(self, folder, control, env=None):
        super().__init__(folder, env=env)
        self.control = control
        self.cleanup_mode = False

    def check_campaign(self):
        if not self.cleanup_mode:
            self.control.check()

    def run(self, command, *, cwd=ROOT, timeout=60, check=True, label='command'):
        self.check_campaign()
        self.sequence += 1
        label = re.sub(r'[^A-Za-z0-9_-]', '_', label)[:80]
        prefix = self.folder / f'{self.sequence:05d}-{label}'
        stdout_path, stderr_path = prefix.with_suffix('.stdout.log'), prefix.with_suffix('.stderr.log')
        record = {'command': list(map(str, command)), 'cwd': str(Path(cwd).resolve()),
                  'started_at_utc': utc_now(), 'timeout_seconds': timeout,
                  'stdout': stdout_path.name, 'stderr': stderr_path.name, 'timed_out': False,
                  'campaign_monitor_poll_seconds': 0.25}
        interrupted = None
        start = time.perf_counter_ns()
        with stdout_path.open('xb') as out, stderr_path.open('xb') as err:
            try:
                proc = subprocess.Popen(record['command'], cwd=cwd, env=self.env,
                                        stdout=out, stderr=err, shell=False)
                record['host_pid'] = proc.pid
                deadline = time.monotonic() + timeout
                try:
                    while True:
                        try:
                            self.check_campaign()
                        except CampaignInterrupted as error:
                            interrupted = error
                            record['interruption_reason'] = str(error)
                            break
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            record['timed_out'] = True
                            break
                        try:
                            record['exit_code'] = proc.wait(timeout=min(0.25, remaining))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                except KeyboardInterrupt as error:
                    interrupted = error
                    record['interruption_reason'] = 'keyboard_interrupt'
                if record['timed_out'] or interrupted:
                    if os.name == 'nt':
                        try:
                            kill = subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                                  env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                  timeout=15)
                            record['owned_tree_termination_exit_code'] = kill.returncode
                            if kill.returncode:
                                record['owned_tree_cleanup_unverified'] = True
                        except (OSError, subprocess.TimeoutExpired) as error:
                            record['owned_tree_cleanup_unverified'] = True
                            record['owned_tree_termination_error'] = str(error)
                            proc.kill()
                    else:
                        proc.kill()
                    try:
                        record['exit_code'] = proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        record['exit_code'] = proc.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired) as error:
                record['exit_code'] = None
                record['command_error'] = str(error)
        record.update(elapsed_ns=time.perf_counter_ns() - start, finished_at_utc=utc_now(),
                      stdout_sha256=sha_file(stdout_path), stderr_sha256=sha_file(stderr_path))
        atomic_json(prefix.with_suffix('.json'), record)
        self.records.append(record)
        if interrupted:
            raise interrupted
        if check and (record['exit_code'] != 0 or record['timed_out']):
            raise InvalidObservation(f'command_failed:{label}; exit={record["exit_code"]}; timeout={record["timed_out"]}')
        return record, stdout_path.read_text(encoding='utf-8', errors='replace'), stderr_path.read_text(encoding='utf-8', errors='replace')

TARGETS = {
    'single_package': {'cwd': 'tcc_single_package_app', 'package': 'br.usp.tcc.singlepackage'},
    'multi_package': {'cwd': 'tcc_multi_package_app/apps/tcc_app', 'package': 'br.usp.tcc.multipackage'},
}


def app_hashes():
    return {p: h for p, h in experiment_hashes().items() if p.startswith('tcc_') or p == '.fvmrc'}


def build_defines(snapshot_sha):
    return ['TCC_BENCHMARK_DATA=true', 'TCC_BENCHMARK_INSTRUMENTATION=true',
            'TCC_NAVIGATION_BENCHMARK=true', 'TCC_SNAPSHOT_SHA256=' + snapshot_sha]


def checked_config(path, phase):
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    if config.get('schema_version') != 2 or config.get('mode') not in ('release', 'profile'):
        raise InvalidObservation('invalid_protocol_schema_or_mode')
    for key in ['warmup_pairs', 'observation_pairs']:
        if type(config.get(key)) is not int or not 1 <= config[key] <= 1000:
            raise InvalidObservation('invalid_' + key)
    for key in ['ready_timeout_seconds', 'startup_timeout_seconds', 'stop_timeout_seconds',
                'stabilization_seconds', 'navigation_timeout_seconds', 'poll_interval_seconds', 'build_timeout_seconds']:
        value = config.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1800:
            raise InvalidObservation('invalid_' + key)
    if config.get('order') != 'alternating_single_first':
        raise InvalidObservation('unsupported_order')
    if phase == 'final':
        if config.get('protocol_version') != '2.0.2':
            raise InvalidObservation('successor_requires_protocol_2_0_2')
        verify_final_receipt(path, config)
        receipt = json.loads((ROOT / config['freeze_manifest']).read_text(encoding='utf-8'))
        require_temperature_amendment(config, receipt)
        successor_path = Path(__file__).resolve().relative_to(ROOT).as_posix()
        if receipt.get('files_sha256', {}).get(successor_path) != sha_file(__file__):
            raise InvalidObservation('successor_script_not_frozen')
        if config.get('status') != 'frozen' or config.get('frozen_code_sha256') != experiment_hashes():
            raise InvalidObservation('final_requires_frozen_matching_protocol')
        if not config.get('pilot_validation_sha256') or not config.get('pilot_validation_path'):
            raise InvalidObservation('final_requires_pilot_evidence')
        pilot = ROOT / config['pilot_validation_path']
        if sha_file(pilot) != config['pilot_validation_sha256']:
            raise InvalidObservation('pilot_evidence_changed')
        validation = json.loads(pilot.read_text(encoding='utf-8'))
        if (validation.get('status') != 'passed' or validation.get('physical_android_validated') is not True
                or validation.get('phase') != 'pilot' or validation.get('code_sha256') != experiment_hashes()
                or validation.get('snapshot_sha256') != config.get('expected_snapshot_sha256')):
            raise InvalidObservation('pilot_not_validated_on_physical_android')
    return config


class Android:
    def __init__(self, adb, serial, runner):
        self.adb, self.serial, self.runner = str(adb), serial, runner

    def call(self, *args, timeout=30, check=True, label='adb'):
        return self.runner.run([self.adb, '-s', self.serial, *args], timeout=timeout, check=check, label=label)

    def pid(self, package):
        result, output, error = self.call('shell', 'pidof', package, check=False, label='pidof')
        if result['timed_out'] or result['exit_code'] not in (0, 1) or error.strip():
            raise InvalidObservation('pid_query_failed')
        pid = parse_pid(output)
        if pid is not None and result['exit_code'] != 0:
            raise InvalidObservation('inconsistent_pid_query')
        return pid

    def stop_apps(self, timeout):
        for target in TARGETS.values():
            self.call('shell', 'am', 'force-stop', target['package'], label='force-stop-owned-app')
        deadline = time.monotonic() + timeout
        while True:
            pids = {key: self.pid(t['package']) for key, t in TARGETS.items()}
            if all(pid is None for pid in pids.values()):
                return pids
            if time.monotonic() >= deadline:
                raise InvalidObservation('process_survived_force_stop')
            time.sleep(0.1)

    def events(self, run_id, pid, snapshot_sha):
        _, output, _ = self.call('logcat', '-d', '-v', 'raw', '--pid', str(pid), '-s', 'flutter:I', label='instrument-events')
        return parse_events(output, run_id, pid, snapshot_sha)


def device_metadata(android, allow_emulator):
    _, output, _ = android.runner.run([android.adb, 'devices', '-l'], label='adb-devices')
    states = {line.split()[0]: line.split()[1] for line in output.splitlines()[1:] if len(line.split()) >= 2}
    if states.get(android.serial) != 'device':
        raise InvalidObservation('selected_android_not_authorized_or_connected')
    props = {}
    for key in ['ro.product.model', 'ro.build.version.release', 'ro.build.version.sdk',
                'ro.product.cpu.abilist', 'ro.kernel.qemu', 'ro.build.fingerprint']:
        _, value, _ = android.call('shell', 'getprop', key, label='device-' + key)
        props[key] = value.strip()
    emulated = props['ro.kernel.qemu'] == '1' or android.serial.startswith('emulator-')
    if emulated and not allow_emulator:
        raise InvalidObservation('physical_android_required')
    result = {'serial': android.serial, 'properties': props, 'emulator': emulated}
    for label, command in {
        'resolution': ['shell', 'wm', 'size'], 'density': ['shell', 'wm', 'density'],
        'battery': ['shell', 'dumpsys', 'battery'], 'thermal': ['shell', 'dumpsys', 'thermalservice'],
        'user_rotation': ['shell', 'settings', 'get', 'system', 'user_rotation'],
        'auto_rotation': ['shell', 'settings', 'get', 'system', 'accelerometer_rotation'],
    }.items():
        record, value, _ = android.call(*command, label=label, check=False)
        result[label] = {'available': record['exit_code'] == 0 and bool(value.strip()),
                         'stdout': record['stdout'], 'exit_code': record['exit_code']}
    return result


def require_usable_display(android):
    _, power, _ = android.call('shell', 'dumpsys', 'power', label='display-power')
    _, policy, _ = android.call('shell', 'dumpsys', 'window', 'policy', label='display-keyguard')
    if not re.search(r'(?m)^\s*mWakefulness=Awake\s*$', power):
        raise InvalidObservation('android_display_not_awake')
    showing = re.findall(r'(?m)^\s*showing=(true|false)\s*$', policy)
    if showing != ['false']:
        raise InvalidObservation('android_keyguard_locked_or_unknown')


def require_no_mirroring(android, label):
    # Processo observado no aparelho: NAME=app_process e classe em ARGS.
    # Filtra no Android: o log local nunca recebe inventário de apps pessoais.
    command = ("ps -A -o PID,NAME,ARGS | grep -E "
               "'^ *PID +NAME +ARGS|[c]om[.]android[.]tools[.]screensharing[.]Main'")
    record, output, error = android.call('shell', command, check=False, label=label + '-mirroring')
    lines = output.strip().splitlines()
    if (record['exit_code'] != 0 or record['timed_out'] or error.strip() or not lines
            or not re.fullmatch(r'\s*PID\s+NAME\s+ARGS\s*', lines[0])):
        raise CampaignInterrupted('mirroring_process_check_unavailable')
    if any('com.android.tools.screensharing.Main' in line for line in lines[1:]):
        raise CampaignInterrupted('android_studio_mirroring_active')
    if len(lines) != 1:
        raise CampaignInterrupted('mirroring_process_output_unexpected')
    return {'at_utc': utc_now(), 'agent': 'com.android.tools.screensharing.Main',
            'present': False, 'stdout': record['stdout']}


@contextmanager
def display_guard(android, batch):
    """Modo assistido: registra e verifica; não escreve energia nem envia teclas."""
    _, previous, _ = android.call('shell', 'settings', 'get', 'global', 'stay_on_while_plugged_in', label='display-setting-before')
    previous = previous.strip()
    if previous != 'null' and not re.fullmatch(r'\d+', previous):
        raise InvalidObservation('unknown_stay_awake_setting')
    batch['display_policy'] = {'mode': 'author_managed_read_only',
                              'original_stay_on_while_plugged_in': previous,
                              'changed_by_session': False, 'restoration_required': False}
    require_usable_display(android)
    yield


@contextmanager
def controlled_server(folder, snapshot, android):
    previous = android.call('reverse', '--list', label='reverse-before')[1]
    mappings = [line.split() for line in previous.splitlines()
                if len(line.split()) >= 2 and line.split()[-2] == 'tcp:8765']
    for line in mappings:
        if line[-2:] != ['tcp:8765', 'tcp:8765']:
            raise InvalidObservation('conflicting_adb_reverse')
    with SnapshotServer(('127.0.0.1', 8765), snapshot, folder / 'server-requests.jsonl') as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        created = not mappings
        try:
            if created:
                android.call('reverse', 'tcp:8765', 'tcp:8765', label='reverse-create')
            effective = android.call('reverse', '--list', label='reverse-effective')[1]
            if not any(line.split()[-2:] == ['tcp:8765', 'tcp:8765'] for line in effective.splitlines()):
                raise InvalidObservation('adb_reverse_not_effective')
            yield server
        finally:
            try:
                if created:
                    with cleanup_commands(android.runner):
                        removed, _, _ = android.call('reverse', '--remove', 'tcp:8765', check=False, label='reverse-remove-owned')
                        verified, effective, _ = android.call('reverse', '--list', check=False, label='reverse-remove-verify')
                    if (removed['exit_code'] != 0 or removed['timed_out']
                            or verified['exit_code'] != 0 or verified['timed_out']
                            or any(line.split()[-2:] == ['tcp:8765', 'tcp:8765'] for line in effective.splitlines())):
                        raise CampaignInterrupted('owned_adb_reverse_cleanup_unverified')
            finally:
                server.shutdown()
                thread.join()


def build_one(key, runner, folder, config, snapshot_sha, *, clean):
    target = TARGETS[key]
    cwd = ROOT / target['cwd']
    artifact = cwd / f'build/app/outputs/flutter-apk/app-{config["mode"]}.apk'
    if artifact.exists():
        backup = folder / f'{key}-previous.apk'
        shutil.copyfile(artifact, backup)
    if clean:
        runner.run(['fvm', 'flutter', 'clean'], cwd=cwd, timeout=180, label='flutter-clean')
        runner.run(['fvm', 'flutter', 'pub', 'get', '--offline'], cwd=cwd, timeout=180, label='pub-get-offline')
    command = ['fvm', 'flutter', 'build', 'apk', '--' + config['mode'], '--no-pub',
               '--target-platform=android-arm,android-arm64,android-x64',
               *['--dart-define=' + value for value in build_defines(snapshot_sha)]]
    result, _, _ = runner.run(command, cwd=cwd, timeout=config['build_timeout_seconds'], label='build-apk')
    if not artifact.is_file() or artifact.stat().st_size <= 0:
        raise InvalidObservation('build_without_artifact')
    destination = folder / f'{key}.apk'
    shutil.copyfile(artifact, destination)
    abis = verify_apk_abis(destination, config.get('apk_abis', ['armeabi-v7a', 'arm64-v8a', 'x86_64']))
    return {'path': destination.relative_to(ROOT).as_posix(), 'sha256': sha_file(destination),
            'bytes': destination.stat().st_size, 'mode': config['mode'], 'defines': build_defines(snapshot_sha),
            'abis': abis,
            'build_seconds': result['elapsed_ns'] / 1_000_000_000,
            'artifact_mb': destination.stat().st_size / 1_000_000}


def prepare_apps(args, runner, folder, config, snapshot_sha):
    current = app_hashes()
    if args.prepared_from:
        prepared = json.loads(args.prepared_from.read_text(encoding='utf-8'))
        if prepared.get('application_sha256') != current:
            raise InvalidObservation('prepared_apk_source_mismatch')
    else:
        target_dir = folder / 'apks'
        target_dir.mkdir()
        prepared = {'application_sha256': current, 'apps': {}}
        for key in TARGETS:
            prepared['apps'][key] = build_one(key, runner, target_dir, config, snapshot_sha, clean=False)
    for key in TARGETS:
        apk = prepared['apps'][key]
        verify_apk_abis(ROOT / apk['path'], config.get('apk_abis', ['armeabi-v7a', 'arm64-v8a', 'x86_64']))
        if config.get('runtime_apk_sha256') and config['runtime_apk_sha256'].get(key) != apk['sha256']:
            raise InvalidObservation('runtime_apk_not_frozen')
        if (apk['mode'] != config['mode'] or apk['defines'] != build_defines(snapshot_sha)
                or sha_file(ROOT / apk['path']) != apk['sha256']):
            raise InvalidObservation('prepared_apk_bytes_or_flags_mismatch')
    if current != app_hashes():
        raise InvalidObservation('application_changed_during_build')
    write_json(folder / 'prepared_apps.json', prepared)
    return prepared


def install_and_verify(android, prepared):
    result = {}
    for key, target in TARGETS.items():
        apk = prepared['apps'][key]
        created = datetime.now(timezone.utc)
        android.runner.control.publish('install_started', nonce=uuid.uuid4().hex,
            variant=key, package=target['package'], apk_sha256=apk['sha256'],
            timeout_seconds=120, deadline_at_utc=(created + timedelta(seconds=120)).isoformat())
        android.call('install', '-r', str(ROOT / apk['path']), timeout=120, label='install-' + key)
        _, output, _ = android.call('shell', 'pm', 'path', target['package'], label='installed-path')
        lines = output.strip().splitlines()
        if len(lines) != 1 or not lines[0].startswith('package:'):
            raise InvalidObservation('installed_apk_not_single_base')
        path = lines[0][len('package:'):]
        if not re.fullmatch(r'/data/app/[A-Za-z0-9_./=+~\-]+/base\.apk', path):
            raise InvalidObservation('unexpected_installed_path')
        _, digest, _ = android.call('shell', 'sha256sum', path, label='installed-sha256')
        if digest.split()[0] != apk['sha256']:
            raise InvalidObservation('installed_apk_hash_mismatch')
        result[key] = {'installed_path': path, 'sha256': apk['sha256']}
        android.runner.control.publish('install_verified', variant=key, package=target['package'],
                                      apk_sha256=apk['sha256'], installed_path=path)
    return result


def runtime_observation(android, key, row, config, manifest, snapshot_sha):
    target = TARGETS[key]
    require_usable_display(android)
    row['mirroring_before'] = require_no_mirroring(android, 'observation-before')
    row['environment_before'] = device_condition(android, config, 'observation-before')
    row['device_condition_logs'] = {}
    for name, service in [('battery', 'battery'), ('thermal', 'thermalservice')]:
        result, _, _ = android.call('shell', 'dumpsys', service, check=False, label='observation-' + name)
        row['device_condition_logs'][name] = {'stdout': result['stdout'], 'exit_code': result['exit_code']}
    row['absence_before_start'] = android.stop_apps(config['stop_timeout_seconds'])
    _, output, _ = android.call('shell', 'am', 'start', '-W', '-n', target['package'] + '/.MainActivity',
                                '--es', 'tcc_run_id', row['run_id'],
                                timeout=config['startup_timeout_seconds'], label='am-start')
    startup = parse_am_start(output)
    pid = android.pid(target['package'])
    if pid is None:
        raise InvalidObservation('process_missing_after_start')
    row.update(pid=pid, startup_diagnostic=startup)
    started = time.monotonic()
    ready = None
    events = []
    while True:
        events = android.events(row['run_id'], pid, snapshot_sha)
        if row['metric'] == 'cold-start' and one_event(events, 'session_start'):
            row['metrics'] = startup
            break
        ready = validate_ready(events, manifest)
        if ready:
            break
        if time.monotonic() - started >= config['ready_timeout_seconds']:
            raise InvalidObservation('catalog_readiness_timeout')
        time.sleep(config['poll_interval_seconds'])
    if row['metric'] != 'cold-start':
        row['readiness'] = ready
        require_layout(ready, config)
        row['stabilization_started_at_utc'] = utc_now()
        android.runner.control.sleep(config['stabilization_seconds'])
        row['stabilization_finished_at_utc'] = utc_now()
        if android.pid(target['package']) != pid:
            raise InvalidObservation('pid_changed_after_readiness')
        events = android.events(row['run_id'], pid, snapshot_sha)
        validate_ready(events, manifest)
        if any(e.get('event') == 'catalog_invalidated' for e in events):
            raise InvalidObservation('readiness_lost_during_stabilization')
        if row['metric'] == 'memory':
            _, output, _ = android.call('shell', 'dumpsys', 'meminfo', str(pid), label='meminfo')
            row['metrics'] = parse_meminfo(output, pid, target['package'])
            row['memory_sample_at_utc'] = utc_now()
            events = android.events(row['run_id'], pid, snapshot_sha)
            validate_ready(events, manifest)
            if any(e.get('event') == 'catalog_invalidated' for e in events) or android.pid(target['package']) != pid:
                raise InvalidObservation('readiness_or_process_lost_at_meminfo')
            later = config.get('memory_diagnostic_later_seconds', 0)
            if later:
                android.runner.control.sleep(later)
                _, output, _ = android.call('shell', 'dumpsys', 'meminfo', str(pid), label='meminfo-later-diagnostic')
                row['memory_later_diagnostic'] = {'additional_wait_seconds': later, 'at_utc': utc_now(),
                                                 'metrics': parse_meminfo(output, pid, target['package'])}
                events = android.events(row['run_id'], pid, snapshot_sha)
                validate_ready(events, manifest)
                if any(e.get('event') == 'catalog_invalidated' for e in events):
                    raise InvalidObservation('readiness_lost_at_later_diagnostic')
        elif row['metric'] == 'navigation':
            # Coordenada física derivada da geometria emitida e registrada; não mede o despacho do toque.
            index = ready['visible_ids'].index(manifest['target_product_id'])
            left, top, width, height = ready['visible_image_rects'][index]
            dpr = ready['device_pixel_ratio']
            tap = [round((left + width / 2) * dpr), round((top + height / 2) * dpr)]
            row['tap_physical_xy'] = tap
            android.call('shell', 'input', 'tap', *map(str, tap), label='tap-first-product')
            deadline = time.monotonic() + config['navigation_timeout_seconds']
            while True:
                events = android.events(row['run_id'], pid, snapshot_sha)
                metric = validate_navigation(events, ready, manifest['target_product_id'])
                if metric:
                    row['metrics'] = metric
                    break
                if time.monotonic() >= deadline:
                    raise InvalidObservation('navigation_marker_timeout')
                time.sleep(config['poll_interval_seconds'])
    row['events'] = events
    if android.pid(target['package']) != pid:
        raise InvalidObservation('pid_changed_after_observation')
    row['environment_after'] = device_condition(android, config, 'observation-after')
    row['mirroring_after'] = require_no_mirroring(android, 'observation-after')


def run_batch(args):
    if not getattr(args, 'assisted', False):
        raise CampaignInterrupted('explicit_assisted_mode_required')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', args.batch_id):
        raise InvalidObservation('invalid_batch_id')
    config = checked_config(args.config, args.phase)
    require_scheduled_session(config, args.metric, args.batch_id, args.phase)
    folder = (args.output_root / args.phase / args.batch_id).resolve()
    if not folder.is_relative_to((ROOT / 'artifacts/data').resolve()):
        raise InvalidObservation('batch_output_must_be_under_artifacts_data')
    folder.mkdir(parents=True, exist_ok=False)
    (folder / '.gitignore').write_text('*.apk\n**/*.apk\n', encoding='utf-8')
    (folder / '.gitattributes').write_text('*.log -text\n**/*.log -text\n', encoding='utf-8')
    control = CampaignControl(args.campaign_dir, args.batch_id)
    runner = CampaignCommandRunner(folder / 'commands', control)
    initial = experiment_hashes()
    snapshot = (ROOT / config['snapshot']).resolve()
    manifest, snapshot_sha, _ = load_snapshot(snapshot)
    manifest['_folder'] = str(snapshot.relative_to(ROOT))
    batch = {'schema_version': 2, 'protocol_version': config['protocol_version'], 'phase': args.phase,
             'batch_id': args.batch_id, 'metric': args.metric, 'started_at_utc': utc_now(),
             'status': 'running', 'configuration': config, 'configuration_sha256': sha_file(args.config),
             'snapshot_sha256': snapshot_sha, 'code_sha256': initial,
             'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
             'environment': runner.environment_policy,
             'host': {'system': platform.platform(), 'machine': platform.machine(), 'cpu_count': os.cpu_count()},
             'observations': [], 'physical_android_validated': False}
    batch['campaign_control'] = {'directory': str(control.folder.resolve()),
                                 'mode': 'assisted',
                                 'session_runner': 'session_0023.py',
                                 'session_runner_sha256': sha_file(__file__),
                                 'stop_policy': 'stop_after_first_invalid_observation',
                                 'command_monitor_poll_seconds': 0.25}
    if args.phase == 'final':
        batch['freeze_manifest_sha256'] = sha_file(ROOT / config['freeze_manifest'])
    write_json(folder / 'batch.json', batch)
    android = None
    resources = ExitStack()
    try:
        if config.get('expected_snapshot_sha256') != snapshot_sha:
            raise InvalidObservation('protocol_snapshot_mismatch')
        _, version, _ = runner.run(['fvm', 'flutter', '--version', '--machine'], label='flutter-version')
        versions = json.loads(version[version.index('{'):])
        if versions['frameworkVersion'] != '3.44.1' or not versions['dartSdkVersion'].startswith('3.12.1'):
            raise InvalidObservation('unexpected_flutter_or_dart')
        batch['flutter'] = versions
        _, processor, _ = runner.run(['powershell', '-NoProfile', '-Command',
            'Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json -Compress'],
            label='host-processor')
        batch['host']['processor'] = json.loads(processor)
        if config.get('expected_host_processor') and batch['host']['processor'] != config['expected_host_processor']:
            raise InvalidObservation('host_processor_changed')
        batch['host_preflight_condition'] = host_condition(config, runner, 'preflight')
        if args.metric != 'build':
            if not args.serial or not re.fullmatch(r'[A-Za-z0-9_.:\-]+', args.serial):
                raise InvalidObservation('explicit_serial_required')
            android = Android(args.adb, args.serial, runner)
            runner.run([str(args.adb), 'version'], label='adb-version')
            batch['device'] = device_metadata(android, args.allow_emulator)
            require_device_configuration(android, batch['device'], config)
            batch['device_preflight_condition'] = device_condition(android, config, 'preflight')
            if args.phase == 'final' and batch['device']['emulator']:
                raise InvalidObservation('final_disallows_emulator')
            resources.enter_context(display_guard(android, batch))
        if args.preflight_only:
            batch['status'] = 'preflight_passed'
            return folder, batch
        prepared = None
        if android:
            prepared = prepare_apps(args, runner, folder, config, snapshot_sha)
            batch['installed_apps'] = install_and_verify(android, prepared)
            batch['mirroring_post_install'] = require_no_mirroring(android, 'post-install')
            require_usable_display(android)
            write_json(folder / 'batch.json', batch)
        def observations():
            total = config['warmup_pairs'] + config['observation_pairs']
            for pair in range(total):
                warmup = pair < config['warmup_pairs']
                phase_pair = pair + 1 if warmup else pair - config['warmup_pairs'] + 1
                keys = list(TARGETS) if pair % 2 == 0 else list(reversed(TARGETS))
                for order, key in enumerate(keys, 1):
                    row = {'schema_version': 2, 'protocol_version': config['protocol_version'], 'phase': args.phase,
                           'batch_id': args.batch_id, 'metric': args.metric, 'variant': key,
                           'pair_id': f'{"warmup" if warmup else args.phase}-{phase_pair:03d}',
                           'order_in_pair': order, 'warmup': warmup, 'valid': False, 'invalid_reasons': [],
                           'included_in_final': False, 'run_id': uuid.uuid4().hex, 'metrics': None,
                           'started_at_utc': utc_now(), 'command_index_start': len(runner.records) + 1}
                    if prepared:
                        row['apk_sha256'] = prepared['apps'][key]['sha256']
                    try:
                        runner.check_campaign()
                        if args.metric == 'build':
                            if config['mode'] != 'release':
                                raise InvalidObservation('artifact_measurement_requires_release')
                            output = folder / row['run_id']
                            output.mkdir()
                            row['host_condition'] = host_condition(config, runner, row['run_id'])
                            artifact = build_one(key, runner, output, config, snapshot_sha, clean=True)
                            row.update(apk_sha256=artifact['sha256'], metrics={k: artifact[k] for k in ['bytes', 'artifact_mb', 'build_seconds']}, artifact=artifact)
                        else:
                            row['host_condition'] = host_condition(config, runner, row['run_id'])
                            runtime_observation(android, key, row, config, manifest, snapshot_sha)
                        row['valid'] = True
                        row['included_in_final'] = args.phase == 'final' and not warmup
                    except (InvalidObservation, OSError, ValueError) as error:
                        row['invalid_reasons'].append(str(error))
                    finally:
                        if android:
                            try:
                                with cleanup_commands(runner):
                                    android.stop_apps(config['stop_timeout_seconds'])
                            except (InvalidObservation, OSError, ValueError) as error:
                                row['valid'] = False
                                row['included_in_final'] = False
                                row['invalid_reasons'].append('cleanup:' + str(error))
                        row.update(finished_at_utc=utc_now(), command_index_end=len(runner.records))
                        write_json(folder / f'observation-{row["run_id"]}.json', row)
                        batch['observations'].append(row)
                        write_json(folder / 'batch.json', batch)
                        print(json.dumps({'variant': key, 'pair': row['pair_id'], 'valid': row['valid'], 'reasons': row['invalid_reasons']}), flush=True)
                    if not row['valid']:
                        batch['failed_run_id'] = row['run_id']
                        raise ObservationInterrupted('first_invalid_observation:' + ';'.join(row['invalid_reasons']))
        if android:
            with controlled_server(folder, snapshot, android):
                observations()
        else:
            observations()
        if args.metric in ('memory', 'navigation'):
            successful = [r for r in batch['observations'] if r['valid']]
            keys = ['catalog_ids', 'visible_ids', 'visible_urls', 'visible_image_rects', 'viewport',
                    'screen', 'device_pixel_ratio', 'text_scale_at_14', 'scroll_offset']
            layouts = [{k: r['readiness'][k] for k in keys} for r in successful]
            if layouts and any(layout != layouts[0] for layout in layouts[1:]):
                for row in batch['observations']:
                    row['valid'] = False
                    row['included_in_final'] = False
                    row['invalid_reasons'].append('display_or_visible_set_changed_during_batch')
                    write_json(folder / f'observation-{row["run_id"]}.json', row)
        batch['status'] = 'passed' if all(row['valid'] for row in batch['observations']) else 'failed_observations'
        batch['physical_android_validated'] = bool(android and not batch['device']['emulator'] and batch['status'] == 'passed')
        if initial != experiment_hashes():
            batch['status'] = 'experiment_changed_during_batch'
            batch['physical_android_validated'] = False
            for row in batch['observations']:
                row['valid'] = False
                row['included_in_final'] = False
                row['invalid_reasons'].append('experiment_changed_during_batch')
                write_json(folder / f'observation-{row["run_id"]}.json', row)
        return folder, batch
    except ObservationInterrupted as error:
        batch['status'] = 'interrupted_invalid_observation'
        batch['failure'] = str(error)
        raise
    except CampaignInterrupted as error:
        batch['status'] = 'interrupted_campaign_control'
        batch['failure'] = str(error)
        raise
    except KeyboardInterrupt:
        batch['status'] = 'interrupted_keyboard_cancel'
        batch['failure'] = 'keyboard_interrupt'
        raise
    except Exception as error:
        batch['status'] = 'failed_preflight_or_setup'
        batch['failure'] = str(error)
        raise
    finally:
        try:
            with cleanup_commands(runner):
                resources.close()
        except Exception as error:
            batch['cleanup_failure'] = str(error)
        if batch.get('cleanup_failure') or batch.get('display_policy', {}).get('restored') is False:
            batch['status'] = 'failed_display_restore'
            batch['physical_android_validated'] = False
        finalize_eligibility(batch)
        for row in batch['observations']:
            write_json(folder / f'observation-{row["run_id"]}.json', row)
        batch['finished_at_utc'] = utc_now()
        batch['command_count'] = len(runner.records)
        write_json(folder / 'batch.json', batch)


def main(metric=None):
    parser = argparse.ArgumentParser(description=__doc__)
    if metric is None:
        parser.add_argument('--metric', '--benchmark', choices=['build', 'cold-start', 'memory', 'navigation'], required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--phase', choices=['validation', 'pilot', 'final'], default='validation')
    parser.add_argument('--batch-id', required=True)
    parser.add_argument('--output-root', type=Path, default=ROOT / 'artifacts/data/benchmark_runs_v2')
    parser.add_argument('--adb', type=Path, default=Path.home() / 'AppData/Local/Android/sdk/platform-tools/adb.exe')
    parser.add_argument('--serial')
    parser.add_argument('--allow-emulator', action='store_true', help='Somente diagnóstico separado; nunca para final.')
    parser.add_argument('--prepared-from', type=Path)
    parser.add_argument('--campaign-dir', type=Path, required=True)
    parser.add_argument('--assisted', action='store_true', required=True,
                        help='Autor mantém PC/Android disponíveis e confirma instalações; sem energia/GUI automatizada.')
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    if metric:
        args.metric = metric
    with exclusive_collection():
        folder, result = run_batch(args)
    print(json.dumps({'folder': str(folder), 'status': result['status']}, ensure_ascii=False))
    if result['status'] not in ('passed', 'preflight_passed'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
