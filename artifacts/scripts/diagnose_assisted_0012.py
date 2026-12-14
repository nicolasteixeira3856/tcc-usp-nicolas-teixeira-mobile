"""Post-campaign APK inventory and two serial arm64 analyze-size diagnostics.

No new physical measurement or replacement of the frozen runtime APK pair.
All diagnostic commands and artifacts are isolated from the timed build sample.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import uuid

from audit_apk_composition_v2 import inspect_apk, UNIVERSAL_ABIS
from benchmark_runtime import ROOT, CommandRunner, sha_file

VARIANTS = {
    "single_package": "tcc_single_package_app",
    "multi_package": "tcc_multi_package_app/apps/tcc_app",
}
METRICS = ("build", "cold-start", "memory", "navigation")
FROZEN_APPS = ROOT / "artifacts/data/refactor/0011/frozen_apps.json"


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def identity(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha_file(path)}


def checked_identity(item):
    path = (ROOT / item["path"]).resolve(strict=True)
    actual = identity(path)
    if actual["sha256"] != item["sha256"] or actual["bytes"] != item["bytes"]:
        raise ValueError("Artifact identity changed: " + str(path))
    return path, actual


def copy_evidence(source, destination):
    source = Path(source).resolve(strict=True)
    before = identity(source)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as src, destination.open("xb") as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)
    copied = identity(destination)
    if (copied["sha256"], copied["bytes"]) != (before["sha256"], before["bytes"]):
        raise ValueError("Artifact copy mismatch: " + str(destination))
    return {"origin": before, "preserved": copied}


def audit(source, output, role, abis):
    output = Path(output)
    if output.exists():
        raise ValueError("Composition output already exists")
    payload = inspect_apk(source, role, abis)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(output, payload)
    return {"inventory": identity(output), "apk": payload["apk"],
            "container_sections": payload["container_sections"],
            "accounted_bytes": payload["accounted_bytes"],
            "unaccounted_bytes": payload["unaccounted_bytes"],
            "entry_count": len(payload["entries"])}


def campaign_batches(campaign_dir):
    campaign_dir = Path(campaign_dir).resolve(strict=True)
    state_path = campaign_dir / "campaign.json"
    state = read_json(state_path)
    sessions = state.get("sessions", [])
    if (state.get("status") != "attempts_completed" or state.get("mode") != "assisted"
            or state.get("protocol_version") != "2.0.1" or len(sessions) != 40
            or state.get("metric_order") != list(METRICS)
            or any(row.get("status") != "passed" for row in sessions)):
        raise ValueError("Diagnostics require the completed 40-session assisted campaign")
    expected_sessions = {"build": 8, "cold-start": 12, "memory": 8, "navigation": 12}
    ids, batches = set(), []
    for metric, expected in expected_sessions.items():
        if sum(row.get("metric") == metric for row in sessions) != expected:
            raise ValueError("Unexpected calendar size for " + metric)
    for record in sessions:
        sid = record["session_id"]
        if sid in ids:
            raise ValueError("Duplicate session in completed campaign")
        ids.add(sid)
        path = (campaign_dir / "final" / sid / "batch.json").resolve(strict=True)
        if not path.is_relative_to(campaign_dir):
            raise ValueError("Batch path leaves the campaign")
        if sha_file(path) != record.get("batch", {}).get("sha256"):
            raise ValueError("Batch changed after campaign completion: " + sid)
        batch = read_json(path)
        if (batch.get("batch_id") != sid or batch.get("metric") != record["metric"]
                or batch.get("status") != "passed" or batch.get("phase") != "final"
                or batch.get("session_complete") is not True):
            raise ValueError("Invalid completed batch: " + sid)
        batches.append((path, batch))
    return state_path, state, batches


def common_defines(prepared, frozen):
    result = None
    for variant in VARIANTS:
        entry = prepared.get("apps", {}).get(variant, {})
        original = frozen.get("apps", {}).get(variant, {})
        if (entry.get("sha256"), entry.get("bytes"), entry.get("mode"), entry.get("defines")) != (
                original.get("sha256"), original.get("bytes"), original.get("mode"), original.get("defines")):
            raise ValueError("Prepared pair differs from the frozen runtime pair: " + variant)
        defines = entry.get("defines", [])
        if (len(defines) != 4 or not all(isinstance(value, str) for value in defines)
                or set(value for value in defines if value.startswith("TCC_SNAPSHOT_SHA256=")) == set()
                or not {"TCC_BENCHMARK_DATA=true", "TCC_BENCHMARK_INSTRUMENTATION=true",
                        "TCC_NAVIGATION_BENCHMARK=true"}.issubset(defines)):
            raise ValueError("Expected the four frozen instrumental defines")
        if result is not None and defines != result:
            raise ValueError("Instrumental defines differ between variants")
        checked_identity(entry)
        result = defines
    return result


def fresh_analysis_path(stdout, before, devtools_dir):
    plain = re.sub(r"\x1b\[[0-9;]*m", "", stdout)
    found = re.findall(r"^A summary of your APK analysis can be found at:\s*(.+?)\s*$", plain, re.MULTILINE)
    if len(found) != 1:
        raise ValueError("Expected exactly one aggregate analysis path in the build stdout")
    path = Path(found[0].strip().strip('"')).resolve(strict=True)
    if (path in before or not path.is_relative_to(devtools_dir.resolve())
            or not re.fullmatch(r"apk-code-size-analysis.*\.json", path.name)):
        raise ValueError("Aggregate analysis is not a new Flutter DevTools file")
    payload = read_json(path)
    if not isinstance(payload, dict) or not isinstance(payload.get("children"), list):
        raise ValueError("Aggregate analysis JSON has unexpected structure")
    return path


def run(args):
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts/data"):
        raise ValueError("Diagnostic output must remain under artifacts/data")
    if output.exists():
        raise ValueError("Diagnostic output exists; no automatic retry or overwrite")
    state_path, campaign, batches = campaign_batches(args.campaign_dir)
    prepared = read_json(args.prepared_from)
    frozen = read_json(FROZEN_APPS)
    defines = common_defines(prepared, frozen)
    expected_prepared = campaign["prepared_from"]
    if sha_file(args.prepared_from) != expected_prepared["sha256"]:
        raise ValueError("Prepared manifest differs from the one used by the campaign")
    output.mkdir(parents=True, exist_ok=False)
    (output / ".gitignore").write_text("*.apk\n**/*.apk\n", encoding="utf-8")
    (output / ".gitattributes").write_text("*.log -text\n**/*.log -text\n", encoding="utf-8")
    report = {"schema_version": 1, "status": "running", "phase": "diagnostic",
              "started_at_utc": now(), "campaign": identity(state_path),
              "prepared_manifest": identity(args.prepared_from),
              "frozen_manifest": identity(FROZEN_APPS), "defines": defines,
              "script": identity(__file__), "build_apks": [], "runtime_apks": {},
              "diagnostic_builds": [], "physical_measurements_performed": False,
              "diagnostic_build_durations_are_inferential_samples": False}
    runner = CommandRunner(output / "commands")

    def save():
        report["commands"] = runner.records
        atomic_json(output / "diagnostic_report.json", report)

    save()
    try:
        for batch_path, batch in batches:
            if batch["metric"] != "build":
                continue
            for row in batch["observations"]:
                if row.get("valid") is not True:
                    raise ValueError("Unexpected invalid build observation")
                source, actual = checked_identity(row["artifact"])
                if row["apk_sha256"] != actual["sha256"] or row["metrics"]["bytes"] != actual["bytes"]:
                    raise ValueError("Build observation APK identity mismatch")
                rid = row["run_id"]
                if not re.fullmatch(r"[0-9a-f]{32}", rid):
                    raise ValueError("Unexpected build run ID")
                inventory = audit(source, output / "composition" / "build" / (rid + ".json"),
                                  "universal_final", UNIVERSAL_ABIS)
                report["build_apks"].append({"batch_id": batch["batch_id"], "batch_path": str(batch_path),
                    "run_id": rid, "variant": row["variant"], "warmup": row["warmup"],
                    "included_in_final": row["included_in_final"], **inventory})
                save()
        if len(report["build_apks"]) != 48:
            raise ValueError("Expected all 48 build APKs, including excluded warmups")
        for variant in VARIANTS:
            source, _ = checked_identity(prepared["apps"][variant])
            report["runtime_apks"][variant] = audit(source,
                output / "composition" / "runtime" / (variant + ".json"), "frozen_runtime", UNIVERSAL_ABIS)
            save()
        _, version_output, _ = runner.run(["fvm", "flutter", "--version", "--machine"],
                                           cwd=ROOT, label="diagnostic-flutter-version")
        version = json.loads(version_output[version_output.index("{"):])
        if version.get("frameworkVersion") != "3.44.1" or not version.get("dartSdkVersion", "").startswith("3.12.1"):
            raise ValueError("Diagnostic Flutter/Dart version differs from the frozen toolchain")
        report["flutter"] = version
        devtools = Path.home() / ".flutter-devtools"
        for variant, relative_cwd in VARIANTS.items():
            cwd = ROOT / relative_cwd
            folder = output / "analyze-size" / variant
            folder.mkdir(parents=True, exist_ok=False)
            code_size = folder / "raw-code-size"
            code_size.mkdir(exist_ok=False)
            before = {path.resolve() for path in devtools.glob("apk-code-size-analysis*.json")}
            entry = {"variant": variant, "status": "running", "started_at_utc": now(),
                     "cwd": str(cwd), "target_platform": "android-arm64", "mode": "release",
                     "analyze_size": True, "instrumental_defines": defines,
                     "code_size_directory": str(code_size),
                     "aggregate_files_before": sorted(map(str, before))}
            report["diagnostic_builds"].append(entry)
            save()
            for command, label, timeout in [
                (["fvm", "flutter", "clean"], "diagnostic-clean-" + variant, 120),
                (["fvm", "flutter", "pub", "get", "--offline"], "diagnostic-pub-offline-" + variant, 300),
            ]:
                runner.run(command, cwd=cwd, label=label, timeout=timeout)
                save()
            command = ["fvm", "flutter", "build", "apk", "--release", "--no-pub", "--analyze-size",
                       "--target-platform=android-arm64", "--code-size-directory=" + str(code_size),
                       *["--dart-define=" + value for value in defines]]
            entry["build_command"] = command
            save()
            build_record, stdout, _ = runner.run(command, cwd=cwd, label="diagnostic-build-" + variant, timeout=900)
            entry["build_command_record"] = build_record
            aggregate = fresh_analysis_path(stdout, before, devtools)
            sources = {
                "apk": cwd / "build/app/outputs/flutter-apk/app-release.apk",
                "aggregate_json": aggregate,
                "snapshot_json": code_size / "snapshot.arm64.json",
                "trace_json": code_size / "trace.arm64.json",
            }
            entry["artifacts"] = {}
            for label, source in sources.items():
                if label in {"snapshot_json", "trace_json"}:
                    read_json(source)
                    entry["artifacts"][label] = {"origin": identity(source), "preserved": identity(source),
                                                "already_created_in_exclusive_dossier": True}
                else:
                    name = "diagnostic-arm64.apk" if label == "apk" else "apk-code-size-analysis.json"
                    entry["artifacts"][label] = copy_evidence(source, folder / name)
                save()
            entry["composition"] = audit(folder / "diagnostic-arm64.apk", folder / "composition.json",
                                          "single_abi_diagnostic", {"arm64-v8a"})
            entry.update(status="passed", finished_at_utc=now())
            save()
            print(json.dumps({"diagnostic_variant": variant, "status": "passed"}), flush=True)
        # Diagnostic builds may change generated output, never the fixed runtime pair.
        for variant in VARIANTS:
            checked_identity(prepared["apps"][variant])
        if sha_file(state_path) != report["campaign"]["sha256"]:
            raise ValueError("Campaign receipt changed during diagnostics")
        report.update(status="passed", finished_at_utc=now(),
                      runtime_pair_unchanged=True, universal_build_apks_audited=48,
                      excluded_warmup_build_apks=sum(row["warmup"] for row in report["build_apks"]),
                      retained_build_apks=sum(row["included_in_final"] for row in report["build_apks"]))
        save()
        return report
    except BaseException as error:
        report.update(status="interrupted_review_required", finished_at_utc=now(),
                      error=type(error).__name__ + ":" + str(error))
        save()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepared-from", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args)
    except (OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"status": "interrupted_review_required", "error": str(error)}), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    print(json.dumps({"status": report["status"], "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
