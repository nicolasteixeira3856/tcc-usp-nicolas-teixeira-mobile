"""Verifica a entrega de 0011 sem executar benchmarks nem alterar evidência anterior."""
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

from benchmark_runtime import ROOT, experiment_hashes, sha_file, utc_now, write_json
from collect_benchmark_v2 import checked_config, app_hashes


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    initial = json.loads((folder / 'initial_state.json').read_text(encoding='utf-8'))
    frozen = json.loads((folder / 'frozen_manifest.json').read_text(encoding='utf-8'))
    if frozen['code_sha256'] != experiment_hashes():
        raise ValueError('Frozen experiment changed')
    for metric in ['build', 'cold-start', 'memory', 'navigation']:
        config = checked_config(ROOT / f'docs/benchmarks/protocol_v2/{metric}.json', 'final')
        if config.get('memory_diagnostic_later_seconds', 0):
            raise ValueError('Diagnostic in final config')
        if not 8 <= len(config['session_ids']) <= 12:
            raise ValueError('Sample outside registered resource bound')
    prior = json.loads((ROOT / 'artifacts/data/refactor/0010/prepared_apps.json').read_text(encoding='utf-8'))
    if prior['application_sha256'] != app_hashes():
        raise ValueError('App sources changed from validated 0010 state')
    preserved = 0
    for name, digest in initial['files'].items():
        historical = (name.startswith(('benchmarks/', 'artifacts/data/refactor/0010/', 'artifacts/data/manual-institucional/'))
                      or name in ['TCC_Nicolas_Teixeira.docx', 'Template TCC_PT.docx', 'docs/parity/research_scope.md',
                                  'docs/references/README.md', 'docs/references/evidence_matrix.md'])
        if historical:
            path = ROOT / name
            if not path.is_file() or sha_file(path) != digest:
                raise ValueError('Preexisting/historical content changed:' + name)
            preserved += 1
    device = json.loads((folder / 'device_session.json').read_text(encoding='utf-8'))
    if not device['restored']:
        raise ValueError('Outer device setting not restored')
    final = list((folder / 'runs/final').glob('*/batch.json'))
    if final:
        raise ValueError('0011 unexpectedly contains final batches')
    plan = ROOT / 'docs/refactor/completed/0011-validar-piloto-e-congelar-protocolo.md'
    if not plan.is_file() or 'status: "Concluído"' not in plan.read_text(encoding='utf-8'):
        raise ValueError('Plan not archived as completed')
    if not (ROOT / 'docs/refactor/0012-recoletar-build-tamanho-e-composicao.md').is_file():
        raise ValueError('Next input path does not exist')
    # Links locais das entradas alteradas; destinos de exemplos em código ficam fora.
    names = ['README.md', 'AGENTS.md', 'docs/refactor/README.md', 'docs/refactor/completed/README.md',
             'docs/benchmarks/README.md', 'docs/benchmarks/benchmark_roadmap.md', 'docs/benchmarks/protocol_v2.md',
             'docs/benchmarks/protocol_v2_analysis.md', 'docs/benchmarks/protocol_v2_execution.md',
             'docs/benchmarks/execution_checklist_v2.md', 'docs/benchmarks/raw_data_schema_v2.md',
             'artifacts/data/refactor/0011/README.md', 'artifacts/data/refactor/0011/pilot_report.md',
             '.agents/skills/flutter-tcc-performance-charts/SKILL.md']
    names += ['docs/architecture/architecture_diagrams.md', 'docs/architecture/diagram_export_guide.md']
    broken = []
    for name in names:
        path = ROOT / name; text = path.read_text(encoding='utf-8')
        text = re.sub(r'```.*?```', '', text, flags=re.S)
        for target in re.findall(r'\]\(([^)]+)\)', text):
            target = target.split('#')[0]
            if not target or '://' in target or target.startswith(('mailto:', 'app:')):
                continue
            if not (path.parent / unquote(target)).resolve().exists():
                broken.append({'file': name, 'target': target})
    if broken:
        raise ValueError('Broken local links:' + json.dumps(broken))
    write_json(folder / 'delivery_verification.json', {'status': 'passed', 'at_utc': utc_now(),
               'freeze_manifest_sha256': sha_file(folder / 'frozen_manifest.json'),
               'preexisting_or_historical_files_preserved': preserved, 'app_sources_unchanged_from_0010': True,
               'checked_entry_files': names, 'device_setting_restored': device['original_stay_on_while_plugged_in'],
               'final_batches_in_0011': 0, 'next_plan': 'docs/refactor/0012-recoletar-build-tamanho-e-composicao.md'})
    print('0011 delivery verified; historical files, preexisting edits and app sources preserved.')


if __name__ == '__main__':
    main()
