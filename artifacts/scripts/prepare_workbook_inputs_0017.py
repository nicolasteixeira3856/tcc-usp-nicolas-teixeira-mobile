"""Convert the audited APK CSV to a typed JSON input, without editing a workbook."""
from pathlib import Path
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'artifacts/data/refactor/0017/apk-01/apk_artifacts.csv'
OUTPUT = ROOT / 'artifacts/data/refactor/0017/workbook-01/apk_artifacts_input.json'


def main():
    with SOURCE.open(encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for key in ['apk_bytes', 'entry_count', 'unaccounted_bytes']:
            row[key] = int(row[key])
        row['apk_mb'] = float(row['apk_mb'])
        for key in ['warmup', 'included_in_final_build']:
            value = row[key].lower()
            if value not in {'true', 'false', ''}:
                raise ValueError(f'Invalid boolean {key}={value}')
            row[key] = None if value == '' else value == 'true'
    if len(rows) != 52:
        raise ValueError('Expected the 52 audited APK artifacts')
    result = {
        'source_csv': SOURCE.relative_to(ROOT).as_posix(),
        'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        'artifacts': rows,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': OUTPUT.relative_to(ROOT).as_posix(), 'artifacts': len(rows)}))


if __name__ == '__main__':
    main()
