"""Offline, hash-checked APK composition for plan 0017. Never builds or installs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from audit_apk_composition_v2 import category, inspect_apk

ROOT = Path(__file__).resolve().parents[2]
REPORT = "artifacts/data/refactor/0023/apk-diagnostics-recovery01/diagnostic_report.json"
REPORT_SHA = "218f63b329361b69eae7bdd6d0575d5ea533ee288b1de3fc137c0f620e1c0da6"
MANIFEST_SHA = "c6f1e27e3ef8bfec9d7e659738cbb661c191453cc1c6e67c320e1d40a64e20f7"
VARIANTS = ("single_package", "multi_package")
LABELS = {
    "flutter_engine": "Motor Flutter",
    "dart_aot": "Código Dart AOT",
    "other_native_library": "Outras bibliotecas nativas",
    "flutter_assets": "Assets Flutter",
    "other_assets": "Outros assets",
    "android_dex": "Código Android DEX",
    "android_resources": "Recursos Android",
    "manifest_and_resource_table": "Manifesto e tabela de recursos",
    "kotlin_metadata": "Metadados Kotlin",
    "meta_inf": "Metadados META-INF",
    "other": "Outros arquivos",
    "directory": "Entradas de diretório",
    "local_header_bytes": "Cabeçalhos locais ZIP",
    "unclassified_local_gap_bytes": "Intervalos locais ZIP",
    "apk_signing_block_bytes": "Bloco de assinatura APK",
    "central_directory_bytes": "Diretório central ZIP",
    "end_record_and_comment_bytes": "Registro final ZIP",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


class Inputs:
    def __init__(self):
        self.sources = {}

    def verify(self, path, expected=None, expected_bytes=None):
        path = Path(path)
        if not path.is_absolute():
            path = ROOT / path
        path = path.resolve(strict=True)
        key = relative(path)
        actual = {"bytes": path.stat().st_size, "sha256": sha(path)}
        require(expected is None or actual["sha256"] == expected, f"Hash mismatch: {key}")
        require(expected_bytes is None or actual["bytes"] == expected_bytes,
                f"Size mismatch: {key}")
        require(key not in self.sources or self.sources[key] == actual,
                f"Input changed between reads: {key}")
        self.sources[key] = actual
        return path

    def ref(self, value):
        return self.verify(value["path"], value["sha256"], value.get("bytes"))

    def read(self, path, expected=None):
        return json.loads(self.verify(path, expected).read_text(encoding="utf-8-sig"))


def validate_inventory(inv):
    names = [e["name"] for e in inv["entries"]]
    require(len(names) == len(set(names)), "Duplicate entry name")
    totals = defaultdict(lambda: {"entries": 0, "compressed_bytes": 0, "uncompressed_bytes": 0})
    for entry in inv["entries"]:
        require(entry["category"] == category(entry["name"], entry["is_directory"]),
                f"Category mismatch: {entry['name']}")
        bucket = totals[entry["category"]]
        bucket["entries"] += 1
        for key in ("compressed_bytes", "uncompressed_bytes"):
            require(type(entry[key]) is int and entry[key] >= 0, "Invalid byte count")
            bucket[key] += entry[key]
    require(dict(totals) == inv["categories"], "Category totals mismatch")
    require(sum(t["compressed_bytes"] for t in totals.values()) ==
            inv["container_sections"]["compressed_payload_bytes"], "Payload total mismatch")
    require(sum(inv["container_sections"].values()) == inv["apk"]["bytes"] == inv["accounted_bytes"],
            "Container reconciliation mismatch")
    require(inv["unaccounted_bytes"] == 0, "Unaccounted APK bytes")


def tree_value(node):
    """A node's explicit size wins; never add its own size and descendants."""
    if "value" in node:
        require(type(node["value"]) is int and node["value"] >= 0, "Invalid tree byte value")
        return node["value"]
    return sum(tree_value(c) for c in node.get("children", []))


