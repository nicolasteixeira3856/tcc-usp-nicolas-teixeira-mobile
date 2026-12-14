"""Recover completed single-package size data; build only the pending multi variant.

Never edits the interrupted diagnostic directory or replays its successful build.
The Flutter ARM64 output spelling is resolved before interpreting its JSON files.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys

import diagnose_continuation_0023 as prior
from diagnose_continuation_0023 import (
    ROOT, FROZEN_APPS, VARIANTS, CommandRunner, atomic_json, audit,
    checked_identity, common_defines, copy_evidence, fresh_analysis_path,
    identity, now, read_json, sha_file,
)

JAVA_HOME = "C:/Program Files/Android/Android Studio/jbr"


def code_size_jsons(directory):
    """Accept one explicit ARM64 spelling, rejecting mixed or ambiguous outputs."""
    directory = Path(directory).resolve(strict=True)
    candidates = {}
    for kind in ("snapshot", "trace"):
        found = [directory / f"{kind}.{abi}.json" for abi in ("arm64", "arm64-v8a")
                 if (directory / f"{kind}.{abi}.json").is_file()]
        if len(found) != 1:
            raise ValueError(f"Expected exactly one {kind} ARM64 JSON, found {len(found)}")
        path = found[0]
        payload = read_json(path)
        if not isinstance(payload, dict) or kind not in payload:
            raise ValueError("Unexpected code-size JSON structure: " + path.name)
        candidates[kind + "_json"] = path
    suffixes = {path.name.split(".", 1)[1] for path in candidates.values()}
    if len(suffixes) != 1:
        raise ValueError("Snapshot and trace use different ARM64 spellings")
    return candidates


def inventory(directory):
    return {str(path.relative_to(directory)): identity(path)
            for path in sorted(directory.rglob("*")) if path.is_file()}


def completed_single(report, previous):
    """Require a successful build whose postprocessing alone was interrupted."""
    entries = report.get("diagnostic_builds", [])
    if (report.get("status") != "interrupted_review_required" or len(entries) != 1
            or entries[0].get("variant") != "single_package"
            or not report.get("error", "").startswith("FileNotFoundError:")
            or "snapshot.arm64.json" not in report.get("error", "")):
        raise ValueError("Not the recognized single-package filename postprocessing failure")
    single = entries[0]
    record = single.get("build_command_record", {})
    if (record.get("exit_code") != 0 or record.get("timed_out") is not False
            or record.get("command") != single.get("build_command")
            or record.get("cwd") != single.get("cwd")
            or record not in report.get("commands", [])):
        raise ValueError("Single-package diagnostic build is not proven successful")
    diagnostic_commands = [entry for entry in report["commands"]
                           if "--analyze-size" in entry.get("command", [])]
    if diagnostic_commands != [record]:
        raise ValueError("Unexpected other diagnostic build in the prior attempt")
    for command in report["commands"]:
        if command.get("exit_code") != 0 or command.get("timed_out") is not False:
            raise ValueError("Prior command did not complete successfully")
        for channel in ("stdout", "stderr"):
            path = previous / "commands" / command[channel]
            if not path.resolve().is_relative_to((previous / "commands").resolve()):
                raise ValueError("Prior command log leaves its directory")
            if sha_file(path) != command[channel + "_sha256"]:
                raise ValueError("Prior command log identity changed")
    return single


def run(args):
    previous, output = args.previous.resolve(strict=True), args.output.resolve()
    data = ROOT / "artifacts/data"
    if not previous.is_relative_to(data) or not output.is_relative_to(data):
        raise ValueError("Dossiers must remain under artifacts/data")
    if output.exists() or output.is_relative_to(previous):
        raise ValueError("Recovery needs a new directory outside the prior dossier")
    old_path = previous / "diagnostic_report.json"
    old_inventory = inventory(previous)
    old = read_json(old_path)
    single = completed_single(old, previous)
    combined, _ = checked_identity(old["combined_manifest"])
    _, _, batches = prior.combined_batches(combined)
    checked_identity(old["script"])
    prepared_path, _ = checked_identity(old["prepared_manifest"])
    checked_identity(old["frozen_manifest"])
    prepared = read_json(prepared_path)
    defines = common_defines(prepared, read_json(FROZEN_APPS))
    if old["defines"] != defines or single["instrumental_defines"] != defines:
        raise ValueError("Prior diagnostic flags differ from the preserved pair")
    old_raw = (previous / "analyze-size/single_package/raw-code-size").resolve(strict=True)
    if Path(single["code_size_directory"]).resolve(strict=True) != old_raw:
        raise ValueError("Prior code-size directory mismatch")
    single_jsons = code_size_jsons(old_raw)
    expected = ["fvm", "flutter", "build", "apk", "--release", "--no-pub", "--analyze-size",
                "--target-platform=android-arm64", "--code-size-directory=" + str(old_raw),
                *["--dart-define=" + value for value in defines]]
    if single["build_command"] != expected or Path(single["cwd"]).resolve() != ROOT / VARIANTS["single_package"]:
        raise ValueError("Prior build is not the expected single-package diagnostic")
    if len(old.get("build_apks", [])) != 48 or set(old.get("runtime_apks", {})) != set(VARIANTS):
        raise ValueError("Prior universal inventory is incomplete")
    # Validate inherited inventory files against actual preserved APKs and batches.
    rows = {row["run_id"]: row for _, batch in batches if batch["metric"] == "build"
            for row in batch["observations"]}
    if len(rows) != 48 or {entry["run_id"] for entry in old["build_apks"]} != set(rows):
        raise ValueError("Prior universal inventory does not match the original build observations")
    for entry in [*old["build_apks"], *old["runtime_apks"].values()]:
        inv_path, _ = checked_identity(entry["inventory"])
        payload = read_json(inv_path)
        checked_identity(payload["apk"])
        if payload["unaccounted_bytes"] != 0 or payload["accounted_bytes"] != payload["apk"]["bytes"]:
            raise ValueError("Prior APK inventory does not reconcile")
        if "run_id" in entry and payload["apk"]["sha256"] != rows[entry["run_id"]]["apk_sha256"]:
            raise ValueError("Prior universal APK differs from its build observation")
    for kind in ("apk", "aggregate_json"):
        checked_identity(single["artifacts"][kind]["preserved"])
    if inventory(previous) != old_inventory:
        raise ValueError("Prior dossier changed during recovery preflight")

    output.mkdir(parents=True, exist_ok=False)
    (output / ".gitignore").write_text("*.apk\n**/*.apk\n", encoding="utf-8")
    (output / ".gitattributes").write_text("*.log -text\n**/*.log -text\n", encoding="utf-8")
    atomic_json(output / "prior_inventory.json", old_inventory)
    os.environ["JAVA_HOME"] = JAVA_HOME
    runner = CommandRunner(output / "commands")
    report = {"schema_version": 1, "status": "running", "phase": "diagnostic",
              "started_at_utc": now(), "script": identity(__file__),
              "previous_attempt": identity(old_path), "prior_inventory": identity(output / "prior_inventory.json"),
              "combined_manifest": old["combined_manifest"], "source_campaigns": old["source_campaigns"],
              "prepared_manifest": old["prepared_manifest"], "frozen_manifest": old["frozen_manifest"],
              "defines": defines, "java_home": JAVA_HOME,
              "build_apks": deepcopy(old["build_apks"]), "runtime_apks": deepcopy(old["runtime_apks"]),
              "diagnostic_builds": [], "inherited_commands": old["commands"],
              "inherited_commands_directory": str(previous / "commands"),
              "physical_measurements_performed": False, "single_package_rebuilt": False,
              "diagnostic_build_durations_are_inferential_samples": False}

    def save():
        report["commands"] = runner.records
        atomic_json(output / "diagnostic_report.json", report)

    save()
    try:
        recovered = deepcopy(single)
        recovered.update(status="recovering_artifacts", build_reused_without_reexecution=True,
                         source_attempt=identity(old_path), source_artifacts=deepcopy(single["artifacts"]), artifacts={})
        report["diagnostic_builds"].append(recovered)
        folder = output / "analyze-size/single_package"
        for kind, name in (("apk", "diagnostic-arm64.apk"), ("aggregate_json", "apk-code-size-analysis.json")):
            source, _ = checked_identity(single["artifacts"][kind]["preserved"])
            recovered["artifacts"][kind] = copy_evidence(source, folder / name)
        for kind, source in single_jsons.items():
            recovered["artifacts"][kind] = copy_evidence(source, folder / "raw-code-size" / source.name)
        recovered["composition"] = audit(folder / "diagnostic-arm64.apk", folder / "composition.json",
                                         "single_abi_diagnostic", {"arm64-v8a"})
        recovered.update(status="passed", postprocessing_recovered_at_utc=now())
        save()
        print(json.dumps({"variant": "single_package", "status": "recovered_without_rebuild"}), flush=True)
        _, text, _ = runner.run(["fvm", "flutter", "--version", "--machine"], cwd=ROOT,
                               label="recovery-flutter-version")
        version = json.loads(text[text.index("{"):])
        if version.get("frameworkVersion") != "3.44.1" or version.get("dartSdkVersion") != old["flutter"]["dartSdkVersion"]:
            raise ValueError("Recovery toolchain differs from the completed diagnostic")
        report["flutter"] = version
        variant = "multi_package"
        cwd = ROOT / VARIANTS[variant]
        folder = output / "analyze-size" / variant
        code_size = folder / "raw-code-size"
        code_size.mkdir(parents=True, exist_ok=False)
        devtools = Path.home() / ".flutter-devtools"
        before = {path.resolve() for path in devtools.glob("apk-code-size-analysis*.json")}
        entry = {"variant": variant, "status": "running", "started_at_utc": now(), "cwd": str(cwd),
                 "target_platform": "android-arm64", "mode": "release", "analyze_size": True,
                 "instrumental_defines": defines, "code_size_directory": str(code_size),
                 "aggregate_files_before": sorted(map(str, before))}
        report["diagnostic_builds"].append(entry)
        save()
        for command, label, timeout in [
            (["fvm", "flutter", "clean"], "diagnostic-clean-multi_package", 120),
            (["fvm", "flutter", "pub", "get", "--offline"], "diagnostic-pub-offline-multi_package", 300),
        ]:
            runner.run(command, cwd=cwd, label=label, timeout=timeout)
            save()
        command = ["fvm", "flutter", "build", "apk", "--release", "--no-pub", "--analyze-size",
                   "--target-platform=android-arm64", "--code-size-directory=" + str(code_size),
                   *["--dart-define=" + value for value in defines]]
        entry["build_command"] = command
        save()
        record, stdout, _ = runner.run(command, cwd=cwd, label="diagnostic-build-multi_package", timeout=900)
        entry["build_command_record"] = record
        save()
        sources = {"apk": cwd / "build/app/outputs/flutter-apk/app-release.apk",
                   "aggregate_json": fresh_analysis_path(stdout, before, devtools), **code_size_jsons(code_size)}
        entry["artifacts"] = {}
        for kind, source in sources.items():
            if kind in {"snapshot_json", "trace_json"}:
                entry["artifacts"][kind] = {"origin": identity(source), "preserved": identity(source),
                                            "already_created_in_exclusive_dossier": True}
            else:
                name = "diagnostic-arm64.apk" if kind == "apk" else "apk-code-size-analysis.json"
                entry["artifacts"][kind] = copy_evidence(source, folder / name)
            save()
        entry["composition"] = audit(folder / "diagnostic-arm64.apk", folder / "composition.json",
                                     "single_abi_diagnostic", {"arm64-v8a"})
        entry.update(status="passed", finished_at_utc=now())
        for variant in VARIANTS:
            checked_identity(prepared["apps"][variant])
        for item in [old["combined_manifest"], *old["source_campaigns"]]:
            checked_identity(item)
        after = inventory(previous)
        if after != old_inventory:
            raise ValueError("Previous diagnostic dossier changed during recovery")
        atomic_json(output / "prior_preservation_verified.json", {
            "status": "passed", "checked_at_utc": now(), "files_checked": len(after),
            "inventory": identity(output / "prior_inventory.json"), "prior_directory": str(previous),
            "same_file_set_bytes_and_sha256": True})
        report.update(status="passed", finished_at_utc=now(), runtime_pair_unchanged=True,
                      previous_attempt_unchanged=True, universal_build_apks_audited=48,
                      excluded_warmup_build_apks=sum(row["warmup"] for row in old["build_apks"]),
                      retained_build_apks=sum(row["included_in_final"] for row in old["build_apks"]),
                      effective_diagnostic_builds=2, new_diagnostic_builds_in_recovery=1)
        save()
        print(json.dumps({"variant": "multi_package", "status": "passed"}), flush=True)
        return report
    except BaseException as error:
        report.update(status="interrupted_review_required", finished_at_utc=now(),
                      error=type(error).__name__ + ":" + str(error))
        save()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args)
    except (OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"status": "interrupted_review_required", "error": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
