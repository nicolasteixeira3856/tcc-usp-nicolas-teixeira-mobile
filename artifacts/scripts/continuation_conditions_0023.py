"""Condições ambientais da emenda 2.0.2, sem modificar a base congelada.

O autor autorizou a variação natural de temperatura em 7 set. 2026, depois de
um preflight sem observações a 19,2 °C. A temperatura continua registrada;
somente o piso deixa de ser critério de admissão. Não há correção dos valores.
"""

import copy
import json
import math
from pathlib import Path
import re

from benchmark_runtime import ROOT, InvalidObservation, sha_file
from benchmark_protocol import verify_final_receipt


BASE_CONFIG = 'docs/benchmarks/protocol_v2_1/navigation.json'
BASE_CONFIG_SHA256 = 'c11ba24c6c8154bb644382d3fb44e90764c1f85c252f3551d8b93300be16def2'
BASE_MANIFEST = 'artifacts/data/refactor/0012/assisted-preparation/frozen_manifest.json'
BASE_MANIFEST_SHA256 = '6765afa115f07c3c445baffa83bebb52aa0101abad435d4848b4ac119fab28ad'
FREEZE_MANIFEST = 'artifacts/data/refactor/0023/temperature-amendment/frozen_manifest.json'
PURPOSE = ('Continuação de navegação 04–12; variação natural de temperatura '
           'autorizada pelo autor antes das observações restantes, emenda 2.0.2.')


def require_temperature_amendment(config, receipt):
    """Vincula a única alteração ambiental à configuração física já validada."""
    parent = {'path': BASE_MANIFEST, 'sha256': BASE_MANIFEST_SHA256}
    if receipt.get('parent_manifest') != parent:
        raise InvalidObservation('temperature_amendment_parent_changed')
    for relative, digest in ((BASE_CONFIG, BASE_CONFIG_SHA256),
                             (BASE_MANIFEST, BASE_MANIFEST_SHA256)):
        if sha_file(ROOT / relative) != digest:
            raise InvalidObservation('temperature_amendment_base_changed:' + relative)
    baseline = json.loads((ROOT / BASE_CONFIG).read_text(encoding='utf-8-sig'))
    verify_final_receipt(ROOT / BASE_CONFIG, baseline)
    expected = copy.deepcopy(baseline)
    expected.update(protocol_version='2.0.2', purpose=PURPOSE,
                    freeze_manifest=FREEZE_MANIFEST)
    expected['environment_limits']['battery_temp_min_c'] = None
    if config != expected:
        raise InvalidObservation('temperature_amendment_exceeds_approved_changes')
    helper = Path(__file__).resolve().relative_to(ROOT).as_posix()
    if receipt.get('files_sha256', {}).get(helper) != sha_file(__file__):
        raise InvalidObservation('temperature_conditions_helper_not_frozen')


def parse_device_conditions(battery, thermal, policy):
    def scalar(name):
        values = re.findall(r'(?m)^\s*' + re.escape(name) + r':\s*(\S+)\s*$', battery)
        if len(values) != 1:
            raise InvalidObservation('unknown_battery_' + name)
        return values[0]

    def integer(name):
        value = scalar(name)
        if not re.fullmatch(r'-?\d+', value):
            raise InvalidObservation('invalid_battery_' + name)
        try:
            return int(value)
        except (ValueError, OverflowError) as error:
            raise InvalidObservation('invalid_battery_' + name) from error

    try:
        temperature = integer('temperature') / 10
    except OverflowError as error:
        raise InvalidObservation('invalid_battery_temperature') from error
    if not math.isfinite(temperature):
        raise InvalidObservation('invalid_battery_temperature')
    result = {'battery_percent': integer('level'), 'battery_temperature_c': temperature,
              'usb_powered': scalar('USB powered') == 'true'}
    status = re.findall(r'(?m)^\s*Thermal Status:\s*(\d+)\s*$', thermal)
    if len(status) != 1:
        raise InvalidObservation('unknown_thermal_status')
    result['thermal_status'] = int(status[0])
    minimum = policy['battery_temp_min_c']
    if (not result['usb_powered'] or result['battery_percent'] < policy['battery_min_percent']
            or (minimum is not None and temperature < minimum)
            or temperature > policy['battery_temp_max_c']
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