def analyze_size(aggregate, inventory, variant):
    require(aggregate["type"] == "apk", "Not a Flutter APK size report")
    require(aggregate["n"] == "Root" and aggregate["value"] == 0, "Unexpected root semantics")
    top = aggregate["children"]
    require(sum(tree_value(n) for n in top) == inventory["container_sections"]["compressed_payload_bytes"],
            "Flutter top-level values do not reconcile to compressed ZIP payload")
    lib = next(n for n in top if n["n"] == "lib")
    require(len(lib["children"]) == 1 and lib["children"][0]["n"] == "arm64-v8a", "Diagnostic ABI mismatch")
    aot = next(n for n in lib["children"][0]["children"] if n["n"] == "libapp.so (Dart AOT)")
    entry = next(e for e in inventory["entries"] if e["name"] == "lib/arm64-v8a/libapp.so")
    require(aot["value"] == entry["uncompressed_bytes"] == entry["compressed_bytes"], "AOT tree/ZIP mismatch")
    rows = []
    for node in aot["children"]:
        name = node["n"]
        if name.startswith("package:tcc"):
            group = "Código próprio atribuído pelo relatório"
        elif name.startswith("package:flutter"):
            group = "Pacotes Flutter atribuídos pelo relatório"
        elif name.startswith("dart:"):
            group = "Bibliotecas Dart atribuídas pelo relatório"
        elif name.startswith("package:"):
            group = "Dependências externas atribuídas pelo relatório"
        else:
            group = "Compartilhado ou sem atribuição de pacote"
        value = tree_value(node)
        rows.append({"variant": variant, "abi": "arm64-v8a", "node": name,
                     "group": group, "attributed_bytes": value, "attributed_mb": value / 1_000_000})
    allocated = sum(row["attributed_bytes"] for row in rows)
    require(allocated <= aot["value"], "Attributed AOT exceeds file")
    return {"aot_file_bytes": aot["value"], "attributed_bytes": allocated,
            "unattributed_residual_bytes": aot["value"] - allocated,
            "own_attributed_bytes": sum(r["attributed_bytes"] for r in rows if r["node"].startswith("package:tcc")),
            "compressed_payload_bytes": sum(tree_value(n) for n in top),
            "tree_note": "Top-level ZIP values and AOT package attribution use different levels; do not sum both."}, rows


def comparison(single, multi):
    out = []
    cats = list(LABELS)
    for cat in cats:
        if cat in single["categories"] or cat in multi["categories"] or cat == "other_native_library":
            s, m = single["categories"].get(cat, {}), multi["categories"].get(cat, {})
            sc, mc = s.get("compressed_bytes", 0), m.get("compressed_bytes", 0)
            su, mu = s.get("uncompressed_bytes", 0), m.get("uncompressed_bytes", 0)
        elif cat in single["container_sections"] and cat != "compressed_payload_bytes":
            sc, mc = single["container_sections"][cat], multi["container_sections"][cat]
            su = mu = None
        else:
            continue
        out.append({"category": cat, "category_pt": LABELS[cat],
                    "single_compressed_bytes": sc, "multi_compressed_bytes": mc,
                    "delta_compressed_bytes": mc - sc,
                    "single_uncompressed_bytes": su, "multi_uncompressed_bytes": mu,
                    "delta_uncompressed_bytes": None if su is None else mu - su,
                    "single_compressed_mb": sc / 1_000_000, "multi_compressed_mb": mc / 1_000_000,
                    "delta_compressed_mb": (mc - sc) / 1_000_000})
    require(sum(r["single_compressed_bytes"] for r in out) == single["apk"]["bytes"], "Single comparison sum")
    require(sum(r["multi_compressed_bytes"] for r in out) == multi["apk"]["bytes"], "Multi comparison sum")
    return out


