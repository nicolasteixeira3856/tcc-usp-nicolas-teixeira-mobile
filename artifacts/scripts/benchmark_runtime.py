"""Infraestrutura auditável dos coletores v2; sem gráficos ou reescrita de lotes antigos."""

from datetime import datetime, timezone
import base64
import binascii
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
EVENT_PREFIX = 'TCC_BENCHMARK_EVENT|'
CHUNK_PREFIX = 'TCC_BENCHMARK_CHUNK|'
ALLOWED_ENV = {
    'ANDROID_HOME', 'ANDROID_SDK_ROOT', 'APPDATA', 'COMSPEC', 'FVM_CACHE_PATH', 'FVM_HOME',
    'HOMEDRIVE', 'HOMEPATH', 'JAVA_HOME', 'LANG', 'LC_ALL', 'LOCALAPPDATA', 'NUMBER_OF_PROCESSORS',
    'OS', 'PATH', 'PATHEXT', 'PROCESSOR_ARCHITECTURE', 'PROCESSOR_IDENTIFIER', 'PROGRAMDATA',
    'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PUB_CACHE', 'SYSTEMDRIVE', 'SYSTEMROOT', 'TEMP', 'TMP',
    'USERPROFILE', 'WINDIR',
}


class InvalidObservation(ValueError):
    """Falha explícita do contrato; a observação e as saídas continuam preservadas."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha_file(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                          encoding='utf-8', newline='\n')


def clean_environment(original=None):
    original = os.environ if original is None else original
    kept = {k: v for k, v in original.items() if k.upper() in ALLOWED_ENV}
    kept.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    return kept, {'policy': 'allowlist-v2', 'kept_names': sorted(kept),
                  'dropped_count': len(original) - sum(k.upper() in ALLOWED_ENV for k in original),
                  'values_recorded': False}


class CommandRunner:
    def __init__(self, folder, env=None):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.env, self.environment_policy = clean_environment(env)
        self.sequence = 0
        self.records = []

    def run(self, command, *, cwd=ROOT, timeout=60, check=True, label='command'):
        self.sequence += 1
        label = re.sub(r'[^A-Za-z0-9_-]', '_', label)[:80]
        prefix = self.folder / f'{self.sequence:05d}-{label}'
        stdout_path, stderr_path = prefix.with_suffix('.stdout.log'), prefix.with_suffix('.stderr.log')
        record = {'command': list(map(str, command)), 'cwd': str(Path(cwd).resolve()),
                  'started_at_utc': utc_now(), 'timeout_seconds': timeout,
                  'stdout': stdout_path.name, 'stderr': stderr_path.name, 'timed_out': False}
        start = time.perf_counter_ns()
        with stdout_path.open('xb') as out, stderr_path.open('xb') as err:
            try:
                proc = subprocess.Popen(record['command'], cwd=cwd, env=self.env,
                                        stdout=out, stderr=err, shell=False)
                record['host_pid'] = proc.pid
                try:
                    record['exit_code'] = proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    record['timed_out'] = True
                    # Encerra somente a árvore criada por este comando, nunca processos descobertos no host.
                    if os.name == 'nt':
                        kill = subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        record['owned_tree_termination_exit_code'] = kill.returncode
                    else:
                        proc.kill()
                    try:
                        record['exit_code'] = proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        record['exit_code'] = proc.wait(timeout=10)
            except OSError as error:
                record['exit_code'] = None
                record['launch_error'] = str(error)
        record.update(elapsed_ns=time.perf_counter_ns() - start, finished_at_utc=utc_now(),
                      stdout_sha256=sha_file(stdout_path), stderr_sha256=sha_file(stderr_path))
        write_json(prefix.with_suffix('.json'), record)
        self.records.append(record)
        if check and (record['exit_code'] != 0 or record['timed_out']):
            raise InvalidObservation(f'command_failed:{label}; exit={record["exit_code"]}; timeout={record["timed_out"]}')
        return record, stdout_path.read_text(encoding='utf-8', errors='replace'), stderr_path.read_text(encoding='utf-8', errors='replace')


def parse_pid(output):
    tokens = output.split()
    if not tokens:
        return None
    if len(tokens) != 1 or not tokens[0].isdigit() or int(tokens[0]) <= 0:
        raise InvalidObservation('unexpected_pid_output')
    return int(tokens[0])


def parse_am_start(output):
    if re.search(r'(?im)^\s*(Error|Warning):', output) or not re.search(r'(?m)^Status:\s*ok\s*$', output):
        raise InvalidObservation('am_start_not_successful')
    total = re.findall(r'(?m)^TotalTime:\s*(\d+)\s*$', output)
    if len(total) != 1 or int(total[0]) <= 0:
        raise InvalidObservation('missing_or_invalid_TotalTime')
    result = {'total_time_ms': int(total[0])}
    for name, field in [('ThisTime', 'this_time_ms'), ('WaitTime', 'wait_time_ms')]:
        values = re.findall(rf'(?m)^{name}:\s*(\d+)\s*$', output)
        if len(values) > 1:
            raise InvalidObservation('ambiguous_am_start_fields')
        result[field] = int(values[0]) if values else None
    state = re.findall(r'(?m)^LaunchState:\s*(\S+)\s*$', output)
    if state and state != ['COLD']:
        raise InvalidObservation('launch_not_COLD')
    result['launch_state_reported'] = state[0] if state else None
    return result


def parse_meminfo(output, expected_pid, expected_package):
    identity = re.findall(r'\*\* MEMINFO in pid (\d+) \[([^\]]+)\]', output)
    if identity != [(str(expected_pid), expected_package)]:
        raise InvalidObservation('meminfo_process_mismatch')
    if 'Applications Memory Usage (in Kilobytes):' not in output:
        raise InvalidObservation('unconfirmed_meminfo_unit')
    pss = re.findall(r'\bTOTAL PSS:\s*(\d+)(?=\s|$)', output)
    rss = re.findall(r'\bTOTAL RSS:\s*(\d+)(?=\s|$)', output)
    # Não adivinha layout de tabelas desconhecido. O piloto acrescenta suporte com evidência se necessário.
    if len(pss) != 1 or int(pss[0]) <= 0 or len(rss) > 1:
        raise InvalidObservation('missing_or_ambiguous_total_pss')
    pss_kib = int(pss[0])
    rss_kib = int(rss[0]) if rss else None
    if rss_kib is not None and rss_kib <= 0:
        raise InvalidObservation('invalid_total_rss')
    return {'total_pss_kib': pss_kib, 'total_pss_bytes': pss_kib * 1024,
            'total_pss_mb': pss_kib * 1024 / 1_000_000,
            'total_rss_kib': rss_kib, 'total_rss_bytes': None if rss_kib is None else rss_kib * 1024,
            'total_rss_mb': None if rss_kib is None else rss_kib * 1024 / 1_000_000,
            'source_unit_label': 'Kilobytes', 'interpreted_unit': 'KiB', 'parser': 'android-app-summary-v1'}


def parse_events(output, run_id, pid, snapshot_sha):
    by_sequence = {}
    records = []
    chunks = {}
    for line in output.splitlines():
        prefix = CHUNK_PREFIX if CHUNK_PREFIX in line else EVENT_PREFIX
        if prefix not in line:
            continue
        text = line.split(prefix, 1)[1]
        try:
            event = json.loads(text)
        except json.JSONDecodeError as error:
            raise InvalidObservation('truncated_or_invalid_event') from error
        if not isinstance(event, dict):
            raise InvalidObservation('invalid_event_object')
        if event.get('run_id') != run_id:
            continue
        if prefix == CHUNK_PREFIX:
            seq, part, total = (event.get(k) for k in ['sequence', 'part', 'total'])
            if (event.get('pid') != pid or not all(type(v) is int for v in (seq, part, total))
                    or seq <= 0 or not 0 <= part < total <= 128 or not isinstance(event.get('payload'), str)):
                raise InvalidObservation('invalid_event_chunk')
            group = chunks.setdefault(seq, {'total': total, 'parts': {}})
            if group['total'] != total or part in group['parts'] and group['parts'][part] != event['payload']:
                raise InvalidObservation('conflicting_event_chunk')
            group['parts'][part] = event['payload']
        else:
            records.append(event)
    for seq, group in chunks.items():
        if len(group['parts']) != group['total']:
            # Uma leitura pode coincidir com a emissão; sem evento completo,
            # não há prontidão. O timeout continua invalidando perda persistente.
            continue
        try:
            encoded = ''.join(group['parts'][i] for i in range(group['total']))
            event = json.loads(base64.b64decode(encoded, validate=True).decode('utf-8'))
        except (ValueError, UnicodeError, binascii.Error) as error:
            raise InvalidObservation('invalid_reassembled_event') from error
        if not isinstance(event, dict) or event.get('sequence') != seq or event.get('run_id') != run_id or event.get('pid') != pid:
            raise InvalidObservation('chunk_event_identity_mismatch')
        records.append(event)
    for event in records:
        if (event.get('pid') != pid or event.get('schema_version') != 2
                or event.get('snapshot_sha256') != snapshot_sha):
            raise InvalidObservation('event_identity_mismatch')
        seq = event.get('sequence')
        monotonic = event.get('monotonic_us')
        if not isinstance(event.get('clock_id'), str) or not event['clock_id'] or not isinstance(event.get('event'), str):
            raise InvalidObservation('invalid_event_clock_or_name')
        if type(seq) is not int or seq <= 0 or type(monotonic) is not int or monotonic < 0:
            raise InvalidObservation('invalid_event_sequence_or_clock')
        if seq in by_sequence and by_sequence[seq] != event:
            raise InvalidObservation('conflicting_event_sequence')
        by_sequence[seq] = event
    events = [by_sequence[n] for n in sorted(by_sequence)]
    if events:
        if sorted(by_sequence) != list(range(1, len(events) + 1)):
            raise InvalidObservation('missing_event_sequence')
        if events[0].get('event') != 'session_start' or len({e.get('clock_id') for e in events}) != 1 or not events[0].get('clock_id'):
            raise InvalidObservation('missing_session_or_inconsistent_clock')
        if any(a['monotonic_us'] > b['monotonic_us'] for a, b in zip(events, events[1:])):
            raise InvalidObservation('non_monotonic_events')
    return events


def one_event(events, name):
    matching = [e for e in events if e.get('event') == name]
    if len(matching) > 1:
        raise InvalidObservation('duplicate_' + name)
    return matching[0] if matching else None


def validate_ready(events, manifest):
    ready = one_event(events, 'catalog_ready')
    if any(e.get('event') in ('catalog_invalid', 'http_error') or
           (e.get('event') == 'catalog_state' and e.get('status') in ('failure', 'empty')) for e in events):
        raise InvalidObservation('catalog_or_http_failure')
    if ready is None:
        return None
    if (ready.get('contract') != 'catalog-ready-v1' or ready.get('status') != 'success'
            or ready.get('catalog_ids') != manifest['catalog_ids'] or ready.get('images_decoded') is not True
            or ready.get('scroll_offset') != 0 or type(ready.get('post_frame_check')) is not int
            or ready['post_frame_check'] < 2 or type(ready.get('generation')) is not int
            or ready['generation'] <= 0):
        raise InvalidObservation('invalid_readiness_contract')
    ids, urls = ready.get('visible_ids'), ready.get('visible_urls')
    if (not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids) or len(set(ids)) != len(ids)
            or ids != [i for i in manifest['catalog_ids'] if i in ids] or not isinstance(urls, list)
            or len(ids) != len(urls) or manifest['target_product_id'] not in ids):
        raise InvalidObservation('invalid_visible_set')
    original = json.loads((ROOT / manifest['_folder'] / manifest['responses'][0]['path']).read_bytes())
    expected = {p['id']: p['thumbnail'] for p in original['products']}
    if urls != [expected[i] for i in ids]:
        raise InvalidObservation('visible_image_url_mismatch')
    for key, size in [('viewport', 4), ('screen', 2)]:
        value = ready.get(key)
        if not isinstance(value, list) or len(value) != size or not all(type(v) in (int, float) and math.isfinite(v) for v in value):
            raise InvalidObservation('invalid_viewport_geometry')
    left, top, width, height = ready['viewport']
    sw, sh = ready['screen']
    if min(left, top) < 0 or min(width, height, sw, sh) <= 0 or left + width > sw + 0.01 or top + height > sh + 0.01:
        raise InvalidObservation('viewport_outside_screen')
    rects = ready.get('visible_image_rects')
    if not isinstance(rects, list) or len(rects) != len(ids):
        raise InvalidObservation('missing_visible_image_geometry')
    for rect in rects:
        if (not isinstance(rect, list) or len(rect) != 4
                or not all(type(v) in (int, float) and math.isfinite(v) for v in rect)):
            raise InvalidObservation('invalid_image_geometry')
        x, y, w, h = rect
        if (min(w, h) <= 0 or x < left or y < top
                or x + w > left + width + 0.01 or y + h > top + height + 0.01):
            raise InvalidObservation('image_outside_viewport')
    for key in ['device_pixel_ratio', 'text_scale_at_14']:
        value = ready.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise InvalidObservation('invalid_display_scale')
    http = [e for e in events if e.get('event') == 'http_end' and e.get('path') == '/products']
    expected_json = next(e for e in manifest['responses'] if e['endpoint'] == '/products')
    if (len(http) != 1 or http[0].get('status') != 200 or http[0].get('advertised_sha256') != expected_json['sha256']
            or http[0].get('body_bytes') != expected_json['bytes'] or http[0]['monotonic_us'] >= ready['monotonic_us']):
        raise InvalidObservation('catalog_response_unverified')
    return ready


def validate_navigation(events, ready, product_id):
    result = one_event(events, 'navigation_complete')
    if any(e.get('event') == 'navigation_invalid' for e in events):
        raise InvalidObservation('navigation_instrument_rejected')
    if result is None:
        return None
    start, end, duration = (result.get(k) for k in ['start_monotonic_us', 'first_frame_monotonic_us', 'navigation_latency_us'])
    if (not all(type(v) is int for v in (start, end, duration)) or duration < 0 or end - start != duration
            or result.get('product_id') != product_id or result.get('boundary') != 'details_loading_post_frame_callback'
            or start <= ready['monotonic_us'] or end > result['monotonic_us']):
        raise InvalidObservation('invalid_navigation_interval')
    if any(e.get('event') == 'catalog_invalidated' and e['monotonic_us'] < start for e in events):
        raise InvalidObservation('catalog_lost_before_navigation')
    http = [e for e in events if e.get('event') == 'http_start' and e.get('path') == f'/products/{product_id}']
    if not http:
        return None
    if len(http) != 1 or http[0]['monotonic_us'] <= result['monotonic_us'] or http[0]['sequence'] <= result['sequence']:
        raise InvalidObservation('detail_http_inside_navigation_window')
    return {'navigation_latency_us': duration, 'navigation_latency_ms': duration / 1000,
            'start_monotonic_us': start, 'first_frame_monotonic_us': end,
            'detail_http_start_monotonic_us': http[0]['monotonic_us'], 'clock_id': result['clock_id']}


def experiment_hashes():
    paths = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT).decode().split('\0')
    result = {}
    for name in sorted(set(paths)):
        path = ROOT / name
        if not path.is_file():
            continue
        if (name.startswith(('tcc_single_package_app/', 'tcc_multi_package_app/'))
                or name in ('.fvmrc', 'artifacts/scripts/serve_benchmark_inputs.py', 'artifacts/scripts/run_benchmark_protocol.py')
                or name.startswith(('artifacts/scripts/benchmark_', 'artifacts/scripts/collect_benchmark_'))
                or name.startswith('artifacts/scripts/run_') and name.endswith('_benchmark.py')):
            result[name] = sha_file(path)
    return result
