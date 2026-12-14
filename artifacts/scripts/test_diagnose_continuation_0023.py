"""Synthetic two-origin diagnostic tests; no Flutter, ADB or physical activity."""
from argparse import Namespace
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import diagnose_continuation_0023 as diagnostic
import test_diagnose_assisted_0012 as legacy_tests


class ContinuationDiagnosticTests(unittest.TestCase):
    apk = legacy_tests.DiagnosticTests.apk
    fake_runner = legacy_tests.DiagnosticTests.fake_runner

    def setUp(self):
        legacy_tests.DiagnosticTests.setUp(self)
        for attribute, value in (("ROOT", self.root), ("FROZEN_APPS", self.frozen)):
            active = patch.object(diagnostic, attribute, value)
            active.start()
            self.addCleanup(active.stop)

    def inputs(self):
        apps = {}
        for variant in diagnostic.VARIANTS:
            item = self.apk(self.data / (variant + ".apk"), diagnostic.UNIVERSAL_ABIS)
            item.update(mode="release", defines=["TCC_BENCHMARK_DATA=true", "TCC_BENCHMARK_INSTRUMENTATION=true",
                "TCC_NAVIGATION_BENCHMARK=true", "TCC_SNAPSHOT_SHA256=" + "a" * 64])
            apps[variant] = item
        prepared = self.root / "prepared.json"
        diagnostic.atomic_json(prepared, {"apps": apps})
        diagnostic.atomic_json(self.frozen, {"apps": apps})
        self.original = self.data / "original" / "campaign.json"
        self.continuation = self.data / "continuation" / "campaign.json"
        for path in (self.original, self.continuation):
            path.parent.mkdir()
        sources = {self.original: [], self.continuation: []}
        records, run_number = [], 0
        for metric, ids in diagnostic.EXPECTED_IDS.items():
            for sid in ids:
                source = self.continuation if sid in diagnostic.REMAINING_IDS else self.original
                folder = source.parent / "final" / sid
                folder.mkdir(parents=True)
                observations = []
                if metric == "build":
                    for position in range(6):
                        variant = list(diagnostic.VARIANTS)[position % 2]
                        run_number += 1
                        observations.append({"valid": True, "artifact": apps[variant],
                            "apk_sha256": apps[variant]["sha256"], "metrics": {"bytes": apps[variant]["bytes"]},
                            "run_id": f"{run_number:032x}", "variant": variant,
                            "warmup": position < 2, "included_in_final": position >= 2})
                path = folder / "batch.json"
                diagnostic.atomic_json(path, {"batch_id": sid, "metric": metric, "status": "passed",
                    "phase": "final", "session_complete": True, "observations": observations})
                record = {"session_id": sid, "metric": metric, "status": "passed",
                          "batch": diagnostic.identity(path)}
                sources[source].append(record)
                records.append({**record, "batch_path": str(path), "source_campaign": {"path": str(source)},
                                "source_period": "continuation" if source == self.continuation else "original"})
        # The original calendar retains its unconsumed positions after the pause.
        sources[self.original].extend({"session_id": sid, "metric": "navigation", "status": "not_started"}
                                      for sid in sorted(diagnostic.REMAINING_IDS))
        for path, sessions in sources.items():
            state = {"status": "attempts_completed", "mode": "assisted", "protocol_version": "2.0.1",
                     "sessions": sessions, "prepared_from": diagnostic.identity(prepared)}
            if path == self.original:
                state.update(status="interrupted_review_required", error="CampaignError:campaign_cancel_requested")
            diagnostic.atomic_json(path, state)
        for record in records:
            record["source_campaign"] = diagnostic.identity(record["source_campaign"]["path"])
        combined = self.data / "combined_manifest.json"
        diagnostic.atomic_json(combined, {"schema_version": 1, "status": "passed", "sessions": records,
                                         "prepared_from": diagnostic.identity(prepared)})
        return Namespace(combined_manifest=combined, output=self.data / "diagnostics")

    def edit_combined(self, args, change):
        manifest = diagnostic.read_json(args.combined_manifest)
        change(manifest)
        diagnostic.atomic_json(args.combined_manifest, manifest)

    def assert_rejected_without_commands(self, args, message):
        with patch.object(diagnostic, "CommandRunner") as runner:
            with self.assertRaisesRegex(ValueError, message):
                diagnostic.run(args)
        runner.assert_not_called()
        self.assertFalse(args.output.exists())

    def test_should_inventory_all_builds_and_run_two_diagnostics_preserving_both_sources(self):
        args = self.inputs()
        before = {path: path.read_bytes() for path in (self.original, self.continuation, args.combined_manifest)}
        with patch.object(diagnostic, "CommandRunner", self.fake_runner()):
            result = diagnostic.run(args)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["universal_build_apks_audited"], 48)
        self.assertEqual(result["excluded_warmup_build_apks"], 16)
        self.assertEqual(result["retained_build_apks"], 32)
        self.assertEqual(len(result["runtime_apks"]), 2)
        self.assertEqual(len(result["diagnostic_builds"]), 2)
        self.assertEqual(len(result["commands"]), 7)
        self.assertFalse(result["physical_measurements_performed"])
        self.assertFalse(result["diagnostic_build_durations_are_inferential_samples"])
        self.assertEqual(len(result["source_campaigns"]), 2)
        for entry in result["diagnostic_builds"]:
            self.assertEqual(entry["composition"]["apk"]["observed_abis"], ["arm64-v8a"])
            self.assertIn("--target-platform=android-arm64", entry["build_command"])
            self.assertIn("--no-pub", entry["build_command"])
            self.assertEqual(sum(flag.startswith("--dart-define=") for flag in entry["build_command"]), 4)
            for artifact in entry["artifacts"].values():
                self.assertEqual(artifact["origin"]["sha256"], artifact["preserved"]["sha256"])
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)

    def test_should_reject_duplicate_consumed_position_before_commands(self):
        args = self.inputs()
        self.edit_combined(args, lambda manifest: manifest["sessions"].__setitem__(31, manifest["sessions"][30]))
        self.assert_rejected_without_commands(args, "calendar")

    def test_should_reject_combined_manifest_before_its_audit_passes(self):
        args = self.inputs()
        self.edit_combined(args, lambda manifest: manifest.update(status="running"))
        self.assert_rejected_without_commands(args, "audited 40-session")

    def test_should_reject_changed_source_manifest_before_commands(self):
        args = self.inputs()
        state = diagnostic.read_json(self.original)
        state["status"] = "attempts_completed"
        diagnostic.atomic_json(self.original, state)
        self.assert_rejected_without_commands(args, "Source campaign identity changed")

    def test_should_reject_erasing_original_interruption_even_with_updated_source_hash(self):
        args = self.inputs()
        state = diagnostic.read_json(self.original)
        state["status"] = "attempts_completed"
        diagnostic.atomic_json(self.original, state)
        def update(manifest):
            for record in manifest["sessions"]:
                if record["source_campaign"]["path"] == str(self.original):
                    record["source_campaign"] = diagnostic.identity(self.original)
        self.edit_combined(args, update)
        self.assert_rejected_without_commands(args, "voluntary interruption")

    def test_should_reject_batch_swapped_between_campaign_roots(self):
        args = self.inputs()
        self.edit_combined(args, lambda manifest: manifest["sessions"][31].update(
            batch_path=manifest["sessions"][30]["batch_path"]))
        self.assert_rejected_without_commands(args, "does not belong")

    def test_should_reject_batch_hash_disagreeing_with_preserved_origin(self):
        args = self.inputs()
        self.edit_combined(args, lambda manifest: manifest["sessions"][0]["batch"].update(sha256="0" * 64))
        self.assert_rejected_without_commands(args, "Batch identity")

    def test_should_preserve_first_diagnostic_and_stop_when_second_fails(self):
        args = self.inputs()
        with patch.object(diagnostic, "CommandRunner", self.fake_runner(fail_second=True)):
            with self.assertRaisesRegex(RuntimeError, "synthetic_second"):
                diagnostic.run(args)
        result = diagnostic.read_json(args.output / "diagnostic_report.json")
        self.assertEqual(result["status"], "interrupted_review_required")
        self.assertEqual(result["diagnostic_builds"][0]["status"], "passed")
        self.assertEqual(len(result["diagnostic_builds"]), 2)
        self.assertEqual(len(result["commands"]), 7)
        with self.assertRaisesRegex(ValueError, "output exists"):
            diagnostic.run(args)

    def test_should_resolve_repository_relative_source_and_batch_paths(self):
        args = self.inputs()
        def relativize(manifest):
            manifest["prepared_from"]["path"] = str(Path(manifest["prepared_from"]["path"]).relative_to(self.root))
            for record in manifest["sessions"]:
                record["batch_path"] = str(Path(record["batch_path"]).relative_to(self.root))
                record["source_campaign"]["path"] = str(Path(record["source_campaign"]["path"]).relative_to(self.root))
        self.edit_combined(args, relativize)
        _, manifest, batches = diagnostic.combined_batches(args.combined_manifest)
        self.assertEqual(len(batches), 40)
        self.assertEqual(sum(batch["metric"] == "build" for _, batch in batches), 8)


if __name__ == "__main__":
    unittest.main()