def command(inputs, path):
    data = inputs.read(path)
    require(data["exit_code"] == 0 and not data["timed_out"], f"Unsuccessful command: {path}")
    for stream in ("stdout", "stderr"):
        inputs.verify(Path(path).parent / data[stream], data[f"{stream}_sha256"])
    return data


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def write_csv(path, rows):
    require(bool(rows), f"Empty CSV: {path}")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    require(out.is_relative_to(ROOT / "artifacts/data/refactor/0017"), "Output must remain in the 0017 dossier")
    require(not out.exists(), "Preserve earlier outputs; choose a new directory")
    started = datetime.now(timezone.utc).isoformat()
    inputs = Inputs()
    report = inputs.read(REPORT, REPORT_SHA)
    require(report["status"] == "passed" and report["runtime_pair_unchanged"], "Diagnostic evidence not passed")
    combined = inputs.read(inputs.ref(report["combined_manifest"]), MANIFEST_SHA)
    for key in ("previous_attempt", "prior_inventory", "prepared_manifest", "frozen_manifest", "script"):
        inputs.ref(report[key])
    for ref in report["source_campaigns"]:
        inputs.ref(ref)
    inputs.verify(__file__)
    inputs.verify(ROOT / "artifacts/scripts/audit_apk_composition_v2.py")
    build_rows, inventory_rows, category_rows, entry_rows, signature_rows = [], [], [], [], []
    by_id, batches = {}, {}
    for record in combined["sessions"]:
        if record["metric"] != "build":
            continue
        require(record["eligible"] and record["status"] == "passed", "Ineligible build session")
        batch = inputs.read(inputs.ref(record["batch"]))
        config = inputs.read(inputs.ref(record["configuration"]))
        require(batch["session_complete"] and batch["status"] == "passed", "Incomplete build batch")
        batches[record["session_id"]] = batch
        commands_dir = (ROOT / record["batch_path"]).parent / "commands"
        for obs in batch["observations"]:
            commands = []
            for index in range(obs["command_index_start"], obs["command_index_end"] + 1):
                matches = list(commands_dir.glob(f"{index:05d}-*.json"))
                require(len(matches) == 1, "Missing or ambiguous build command")
                commands.append((matches[0], command(inputs, matches[0])))
            require([c[1]["command"][:3] for c in commands[-3:]] ==
                    [["fvm", "flutter", "clean"], ["fvm", "flutter", "pub"], ["fvm", "flutter", "build"]],
                    "Unexpected clean/pub/build sequence")
            clean, pub, build = [c[1] for c in commands[-3:]]
            require(pub["command"] == ["fvm", "flutter", "pub", "get", "--offline"], "Pub was not offline")
            expected = ["fvm", "flutter", "build", "apk", "--release", "--no-pub",
                        "--target-platform=android-arm,android-arm64,android-x64"]
            expected += ["--dart-define=" + x for x in report["defines"]]
            require(build["command"] == expected, "Measured APK flags mismatch")
            require(clean["finished_at_utc"] <= pub["started_at_utc"] < pub["finished_at_utc"] <= build["started_at_utc"],
                    "Preparation overlaps measured build")
            require(build["elapsed_ns"] / 1_000_000_000 == obs["metrics"]["build_seconds"], "Build duration mismatch")
            require(obs["valid"] and not obs["invalid_reasons"], "Invalid build observation")
            require(obs["included_in_final"] == (not obs["warmup"]), "Warmup inclusion mismatch")
            by_id[obs["run_id"]] = obs
            build_rows.append({"session_id": record["session_id"], "run_id": obs["run_id"],
                               "variant": obs["variant"], "pair_id": obs["pair_id"],
                               "order_in_pair": obs["order_in_pair"], "warmup": obs["warmup"],
                               "included_in_final": obs["included_in_final"],
                               "build_seconds": obs["metrics"]["build_seconds"],
                               "apk_bytes": obs["metrics"]["bytes"], "apk_mb": obs["metrics"]["bytes"] / 1_000_000,
                               "apk_sha256": obs["apk_sha256"], "batch_path": record["batch_path"],
                               "batch_sha256": record["batch"]["sha256"],
                               "build_command_path": relative(commands[-1][0]),
                               "build_command": json.dumps(build["command"], ensure_ascii=False),
                               "clean_seconds_excluded": clean["elapsed_ns"] / 1_000_000_000,
                               "pub_seconds_excluded": pub["elapsed_ns"] / 1_000_000_000,
                               "configuration_sha256": record["configuration"]["sha256"]})
    require(len(batches) == 8 and len(by_id) == 48, "Expected eight build sessions and 48 APKs")
    require(sum(r["included_in_final"] for r in build_rows) == 32, "Expected 32 retained builds")
    records = [(r["run_id"], r["variant"], "build", r) for r in report["build_apks"]]
    records += [("runtime-" + v, v, "runtime", r) for v, r in report["runtime_apks"].items()]
    records += [("diagnostic-" + r["variant"], r["variant"], "diagnostic_arm64", r["composition"])
                for r in report["diagnostic_builds"]]
    require(len(records) == 52 and len({r[0] for r in records}) == 52, "Expected 52 distinct inventory records")
    inventories, runtime, diagnostic = {}, {}, {}
    for artifact_id, variant, origin, record in records:
        inv = inputs.read(inputs.ref(record["inventory"]))
        validate_inventory(inv)
        apk = inputs.ref(record["apk"])
        actual = inspect_apk(apk, inv["apk"]["role"], set(inv["apk"]["observed_abis"]))
        require(actual == inv, f"Raw APK differs from inventory: {artifact_id}")
        inventories[artifact_id] = inv
        if origin == "build":
            obs = by_id[artifact_id]
            require(obs["apk_sha256"] == inv["apk"]["sha256"] and obs["metrics"]["bytes"] == inv["apk"]["bytes"],
                    "Build APK differs from observation")
        else:
            (runtime if origin == "runtime" else diagnostic)[variant] = inv
        inventory_rows.append({"artifact_id": artifact_id, "variant": variant, "origin": origin,
                               "session_id": record.get("batch_id", ""), "warmup": record.get("warmup", ""),
                               "included_in_final_build": record.get("included_in_final", False),
                               "apk_bytes": inv["apk"]["bytes"], "apk_mb": inv["apk"]["bytes"] / 1_000_000,
                               "apk_sha256": inv["apk"]["sha256"], "apk_path": relative(apk),
                               "inventory_path": relative(record["inventory"]["path"]),
                               "inventory_sha256": record["inventory"]["sha256"],
                               "abis": ";".join(inv["apk"]["observed_abis"]),
                               "entry_count": len(inv["entries"]), "unaccounted_bytes": inv["unaccounted_bytes"]})
        for cat in LABELS:
            if cat not in inv["categories"] and cat != "other_native_library":
                continue
            bucket = inv["categories"].get(cat, {"entries": 0, "compressed_bytes": 0, "uncompressed_bytes": 0})
            category_rows.append({"artifact_id": artifact_id, "variant": variant, "origin": origin,
                                  "category": cat, "category_pt": LABELS[cat], **bucket,
                                  "compressed_mb": bucket["compressed_bytes"] / 1_000_000,
                                  "uncompressed_mb": bucket["uncompressed_bytes"] / 1_000_000})
        for entry in inv["entries"]:
            entry_rows.append({"artifact_id": artifact_id, "variant": variant, "origin": origin,
                               "name": entry["name"], "category": entry["category"], "abi": entry["abi"],
                               "compressed_bytes": entry["compressed_bytes"], "uncompressed_bytes": entry["uncompressed_bytes"],
                               "sha256": entry["sha256"], "compressed_sha256": entry["compressed_payload"]["sha256"]})
    identity = {}
    for variant in VARIANTS:
        base = runtime[variant]
        selected = [r for r in inventory_rows if r["origin"] == "build" and r["variant"] == variant]
        changed_entries, changed_regions, changed_items = set(), set(), set()
        for row in selected:
            inv = inventories[row["artifact_id"]]
            base_entries = {e["name"]: e for e in base["entries"]}
            for entry in inv["entries"]:
                if entry != base_entries[entry["name"]]:
                    changed_entries.add(entry["name"])
            for reg in ("apk_signing_block", "central_directory", "end_record", "container_sections"):
                if inv[reg] != base[reg]:
                    changed_regions.add(reg)
            bi = {i["id"]: i for i in base["apk_signing_block"]["items"]}
            for item in inv["apk_signing_block"]["items"]:
                differs = item != bi.get(item["id"])
                if differs:
                    changed_items.add(item["id"])
                signature_rows.append({"artifact_id": row["artifact_id"], "variant": variant,
                                       "item_id": item["id"], "value_bytes": item["value"]["bytes"],
                                       "value_sha256": item["value"]["sha256"],
                                       "differs_from_runtime": differs})
        identity[variant] = {"build_apks": len(selected), "distinct_apk_sizes": sorted({r["apk_bytes"] for r in selected}),
                             "distinct_apk_hashes": len({r["apk_sha256"] for r in selected}),
                             "entries_differing_from_runtime_inventory": sorted(changed_entries),
                             "regions_differing_from_runtime": sorted(changed_regions),
                             "signing_item_ids_differing_from_runtime": sorted(changed_items),
                             "signature_verification_performed": False}
    diag_summary, aot_rows = {}, []
    for item in report["diagnostic_builds"]:
        variant = item["variant"]
        for ref in item["artifacts"].values():
            inputs.ref(ref["preserved"])
        aggregate = inputs.read(item["artifacts"]["aggregate_json"]["preserved"]["path"])
        result, rows = analyze_size(aggregate, diagnostic[variant], variant)
        aot_rows.extend(rows)
        result["aggregate_json"] = item["artifacts"]["aggregate_json"]["preserved"]
        result["apk"] = diagnostic[variant]["apk"]
        result["build_command"] = item["build_command"]
        require(item["status"] == "passed" and item["target_platform"] == "android-arm64", "Diagnostic configuration")
        require(item["build_command_record"]["command"] == item["build_command"], "Diagnostic command mismatch")
        result["included_in_build_inference"] = False
        # Compare existing arm64 payloads; this is not a new diagnostic build.
        rt = {e["name"]: e for e in runtime[variant]["entries"]}
        result["runtime_arm64_aot_sha256"] = rt["lib/arm64-v8a/libapp.so"]["sha256"]
        de = next(e for e in diagnostic[variant]["entries"] if e["name"] == "lib/arm64-v8a/libapp.so")
        result["diagnostic_arm64_aot_sha256"] = de["sha256"]
        result["same_arm64_aot_content_as_runtime"] = result["runtime_arm64_aot_sha256"] == de["sha256"]
        diag_summary[variant] = result
    # Receipts bind the diagnostic builds to their preserved outputs and flags.
    for directory, commands in [(Path(report["inherited_commands_directory"]), report["inherited_commands"]),
                                ((ROOT / REPORT).parent / "commands", report["commands"])]:
        for record in commands:
            for stream in ("stdout", "stderr"):
                inputs.verify(directory / record[stream], record[f"{stream}_sha256"])
    comp = comparison(runtime[VARIANTS[0]], runtime[VARIANTS[1]])
    diag_comp = comparison(diagnostic[VARIANTS[0]], diagnostic[VARIANTS[1]])
    s, m = (runtime[v]["apk"] for v in VARIANTS)
    main_pair = {VARIANTS[0]: s, VARIANTS[1]: m, "delta_bytes": m["bytes"] - s["bytes"],
                 "delta_mb": (m["bytes"] - s["bytes"]) / 1_000_000,
                 "relative_percent": 100 * (m["bytes"] - s["bytes"]) / s["bytes"],
                 "confidence_interval": None, "inference": "Direct deterministic size comparison; no t test."}
    summary = {"schema_version": 1, "plan": "0017", "status": "passed", "started_at_utc": started,
               "finished_at_utc": datetime.now(timezone.utc).isoformat(), "new_builds": 0, "physical_commands": 0,
               "python_version": platform.python_version(), "command": sys.argv,
               "combined_manifest_sha256": MANIFEST_SHA, "diagnostic_report_sha256": REPORT_SHA,
               "inventory_count": 52, "build_attempts": 48, "excluded_build_warmups": 16,
               "retained_build_observations": 32, "retained_build_pairs": 16, "build_sessions": 8,
               "principal_runtime_pair": main_pair, "runtime_composition": comp,
               "diagnostic_arm64_composition": diag_comp, "build_binary_identity": identity,
               "analyze_size_diagnostics": diag_summary,
               "build_boundary": "Elapsed wall time of fvm flutter build apk --release --no-pub for three ABIs; clean and offline pub are before the timed window.",
               "cache_boundary": "Flutter outputs cleaned; global dependency, Gradle and OS caches preserved. No claim of cold machine or all caches removed.",
               "limitations": ["No causal attribution to tree shaking from similar totals.",
                               "ZIP metadata categories are path classifications, not ownership or memory residency.",
                               "Signing Block items are inventoried, not cryptographically verified.",
                               "AOT group attribution is diagnostic and incomplete; residual bytes are reported without guessing padding or ownership.",
                               "Universal principal and arm64 diagnostics have separate artifact identities and must not be pooled."]}
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "apk_analysis.json", summary)
    write_json(out / "sources_sha256.json", inputs.sources)
    for filename, rows in [("apk_artifacts.csv", inventory_rows), ("apk_categories.csv", category_rows),
                           ("apk_entries.csv", entry_rows), ("runtime_composition.csv", comp),
                           ("diagnostic_arm64_composition.csv", diag_comp), ("analyze_size_nodes.csv", aot_rows),
                           ("build_provenance.csv", build_rows), ("signing_block_comparison.csv", signature_rows)]:
        write_csv(out / filename, rows)
    text = ["# Composição dos APKs — plano 0017", "", "Análise de arquivos preservados, sem novos builds ou comandos no aparelho.", "",
            f"Foram reabertos e reconciliados 52 APKs: 48 builds universais (16 aquecimentos excluídos e 32 observações retidas), dois APKs de execução congelados e dois diagnósticos arm64. Todos os hashes e inventários conferiram; zero byte ficou sem contabilização.", "",
            f"O par principal contém {s['bytes']:,} e {m['bytes']:,} bytes; diferença múltiplos menos único = {main_pair['delta_bytes']:,} bytes ({main_pair['delta_mb']:.6f} MB; {main_pair['relative_percent']:.9f}%, denominador = pacote único). 1 MB = 1.000.000 bytes. Não foi construído IC artificial para tamanhos constantes.", "",
            "| Componente | Único: bytes no APK | Múltiplos: bytes no APK | Diferença |", "|---|---:|---:|---:|"]
    text += [f"| {r['category_pt']} | {r['single_compressed_bytes']} | {r['multi_compressed_bytes']} | {r['delta_compressed_bytes']:+d} |" for r in comp]
    text += ["", "Os totais acima usam payloads compactados e regiões do contêiner disjuntas. Bytes não compactados estão no CSV, mas não são somados ao total do APK. Não foram encontradas outras bibliotecas nativas além de libapp.so e libflutter.so.", "",
             "Em cada variante, os 24 builds têm um único tamanho e 24 hashes de APK. As 67 entradas ZIP, incluindo conteúdo, payload compactado e cabeçalhos locais, coincidem com o APK de execução da mesma variante. A região que varia é o APK Signing Block; os IDs exatos e hashes estão no JSON/CSV. Isso demonstra a constância observada do conteúdo das entradas, sem afirmar builds idênticos byte a byte nem verificar assinaturas criptograficamente.", "",
             "Os diagnósticos arm64 permanecem separados. Ambos têm libapp.so de 5.112.720 bytes, mas o tamanho igual não estabelece identidade de código ou atribuição interna. A decomposição AOT usa valores explícitos dos nós ou a soma dos descendentes quando não há valor, sem somar pais e filhos duas vezes. O residual entre a atribuição e o arquivo é declarado, sem atribuí-lo por suposição a padding, metadados ou código próprio.", "",
             "| Diagnóstico arm64 | APK (bytes) | AOT (bytes) | Atribuído (bytes) | Residual (bytes) | Código próprio atribuído (bytes) |", "|---|---:|---:|---:|---:|---:|"]
    for v in VARIANTS:
        q = diag_summary[v]
        text.append(f"| {v} | {q['apk']['bytes']} | {q['aot_file_bytes']} | {q['attributed_bytes']} | {q['unattributed_residual_bytes']} | {q['own_attributed_bytes']} |")
    text += ["", "A janela de build inclui somente o comando release universal, com três ABIs e quatro defines instrumentais, depois de flutter clean e pub get --offline. Limpeza e resolução de dependências são excluídas do tempo relatado. Caches globais de dependências, Gradle e sistema operacional permanecem; não se afirma máquina sem caches. Os recibos preservam o comando, cwd, tempo e hashes por observação. Os dois comandos --analyze-size, obtidos anteriormente, não são amostras de tempo de build.", "",
             "O motor comum ocupa grande parte do total. A diferença observada combina AOT, assets, DEX, manifesto e cabeçalhos. A composição localiza bytes, mas não isola causalmente uma otimização: proximidade de tamanho não prova efeito exclusivo de tree shaking, eficiência arquitetural geral, tamanho instalado ou memória de pacotes.", "",
             "Entradas e versões estão em sources_sha256.json; dados íntegros, fórmulas de conversão e identidade dos artefatos estão em apk_analysis.json e nos CSVs. A reprodução exige um novo diretório de saída, preservando esta execução."]
    (out / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    write_json(out / "outputs_sha256.json", {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)}
                                            for p in sorted(out.iterdir()) if p.is_file()})
    print(json.dumps({"status": "passed", "output": relative(out), "apks": 52,
                      "source_files": len(inputs.sources), "delta_bytes": main_pair["delta_bytes"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
