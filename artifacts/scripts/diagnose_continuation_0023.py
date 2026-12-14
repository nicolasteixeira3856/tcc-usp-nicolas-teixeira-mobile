"""APK diagnostics for the audited union of the original and resumed campaigns.

The reader accepts two immutable origins rather than rewriting the interrupted
campaign. The ZIP inventory and the two serial arm64 analyze-size commands are
preserved from diagnose_assisted_0012.py; none is a physical or timed observation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import diagnose_assisted_0012 as base
from diagnose_assisted_0012 import (
    VARIANTS, UNIVERSAL_ABIS, FROZEN_APPS, ROOT, CommandRunner, sha_file,
    now, read_json, atomic_json, identity, checked_identity, copy_evidence,
    audit, common_defines, fresh_analysis_path,
)

EXPECTED_IDS = {
    metric: [f"{metric}-v2-s{index:02d}" for index in range(1, count + 1)]
    for metric, count in (("build", 8), ("cold-start", 12), ("memory", 8), ("navigation", 12))
}
REMAINING_IDS = set(EXPECTED_IDS["navigation"][3:])
ORIGINAL_IDS = {sid for ids in EXPECTED_IDS.values() for sid in ids} - REMAINING_IDS


def verified_reference(item, label):
    """Resolve an immutable input, accepting repository-relative or absolute paths."""
    path = (ROOT / item["path"]).resolve(strict=True)
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(label + " path leaves the repository")
    actual = identity(path)
    if actual["sha256"] != item["sha256"] or (
            "bytes" in item and actual["bytes"] != item["bytes"]):
        raise ValueError(label + " identity changed: " + str(path))
    return path


def combined_batches(manifest_path):
    """Validate the 31 + 9 original paths without creating a virtual campaign."""
    path = Path(manifest_path).resolve(strict=True)
    manifest = read_json(path)
    records = manifest.get("sessions", [])
    if (manifest.get("schema_version") != 1 or manifest.get("status") != "passed"
            or len(records) != 40):
        raise ValueError("Diagnostics require an audited 40-session combined manifest")
    expected = [(metric, sid) for metric, ids in EXPECTED_IDS.items() for sid in ids]
    if [(row.get("metric"), row.get("session_id")) for row in records] != expected:
        raise ValueError("Combined calendar has duplicate, missing, reordered or unexpected sessions")
    prepared_path = verified_reference(manifest["prepared_from"], "Prepared manifest")
    sources, selected_ids, batches = {}, {}, []
    for record in records:
        sid, metric = record["session_id"], record["metric"]
        if record.get("status") != "passed":
            raise ValueError("Combined record is not passed: " + sid)
        source_path = verified_reference(record["source_campaign"], "Source campaign")
        if source_path not in sources:
            source = read_json(source_path)
            if verified_reference(source["prepared_from"], "Source prepared manifest") != prepared_path:
                raise ValueError("Source campaigns did not use the same prepared pair")
            sources[source_path] = source
            selected_ids[source_path] = set()
        source = sources[source_path]
        selected_ids[source_path].add(sid)
        matching = [row for row in source.get("sessions", []) if row.get("session_id") == sid]
        if (len(matching) != 1 or matching[0].get("metric") != metric
                or matching[0].get("status") != "passed"):
            raise ValueError("Combined session is not completed in its actual origin: " + sid)
        batch_path = (ROOT / record["batch_path"]).resolve(strict=True)
        expected_path = source_path.parent / "final" / sid / "batch.json"
        if batch_path != expected_path.resolve(strict=True):
            raise ValueError("Combined batch path does not belong to its source campaign: " + sid)
        original_batch = matching[0]["batch"]
        if (sha_file(batch_path) != record["batch"]["sha256"]
                or record["batch"]["sha256"] != original_batch["sha256"]
                or ("path" in original_batch and (ROOT / original_batch["path"]).resolve() != batch_path)):
            raise ValueError("Batch identity differs from its preserved origin: " + sid)
        batch = read_json(batch_path)
        if (batch.get("batch_id") != sid or batch.get("metric") != metric
                or batch.get("status") != "passed" or batch.get("phase") != "final"
                or batch.get("session_complete") is not True):
            raise ValueError("Invalid completed batch: " + sid)
        batches.append((batch_path, batch))
    if len(sources) != 2 or {frozenset(value) for value in selected_ids.values()} != {
            frozenset(ORIGINAL_IDS), frozenset(REMAINING_IDS)}:
        raise ValueError("Combined records must preserve the 31 original and nine remaining positions")
    for source_path, ids in selected_ids.items():
        source = sources[source_path]
        completed = [row.get("session_id") for row in source.get("sessions", [])
                     if row.get("status") == "passed"]
        if len(completed) != len(ids) or set(completed) != ids:
            raise ValueError("Source contains omitted or duplicate completed sessions")
        if ids == ORIGINAL_IDS:
            if (source.get("status") != "interrupted_review_required"
                    or source.get("error") != "CampaignError:campaign_cancel_requested"):
                raise ValueError("Original voluntary interruption must remain preserved")
        elif source.get("status") != "attempts_completed":
            raise ValueError("Continuation must have completed its nine positions")
    return path, manifest, batches


# The run body below preserves the diagnostic commands and artifact checks from
# diagnose_assisted_0012.run, with the new input reader and provenance fields.
def run(args):
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts/data"):
        raise ValueError("Diagnostic output must remain under artifacts/data")
    if output.exists():
        raise ValueError("Diagnostic output exists; no automatic retry or overwrite")
    state_path, campaign, batches = combined_batches(args.combined_manifest)
    prepared_path = verified_reference(campaign["prepared_from"], "Prepared manifest")
    prepared = read_json(prepared_path)
    frozen = read_json(FROZEN_APPS)
    defines = common_defines(prepared, frozen)
    expected_prepared = campaign["prepared_from"]
    if sha_file(prepared_path) != expected_prepared["sha256"]:
        raise ValueError("Prepared manifest differs from the one used by the campaign")
    output.mkdir(parents=True, exist_ok=False)
    (output / ".gitignore").write_text("*.apk\n**/*.apk\n", encoding="utf-8")
    (output / ".gitattributes").write_text("*.log -text\n**/*.log -text\n", encoding="utf-8")
    report = {"schema_version": 1, "status": "running", "phase": "diagnostic",
              "started_at_utc": now(), "combined_manifest": identity(state_path),
              "source_campaigns": [identity(path) for path in sorted({
                  verified_reference(row["source_campaign"], "Source campaign")
                  for row in campaign["sessions"]})],
              "diagnostic_predecessor": identity(base.__file__),
              "prepared_manifest": identity(prepared_path),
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
        for source in report["source_campaigns"]:
            verified_reference(source, "Source campaign")
        if sha_file(state_path) != report["combined_manifest"]["sha256"]:
            raise ValueError("Combined manifest changed during diagnostics")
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
    parser.add_argument("--combined-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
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
