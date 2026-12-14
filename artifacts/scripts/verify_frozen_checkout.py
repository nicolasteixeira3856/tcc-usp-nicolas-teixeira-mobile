"""Confere se o índice Git recria os bytes congelados sob os atributos de checkout."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from benchmark_runtime import ROOT, sha_file, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    receipt = json.loads((folder / 'frozen_manifest.json').read_text(encoding='utf-8'))
    expected = dict(receipt['files_sha256'], **receipt['code_sha256'])
    expected['artifacts/data/refactor/0011/frozen_manifest.json'] = sha_file(folder / 'frozen_manifest.json')
    for name in expected:
        if not (ROOT / name).resolve().is_relative_to(ROOT):
            raise ValueError('Path outside workspace')
    temporary_root = folder / 'checkout-validation'
    temporary_root.mkdir(exist_ok=True)
    if not temporary_root.resolve().is_relative_to(folder.resolve()):
        raise ValueError('Temporary checkout outside dossier')
    with tempfile.TemporaryDirectory(prefix='git-index-', dir=temporary_root) as temp:
        destination = Path(temp).resolve()
        if not destination.is_relative_to(temporary_root.resolve()):
            raise ValueError('Unexpected temporary target')
        result = subprocess.run(['git', 'checkout-index', '--force', '--stdin', '-z',
                                 '--prefix=' + destination.as_posix() + '/'],
                                cwd=ROOT, input=('\0'.join(expected) + '\0').encode('utf-8'),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError(result.stderr.decode('utf-8', errors='replace'))
        mismatches = [name for name, digest in expected.items()
                      if not (destination / name).is_file() or sha_file(destination / name) != digest]
    if mismatches:
        raise ValueError('Checkout byte mismatch:' + json.dumps(mismatches))
    write_json(folder / 'git_checkout_verification.json', {'status': 'passed', 'at_utc': utc_now(),
               'files_checked': len(expected), 'source': 'staged Git index + working-tree .gitattributes',
               'freeze_manifest_sha256': sha_file(folder / 'frozen_manifest.json')})
    print('Staged Git checkout reproduces all frozen bytes.')


if __name__ == '__main__':
    main()
