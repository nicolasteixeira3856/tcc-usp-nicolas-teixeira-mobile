"""Materializa o congelamento após a validação piloto, sem coletar observações finais."""
import json
from pathlib import Path
import shutil
import subprocess

from benchmark_runtime import ROOT, experiment_hashes, sha_file, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    receipt_path = folder / 'frozen_manifest.json'
    if receipt_path.exists():
        raise SystemExit('Freeze already exists; never overwrite a frozen protocol.')
    pilot_path = folder / 'pilot_validation.json'
    pilot = json.loads(pilot_path.read_text(encoding='utf-8'))
    if pilot['status'] != 'passed' or pilot['code_sha256'] != experiment_hashes():
        raise ValueError('Pilot missing or code changed')
    config_dir = ROOT / 'docs/benchmarks/protocol_v2'
    config_dir.mkdir(exist_ok=True)
    prepared = json.loads((ROOT / 'artifacts/data/refactor/0010/prepared_apps.json').read_text(encoding='utf-8'))
    apk_dir = folder / 'frozen_apks'; apk_dir.mkdir(exist_ok=False)
    for variant, apk in prepared['apps'].items():
        source = ROOT / apk['path']; destination = apk_dir / (variant + '.apk')
        if sha_file(source) != apk['sha256']:
            raise ValueError('Validated APK changed')
        shutil.copyfile(source, destination)
        apk.update(origin_path=apk['path'], path=destination.relative_to(ROOT).as_posix())
    prepared.update(frozen_at_utc=utc_now(), origin='0010 validated APKs; same fixed pair in all 0011 runtime pilots; copies are not new builds.')
    write_json(folder / 'frozen_apps.json', prepared)
    configurations = []
    for metric, result in pilot['sample_sizes'].items():
        config = json.loads((folder / f'pilot_v2_{metric}.json').read_text(encoding='utf-8'))
        config.pop('memory_diagnostic_later_seconds', None)
        config.update(protocol_version='2.0.0', status='frozen', purpose='Coleta final previamente registrada em 0011',
                      session_ids=[f'{metric}-v2-s{i:02d}' for i in range(1, result['chosen']['sessions'] + 1)],
                      session_idle_seconds=60, analysis_versions={'scipy': '1.18.1', 'numpy': '2.5.2'},
                      frozen_code_sha256=pilot['code_sha256'],
                      pilot_validation_path=pilot_path.relative_to(ROOT).as_posix(), pilot_validation_sha256=sha_file(pilot_path),
                      freeze_manifest=receipt_path.relative_to(ROOT).as_posix(),
                      final_gate='Manifesto vincula configuração, fontes, snapshot, piloto, análise e calendário; não editar após congelar.',
                      invalid_policy='Tentativas fixas, sem reposição automática; sessão incompleta fora da inferência primária, tudo preservado.',
                      sample_size_decision=result, minimum_complete_sessions_for_primary_ci=6,
                      complements_0016='not_selected', composition_diagnostic='0012: one release arm64 analyze-size build per variant, same four defines, excluded from timing series')
        path = config_dir / f'{metric}.json'
        if path.exists():
            raise ValueError('Final config exists; preserve it')
        write_json(path, config); configurations.append(path)
    # Referências de entrada são cópias de consulta por hash; não alterar os originais/preexistências.
    inputs = folder / 'reference_inputs'; inputs.mkdir(exist_ok=True)
    correspondence = []
    for name in ['docs/references/refactor_method_and_claims.md', 'artifacts/data/refactor/0004/statistical_review.md']:
        original = ROOT / name; destination = inputs / original.name
        if destination.exists():
            raise ValueError('Reference snapshot already exists')
        shutil.copyfile(original, destination)
        correspondence.append({'source': name, 'copy': destination.relative_to(ROOT).as_posix(), 'sha256': sha_file(original)})
    write_json(inputs / 'manifest.json', correspondence)
    fixed_names = [
        'docs/benchmarks/protocol_v2_analysis.md', 'docs/benchmarks/protocol_v2_execution.md',
        'docs/benchmarks/raw_data_schema_v2.md', 'docs/benchmarks/execution_checklist_v2.md',
        'artifacts/scripts/analyze_protocol_v2.py', 'artifacts/scripts/execute_frozen_sessions.py',
        'artifacts/scripts/execute_pilot_0011.py', 'artifacts/scripts/summarize_pilot_0011.py',
        'artifacts/scripts/resume_pilot_0011.py',
        'artifacts/scripts/freeze_protocol_0011.py',
        'artifacts/scripts/audit_pilot_apks.py',
        'artifacts/scripts/report_pilot_0011.py',
        'artifacts/scripts/test_benchmark_runtime.py',
        'artifacts/scripts/test_benchmark_protocol.py',
        'artifacts/scripts/test_protocol_analysis.py',
        'artifacts/data/refactor/0011/pilot_design.json', 'artifacts/data/refactor/0011/pilot_design_receipt.json',
        'artifacts/data/refactor/0011/pilot_design_v2.json', 'artifacts/data/refactor/0011/pilot_design_v2_receipt.json',
        'artifacts/data/refactor/0011/pilot_execution_v2.json',
        'artifacts/data/refactor/0011/pilot_setup_recovery.json', 'artifacts/data/refactor/0011/pilot_execution_v2_resume1.json',
        'artifacts/data/refactor/0011/pilot_setup_recovery_2.json', 'artifacts/data/refactor/0011/pilot_execution_v2_resume2.json',
        'artifacts/data/refactor/0011/analysis_requirements.txt', 'artifacts/data/refactor/0011/inventory.json',
        'artifacts/data/refactor/0011/frozen_apps.json',
        'artifacts/data/refactor/0011/pilot_report.md', 'artifacts/data/refactor/0011/parity_and_apk_audit.json',
        'artifacts/data/refactor/0011/tool_verification.json',
        'artifacts/data/refactor/0011/memory_stability_diagnostic.json',
        'artifacts/data/refactor/0011/apk_pilot_stability.json',
        'artifacts/data/refactor/0011/manual_interventions.md',
        'artifacts/data/refactor/0011/sources_consulted.json',
        'artifacts/data/refactor/0011/inventory_completion.json',
    ]
    paths = configurations + [ROOT / n for n in fixed_names] + [pilot_path] + list(inputs.iterdir())
    paths += [folder / f'analysis_{metric}.json' for metric in pilot['sample_sizes']]
    paths += [ROOT / name for name in pilot['pilot_batches_sha256']]
    for name in ['inventory_completion_commands', 'java_inventory_commands']:
        paths += list((folder / name).glob('*'))
    missing = [p.relative_to(ROOT).as_posix() for p in paths if not p.is_file()]
    if missing:
        raise ValueError('Required freeze inputs missing: ' + ', '.join(missing))
    paths += list((ROOT / 'artifacts/data/benchmark_inputs/dummyjson-v1').rglob('*'))
    # Git deve recriar os bytes realmente executados, inclusive os finais de linha
    # mistos entre arquivos (Dart CRLF, coletores/lockfiles LF) deste Windows.
    attributes = ROOT / '.gitattributes'
    existing = attributes.read_text(encoding='utf-8') if attributes.exists() else ''
    if '# BEGIN protocol-2.0.0 byte reproduction' in existing:
        raise ValueError('EOL rules already exist; review rather than duplicate')
    rules, eol_policy = [], {}
    for path in sorted(set(paths + [ROOT / name for name in experiment_hashes()])):
        if not path.is_file() or path.is_relative_to(folder):
            continue  # o dossiê já preserva bytes por * -text.
        content = path.read_bytes()
        try:
            content.decode('utf-8')
        except UnicodeDecodeError:
            continue
        if b'\0' in content:
            continue
        lf, crlf = content.count(b'\n'), content.count(b'\r\n')
        style = 'crlf' if lf and lf == crlf else 'lf' if crlf == 0 else 'mixed'
        name = path.relative_to(ROOT).as_posix()
        rules.append('/' + name + (' -text' if style == 'mixed' else ' text eol=' + style))
        eol_policy[name] = style
    attributes.write_text(existing.rstrip() + '\n# BEGIN protocol-2.0.0 byte reproduction\n/.gitattributes text eol=lf\n'
                          + '\n'.join(rules) + '\n# END protocol-2.0.0 byte reproduction\n', encoding='utf-8', newline='\n')
    write_json(folder / 'frozen_eol_policy.json', eol_policy)
    paths += [attributes, folder / '.gitattributes', folder / 'frozen_eol_policy.json']
    files = {p.relative_to(ROOT).as_posix(): sha_file(p) for p in paths if p.is_file()}
    receipt = {'status': 'frozen', 'protocol_version': '2.0.0', 'created_at_utc': utc_now(),
               'git_head_at_freeze': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
               'git_note': 'HEAD is context before the 0011 commit; code_sha256 identifies exact executed bytes, including uncommitted collector changes.',
               'code_sha256': experiment_hashes(), 'files_sha256': files,
               'pilot_validation_sha256': sha_file(pilot_path), 'snapshot_sha256': pilot['snapshot_sha256'],
               'metrics': list(pilot['sample_sizes']), 'runtime_mode': 'release', 'complements_0016': 'not_selected',
               'final_observations_collected_in_0011': 0,
               'analysis': 'Equal-weight session mean paired differences; pointwise t CI; no practical margin/TOST/noninferiority.',
               'authorization': 'Freeze permits technical validation, not automatic execution of later plans.'}
    write_json(receipt_path, receipt)
    from collect_benchmark_v2 import checked_config
    for path in configurations:
        checked_config(path, 'final')
    write_json(folder / 'freeze_verification.json', {'status': 'passed', 'at_utc': utc_now(),
               'freeze_manifest_sha256': sha_file(receipt_path), 'configurations_checked': [p.relative_to(ROOT).as_posix() for p in configurations],
               'final_observations_collected': 0})
    print('Protocol 2.0.0 frozen; all four final configurations accepted without collecting data.')


if __name__ == '__main__':
    main()
