"""Audita paridade das entradas e separa bytes executáveis do APK Signing Block."""
import hashlib
import json
import struct
import zipfile

from benchmark_runtime import ROOT, sha_file, utc_now, write_json
from collect_benchmark_v2 import app_hashes


def content_hash(value):
    return hashlib.sha256(value).hexdigest()


def inspect(path):
    data = path.read_bytes()
    eocd = data.rfind(b'PK\x05\x06')
    if eocd < 0:
        raise ValueError('ZIP end record absent')
    central = struct.unpack_from('<I', data, eocd + 16)[0]
    if data[central-16:central] != b'APK Sig Block 42':
        raise ValueError('APK signing block absent')
    length = struct.unpack_from('<Q', data, central-24)[0]
    start = central - length - 8
    if struct.unpack_from('<Q', data, start)[0] != length:
        raise ValueError('Signing block length mismatch')
    position = start + 8; blocks = {}
    while position < central - 24:
        size = struct.unpack_from('<Q', data, position)[0]
        if size < 4 or position + 8 + size > central - 24:
            raise ValueError('Invalid signing block item')
        key = hex(struct.unpack_from('<I', data, position+8)[0])
        blocks[key] = {'bytes': size - 4, 'sha256': content_hash(data[position+12:position+8+size])}
        position += 8 + size
    if position != central - 24:
        raise ValueError('Signing block boundary mismatch')
    with zipfile.ZipFile(path) as archive:
        entries = {item.filename: {'bytes': item.file_size, 'compressed_bytes': item.compress_size,
                   'sha256': content_hash(archive.read(item)), 'date_time': list(item.date_time)}
                   for item in archive.infolist() if not item.is_dir()}
    return {'path': path.relative_to(ROOT).as_posix(), 'bytes': len(data), 'sha256': content_hash(data),
            'entries': entries, 'signing_blocks': blocks,
            'before_signing_block_sha256': content_hash(data[:start]),
            'after_signing_block_sha256': content_hash(data[central:]),
            'signing_block_start': start, 'central_directory_offset': central}


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    output = folder / 'parity_and_apk_audit.json'
    if output.exists():
        raise SystemExit('Audit exists; preserve it')
    prepared = json.loads((ROOT / 'artifacts/data/refactor/0010/prepared_apps.json').read_text(encoding='utf-8'))
    if prepared['application_sha256'] != app_hashes():
        raise ValueError('Apps changed since 0010 validation')
    references, comparisons = {}, {}
    for variant, apk in prepared['apps'].items():
        reference = inspect(ROOT / apk['path'])
        if reference['sha256'] != apk['sha256']:
            raise ValueError('Runtime APK changed')
        references[variant] = reference; comparisons[variant] = []
        for path in sorted((folder / 'runs/pilot').glob('build-pilot2-*/batch.json')):
            batch = json.loads(path.read_text(encoding='utf-8'))
            for row in batch['observations']:
                if not row['valid'] or row['variant'] != variant:
                    continue
                current = inspect(ROOT / row['artifact']['path'])
                if current['sha256'] != row['apk_sha256']:
                    raise ValueError('Measured APK changed')
                comparisons[variant].append({'batch_id': batch['batch_id'], 'run_id': row['run_id'],
                    'path': current['path'], 'sha256': current['sha256'], 'bytes': current['bytes'],
                    'all_zip_entries_equal_to_runtime_apk': current['entries'] == reference['entries'],
                    'before_signing_block_equal': current['before_signing_block_sha256'] == reference['before_signing_block_sha256'],
                    'after_signing_block_equal': current['after_signing_block_sha256'] == reference['after_signing_block_sha256'],
                    'changed_block_ids': sorted(k for k in set(current['signing_blocks']) | set(reference['signing_blocks'])
                                               if current['signing_blocks'].get(k) != reference['signing_blocks'].get(k))})
    one, multi = (references[k]['entries'] for k in ['single_package', 'multi_package'])
    assets = sorted(n for n in set(one) | set(multi) if n.startswith('assets/flutter_assets/'))
    differences = [n for n in assets if one.get(n, {}).get('sha256') != multi.get(n, {}).get('sha256')]
    unexpected = [n for n in differences if n != 'assets/flutter_assets/NOTICES.Z']
    if unexpected:
        raise ValueError('Unexpected functional asset difference:' + str(unexpected))
    for variant, rows in comparisons.items():
        if len(rows) != 9 or any(not all(row[key] for key in [
                'all_zip_entries_equal_to_runtime_apk', 'before_signing_block_equal',
                'after_signing_block_equal']) for row in rows):
            raise ValueError('Rebuild content parity failed for ' + variant)
    write_json(output, {'status': 'passed', 'at_utc': utc_now(), 'app_sources_unchanged_from_0010': True,
               'prior_flutter_tests': {'single_package': 68, 'multi_package': 79, 'rerun_in_0011': False},
               'prior_test_basis': '147 tests from 0010; exact application source map unchanged. New physical pilot validates runtime boundaries.',
               'runtime_reference_apks': references, 'rebuild_comparisons': comparisons,
               'cross_variant_flutter_asset_differences': differences,
               'allowed_difference_basis': 'Legal dependency notices differ by packaging/tool dependencies, already documented in parity; not a visual asset.',
               'scope_limit': 'ZIP and signing-block inspection; no claim to decrypt or identify the implementation of block 0x504b4453 solely from its ID.',
               'format_source': 'https://source.android.com/docs/security/features/apksigning/v2'})
    print('APK payload/asset parity and signing-block variation audited.')


if __name__ == '__main__':
    main()
