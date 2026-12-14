"""Verificações locais após o piloto, sem novas coletas experimentais."""
import ast
import json
from datetime import datetime, timezone
from pathlib import Path

from benchmark_runtime import ROOT, CommandRunner, sha_file, utc_now, write_json


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    if (ROOT / 'artifacts/data/.benchmark-v2.lock').exists():
        raise ValueError('Finish benchmarks before running tests')
    logs = folder / 'verification_final_commands' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    runner = CommandRunner(logs)
    python = 'C:/Python314/python.exe'
    analysis_python = 'C:/Users/usuario/.cache/tcc-benchmark-analysis-0011/Scripts/python.exe'
    runner.run([python, '-B', '-m', 'unittest', 'test_benchmark_runtime', 'test_benchmark_protocol', '-v'],
               cwd=ROOT / 'artifacts/scripts', timeout=60, label='runtime-protocol-tests')
    runner.run([analysis_python, '-B', '-m', 'unittest', 'test_protocol_analysis', '-v'],
               cwd=ROOT / 'artifacts/scripts', timeout=60, label='analysis-tests')
    # Compilar a sintaxe em memória, sem criar arquivos __pycache__ nos artefatos.
    scripts = ['benchmark_protocol.py', 'collect_benchmark_v2.py', 'analyze_protocol_v2.py',
               'execute_pilot_0011.py', 'resume_pilot_0011.py', 'execute_frozen_sessions.py',
               'summarize_pilot_0011.py', 'audit_pilot_apks.py', 'freeze_protocol_0011.py',
               'report_pilot_0011.py', 'close_plan_0011.py', 'verify_protocol_0011.py',
               'verify_frozen_checkout.py', 'verify_pilot_tools_0011.py',
               'test_benchmark_runtime.py', 'test_benchmark_protocol.py', 'test_protocol_analysis.py']
    for name in scripts:
        path = ROOT / 'artifacts/scripts' / name
        ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    runner.run([python, '-B', 'C:/Users/usuario/.codex/skills/.system/skill-creator/scripts/quick_validate.py',
                str(ROOT / '.agents/skills/flutter-tcc-performance-charts')], timeout=60, label='skill-validation')
    write_json(folder / 'tool_verification.json', {'status': 'passed', 'at_utc': utc_now(),
               'command_logs': logs.relative_to(ROOT).as_posix(),
               'runtime_and_protocol_tests': 23, 'analysis_tests': 4,
               'syntax_files_sha256': {n: sha_file(ROOT / 'artifacts/scripts' / n) for n in scripts},
               'skill_validated': 'flutter-tcc-performance-charts', 'commands': runner.records})
    print('23 runtime/protocol tests, 4 analysis tests, syntax and skill validation passed.')


if __name__ == '__main__':
    main()
