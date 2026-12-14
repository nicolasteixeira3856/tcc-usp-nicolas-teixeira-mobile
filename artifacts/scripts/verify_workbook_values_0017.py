"""Compare saved workbook values to the immutable plan 0017 analysis inputs."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import posixpath
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workbook', type=Path, default=ROOT / 'artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/data/refactor/0017/workbook-01/serialized_values_check.json')
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve previous receipt; choose another output path')
    with zipfile.ZipFile(args.workbook) as archive:
        shared = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            shared = [''.join(t.text or '' for t in node.findall('.//s:t', NS))
                      for node in ET.fromstring(archive.read('xl/sharedStrings.xml')).findall('s:si', NS)]
        relations = {e.attrib['Id']: e.attrib['Target'] for e in ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        sheet_paths = {}
        for node in ET.fromstring(archive.read('xl/workbook.xml')).findall('.//s:sheet', NS):
            target = relations[node.attrib[f'{{{REL}}}id']]
            sheet_paths[node.attrib['name']] = target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/' + target)

        def cells(name):
            result = {}
            for cell in ET.fromstring(archive.read(sheet_paths[name])).findall('.//s:c', NS):
                value = cell.find('s:v', NS)
                if cell.attrib.get('t') == 'inlineStr':
                    parsed = ''.join(t.text or '' for t in cell.findall('.//s:t', NS))
                elif value is None:
                    parsed = None
                elif cell.attrib.get('t') == 's':
                    parsed = shared[int(value.text)]
                elif cell.attrib.get('t') in ('str', 'e'):
                    parsed = value.text
                else:
                    parsed = float(value.text)
                result[cell.attrib['r']] = parsed
            return result

        obs, pairs, sessions, apk = [cells(s) for s in ['Observações', 'Pares', 'Sessões', 'Artefatos APK']]
        for i, item in enumerate(read_json('artifacts/data/refactor/0017/analysis-01/observations.json'), 2):
            assert obs[f'D{i}'] == item['run_id']
            assert abs(obs[f'J{i}'] - item['raw_value']) < 1e-9
            assert abs(obs[f'M{i}'] - item['value']) < 1e-9
        for i, item in enumerate(read_json('artifacts/data/refactor/0017/analysis-01/pairs.json'), 2):
            assert pairs[f'B{i}'] == item['session'] and pairs[f'C{i}'] == item['pair_id']
            for col, key in [('K', 'single'), ('L', 'multi'), ('M', 'difference_multi_minus_single')]:
                assert abs(pairs[f'{col}{i}'] - item[key]) < 1e-9
        by_session = {s['session']: s for s in read_json('artifacts/data/refactor/0017/analysis-01/sessions.json')}
        for i in range(2, 42):
            assert abs(sessions[f'G{i}'] - by_session[sessions[f'B{i}']]['paired_difference_mean']) < 1e-9
        for i, item in enumerate(read_json('artifacts/data/refactor/0017/workbook-01/apk_artifacts_input.json')['artifacts'], 2):
            assert apk[f'A{i}'] == item['artifact_id'] and apk[f'G{i}'] == item['apk_bytes']
            assert apk[f'I{i}'] == item['apk_sha256']
            assert abs(apk[f'H{i}'] - item['apk_mb']) < 1e-9
        chart_parts = [f for f in archive.namelist() if PurePosixPath(f).parent.name == 'charts' and PurePosixPath(f).name.startswith('chart') and f.endswith('.xml')]
        assert len(chart_parts) == 10
    receipt = {
        'status': 'passed', 'output_sha256': hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        'observations_compared': 432, 'pairs_compared': 216, 'sessions_compared': 40,
        'apk_artifacts_compared': 52, 'native_chart_parts': chart_parts, 'tolerance': 1e-9,
        'scope': 'Read-only saved OOXML value comparison. Native rendering and edit behavior require independent Excel/Word checks.',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in receipt.items() if k != 'native_chart_parts'}))


if __name__ == '__main__':
    main()
