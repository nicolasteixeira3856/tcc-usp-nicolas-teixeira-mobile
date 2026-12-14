"""Build and verify a portable, offline numerical reproduction kit for 0022.

Only reads project inputs, writes a new ZIP and its receipts, and executes the
numeric reprocessor in a separate extracted temporary directory. No Office,
Flutter, ADB, network, new benchmarks, application sources or APK binaries.
"""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def script_imports(stems):
    """Record recursive local imports; retain originals only as provenance."""
    todo, found, edges = list(stems), set(), {}
    while todo:
        stem = todo.pop()
        if stem in found:
            continue
        path = ROOT / f'artifacts/scripts/{stem}.py'
        if not path.exists():
            continue
        found.add(stem)
        imports = set()
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.add((node.module or '').split('.')[0])
        local = sorted(name for name in imports if (ROOT/f'artifacts/scripts/{name}.py').exists())
        edges[stem] = {'local_imports': local,
                       'standard_or_installed_imports': sorted(imports-set(local))}
        todo.extend(local)
    return sorted(found), edges


def package(output, python):
    target = output/'reproduction-numerical.zip'
    receipt_path = output/'reproduction-package.json'
    verify_dir = output/'reproduction-check'
    for destination in (target, receipt_path, verify_dir):
        if destination.exists():
            raise FileExistsError(f'Refusing to replace existing package evidence: {destination}')
    output.mkdir(parents=True, exist_ok=True)
    payload, roles, source_hashes = {}, defaultdict(set), {}

    def add(rel, role, expected=None):
        path = (ROOT/rel).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError(f'Source outside project: {rel}')
        key = path.relative_to(ROOT).as_posix()
        if key not in payload:
            payload[key] = path.read_bytes()
            source_hashes[key] = sha_bytes(payload[key])
        if expected and source_hashes[key] != expected:
            raise ValueError(f'Expected historical digest differs: {key}')
        roles[key].add(role)

    base = 'artifacts/data/refactor/0017/analysis-01'
    with (ROOT/base/'observations.csv').open(encoding='utf-8-sig', newline='') as stream:
        observations = list(csv.DictReader(stream))
    for row in observations:
        for field, role in [('raw', 'primary_measurement_stdout'), ('command', 'primary_command_receipt'),
                            ('observation', 'original_observation_receipt'), ('batch', 'batch_context'),
                            ('configuration', 'executed_configuration'), ('source_campaign', 'campaign_context')]:
            add(row[field+'_path'], role, row[field+'_sha256'])
    primary_count = len(payload)
    primary_bytes = sum(len(data) for data in payload.values())
    for name in ('observations.csv', 'pairs.csv', 'sessions.csv', 'summary.json', 'summary_table.csv',
                 'apk_observations.csv', 'data_dictionary.json', 'execution.json', 'sources_sha256.json'):
        add(base+'/'+name, 'published_0017_derivative_or_provenance')
    for rel in ('artifacts/data/refactor/0017/apk-01/apk_artifacts.csv',
                'artifacts/data/refactor/0017/apk-01/apk_entries.csv',
                'artifacts/data/refactor/0017/apk-01/runtime_composition.csv',
                'artifacts/data/refactor/0017/apk-01/diagnostic_arm64_composition.csv',
                'artifacts/data/refactor/0017/apk-01/apk_analysis.json',
                'artifacts/data/refactor/0017/workbook-01/chart_map.json'):
        add(rel, 'audited_apk_inventory_or_chart_map_no_binaries')
    for rel in ('artifacts/data/refactor/0011/frozen_manifest.json',
                'artifacts/data/refactor/0011/frozen_apps.json',
                'artifacts/data/refactor/0011/analysis_requirements.txt',
                'artifacts/data/refactor/0012/assisted-preparation/frozen_manifest.json',
                'artifacts/data/refactor/0023/temperature-amendment/frozen_manifest.json',
                'artifacts/data/refactor/0023/recovery_manifest.json',
                'artifacts/data/refactor/0023/audit-conditions-01/combined_manifest.json'):
        add(rel, 'frozen_provenance_manifest')
    for rel in ('docs/benchmarks/protocol_v2.md', 'docs/benchmarks/protocol_v2_analysis.md',
                'docs/benchmarks/protocol_v2_1_amendment.md', 'docs/benchmarks/temperature_0023_amendment.md',
                'docs/benchmarks/statistical_analysis_v2_final.md', 'docs/benchmarks/methodology_v2_final.md'):
        add(rel, 'scientific_rules_and_published_interpretation')
    add('artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx',
        'published_workbook_cached_chart_inputs_numeric_comparison_no_office')
    original_stems, import_graph = script_imports(['analyze_campaign_0017', 'analyze_apk_0017'])
    for stem in original_stems:
        add(f'artifacts/scripts/{stem}.py', 'original_analysis_import_closure_provenance_only')
    add('artifacts/scripts/reproduce_numerical_0022.py', 'portable_entrypoint')
    add('artifacts/scripts/package_reproduction_0022.py', 'package_builder_provenance_requires_full_repository')

    imports = {'portable_entrypoint': 'artifacts/scripts/reproduce_numerical_0022.py',
               'portable_local_project_imports': [],
               'portable_external_dependencies': {'python': '3.14.5', 'numpy': '2.5.2', 'scipy': '1.18.1'},
               'original_analyzers': ['analyze_campaign_0017', 'analyze_apk_0017'],
               'original_local_import_closure': original_stems, 'import_graph': import_graph,
               'warning': 'Original analyzers require evidence and APKs not bundled here; do not use as the kit entrypoint.'}
    payload['IMPORTS.json'] = (json.dumps(imports, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
    roles['IMPORTS.json'].add('generated_dependency_map')
    original_sources = load(ROOT/base/'sources_sha256.json')
    omitted = {rel: info for rel, info in original_sources.items() if rel not in payload}
    payload['OMITTED_ORIGINAL_SOURCES.json'] = (json.dumps({
        'scope': 'Sources consumed by original 0017 analyzer but not part of this numerical kit.',
        'original_source_count': len(original_sources), 'omitted_count': len(omitted),
        'files': omitted, 'all_52_apk_inventory': 'artifacts/data/refactor/0017/apk-01/apk_artifacts.csv',
        'binary_apks_included': 0, 'reason': 'No binary reauditing, full collector validation or new acquisitions in this kit.'
    }, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
    roles['OMITTED_ORIGINAL_SOURCES.json'].add('generated_explicit_omissions')
    payload['requirements-numerical.txt'] = b'numpy==2.5.2\nscipy==1.18.1\n'
    roles['requirements-numerical.txt'].add('generated_dependency_pins_python_3.14.5_required')

    readme = f'''# Reprodução numérica offline do TCC

**Modularização em Flutter: arquitetura e desempenho de aplicações móveis**

Este kit reproduz os números da campanha final a partir dos recibos e saídas
textuais preservados. Não executa novos benchmarks, não acessa o telefone, não
instala aplicativos e não abre Word ou Excel. Não transmite arquivos pela rede.

## Executar

1. Extraia todo o ZIP, preservando os diretórios relativos.
2. Use um ambiente já preparado com **Python 3.14.5, NumPy 2.5.2 e SciPy 1.18.1**.
   As versões estão em `requirements-numerical.txt`. Bibliotecas e instaladores
   não estão incluídos. Em máquina isolada, prepare previamente os pacotes/wheels
   compatíveis; a execução abaixo é offline e não instala dependências.
3. Na raiz extraída, execute:

```text
python -B artifacts/scripts/reproduce_numerical_0022.py --output reproduction-output
```

O destino deve ser novo. O programa recusa sobrescrever resultados, valida os
hashes de todos os arquivos do kit e para se encontrar divergência, entrada
ausente ou versão diferente. Não execute os scripts de coleta contidos na pasta
de proveniência. O ponto de entrada acima não importa módulos locais de coleta.

## O que é refeito

- Extração dos 432 valores dos logs/recibos: nanossegundos de build, `TotalTime`,
  PSS em KiB e marcos de navegação em microssegundos.
- Conversão de unidades, 216 pares incluindo aquecimentos, 144 pares retidos e
  40 médias de sessão; verificação da janela anterior ao HTTP em navegação.
- Médias, medianas, desvios padrão amostrais, quartis inclusivos, extremos e
  amplitudes interquartis, por variante e para diferenças pareadas.
- ICs pontuais de 95% por sessão, razões descritivas, diagnósticos por ordem,
  retirada de uma sessão por vez e blocos cronológicos adjacentes, conforme o
  protocolo. Não são introduzidos novos testes ou margens práticas.
- Números que alimentam os gráficos de pares e médias por sessão/IC e as tabelas
  de APK. `figures_numerical.csv` contém valores, sem prometer reproduzir o layout
  de gráficos, DOCX ou PDF. A planilha editável publicada é incluída para conferir
  diretamente os caches numéricos dos dez gráficos contra o recálculo. O kit não
  recalcula Excel nem repete a verificação de editabilidade e aparência.
- Tamanhos dos APKs a partir dos recibos originais e somas da composição auditada.
  **Os APKs não estão incluídos:** o kit não reabre binários, verifica assinaturas,
  reconstrói compilação nem reafirma sua identidade por nova leitura física.

Os resultados são confrontados com os derivados de 0017. O arquivo
`reproduction-report.json` registra os números de comparações, versões,
limitações e hashes dos resultados efetivamente produzidos.

## Conteúdo e proveniência

O núcleo de entradas contém **{primary_count} arquivos / {primary_bytes:,} bytes**:
logs primários, recibos de comando e observação, lotes, cinco configurações
executadas e dois estados de campanha. Os CSVs e resumos de 0017 são derivados
usados para seleção explícita e confronto, não substitutos silenciosos dos logs.
APKs são representados por recibos e inventário dos 52 artefatos, com caminhos,
tamanhos e hashes. O hash do snapshot identifica a massa experimental, mas suas
84 imagens e todos os diagnósticos de ambiente não são necessários a esse cálculo
e não estão neste kit. A validade de aquisição continua sustentada pelas auditorias
completas no repositório principal.

`MANIFEST.json` enumera caminho, tamanho, hash e papel de cada arquivo incluído,
exceto sua própria autorreferência. O recibo externo do pacote registra também
o hash do manifesto e do ZIP. `OMITTED_ORIGINAL_SOURCES.json` lista explicitamente
fontes exigidas pela auditoria original que não foram incluídas. Links dos
documentos históricos podem apontar para esses materiais externos ao kit.

Os scripts originais de 0017 e sua cadeia recursiva de **{len(original_stems)} módulos
locais** permanecem para consulta em `artifacts/scripts/`; sua árvore está em
`IMPORTS.json`. Eles exigem o repositório completo, incluindo APKs e outras fontes,
e não são o ponto de entrada portátil. O reprodutor numérico novo é independente
e usa apenas biblioteca padrão, NumPy/SciPy e arquivos deste kit.

## Limites preservados

Os quatro ICs incluem zero, sem provar equivalência ou ausência de penalidade
material. O PSS de 74,971136 MB permanece na amostra, com forte influência e
aproximação normal incerta. A espera fixa não demonstrou platô. Navegação mantém
dois períodos e duas condições térmicas, sem efeito causal isolado atribuído à
temperatura. O cenário foi um host e um Android físico, sem generalização para
todos os aplicativos Flutter. Resultados desfavoráveis não foram removidos.

Este kit facilita revisão e reprodução analítica local. Contém identificadores
técnicos originais dos recibos; não foi publicado ou enviado automaticamente.
'''
    payload['README_REPRODUCAO.md'] = readme.encode('utf-8')
    roles['README_REPRODUCAO.md'].add('generated_portable_instructions')
    manifest = {'schema_version': 1, 'plan': '0022',
                'scope': 'Portable numerical re-extraction and comparison; no new acquisition or binary APK auditing.',
                'created_at_utc': datetime.now(timezone.utc).isoformat(),
                'manifest_self_reference_excluded': True,
                'files': {name: {'sha256': sha_bytes(data), 'bytes': len(data), 'roles': sorted(roles[name])}
                          for name, data in sorted(payload.items())}}
    payload['MANIFEST.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode('utf-8')

    # A single managed, resolved temporary root is used for both preparation and
    # extraction. TemporaryDirectory cleanup is confined to that verified root.
    with tempfile.TemporaryDirectory(prefix='tcc-0022-numeric-') as temp:
        temporary = Path(temp).resolve()
        if not temporary.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise ValueError('Temporary cleanup root escaped the intended temp directory')
        bundle = temporary/'reproduction-numerical.zip'
        with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, data in sorted(payload.items()):
                archive.writestr(name, data)
        extraction = temporary/'extracted'
        extraction.mkdir()
        with zipfile.ZipFile(bundle) as archive:
            bad = archive.testzip()
            if bad:
                raise ValueError('ZIP CRC failed: '+bad)
            for info in archive.infolist():
                destination = (extraction/info.filename).resolve()
                if not destination.is_relative_to(extraction.resolve()):
                    raise ValueError('Unsafe archive path: '+info.filename)
            archive.extractall(extraction)
        result_dir = temporary/'recomputed'
        command = [str(python), '-I', '-B', '-X', 'utf8',
                   str(extraction/'artifacts/scripts/reproduce_numerical_0022.py'), '--output', str(result_dir)]
        process = subprocess.run(command, cwd=extraction, capture_output=True, text=True,
                                 encoding='utf-8', timeout=120)
        if process.returncode:
            failure = {'status': 'failed', 'command': command, 'returncode': process.returncode,
                       'stdout': process.stdout, 'stderr': process.stderr,
                       'created_at_utc': datetime.now(timezone.utc).isoformat()}
            failure_path = output/('reproduction-preparation-failure-'+datetime.now(timezone.utc).strftime('%H%M%S')+'.json')
            failure_path.write_text(json.dumps(failure, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            print(json.dumps(failure, ensure_ascii=False, indent=2))
            raise RuntimeError('Isolated reproduction failed; no final ZIP published')
        shutil.copytree(result_dir, verify_dir)
        shutil.copyfile(bundle, target)
        reproduction = load(verify_dir/'reproduction-report.json')
        receipt = {'schema_version': 1, 'plan': '0022', 'status': 'passed',
                   'created_at_utc': datetime.now(timezone.utc).isoformat(),
                   'package_path': target.relative_to(ROOT).as_posix(),
                   'package_sha256': sha_bytes(target.read_bytes()), 'package_bytes': target.stat().st_size,
                   'uncompressed_bytes': sum(len(d) for d in payload.values()),
                   'entry_count': len(payload), 'binary_apks_included': 0,
                   'primary_selection_files': primary_count, 'primary_selection_bytes': primary_bytes,
                   'original_analyzer_recursive_modules': original_stems,
                   'numerical_comparisons_passed': reproduction['numeric_comparisons'],
                   'isolated_execution': {'command': command, 'cwd': str(extraction),
                                          'returncode': process.returncode, 'stdout': process.stdout,
                                          'stderr': process.stderr, 'root_under_verified_temporary_directory': True,
                                          'temporary_directory_removed_after_exit': True},
                   'all_zip_entries_sha256': {name: {'sha256': sha_bytes(data), 'bytes': len(data)}
                                              for name, data in sorted(payload.items())},
                   'source_payload_sha256': source_hashes,
                   'verification_report_sha256': sha_bytes((verify_dir/'reproduction-report.json').read_bytes()),
                   'limitations': reproduction['limitations']}
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k: receipt[k] for k in ('status', 'package_path', 'package_sha256',
                    'package_bytes', 'uncompressed_bytes', 'entry_count', 'numerical_comparisons_passed')},
                    ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/data/refactor/0022')
    parser.add_argument('--python', type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    package(args.output.resolve(), args.python.resolve())
