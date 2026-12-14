"""Synthetic post-campaign diagnosis; no Flutter, ADB or real APK measurement."""
from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import diagnose_assisted_0012 as diagnostic


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / "artifacts/data"
        self.data.mkdir(parents=True)
        self.home = self.root / "home"
        (self.home / ".flutter-devtools").mkdir(parents=True)
        self.capture = redirect_stdout(io.StringIO())
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)
        self.root_patch = patch.object(diagnostic, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.frozen = self.root / "frozen.json"
        self.frozen_patch = patch.object(diagnostic, "FROZEN_APPS", self.frozen)
        self.frozen_patch.start()
        self.addCleanup(self.frozen_patch.stop)
        self.home_patch = patch.object(Path, "home", return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)

    def apk(self, path, abis):
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as archive:
            for abi in sorted(abis):
                archive.writestr("lib/" + abi + "/libapp.so", b"synthetic AOT")
        return diagnostic.identity(path)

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
        campaign = self.data / "campaign"
        campaign.mkdir()
        sessions, run_number = [], 0
        for metric, count in [("build", 8), ("cold-start", 12), ("memory", 8), ("navigation", 12)]:
            for index in range(count):
                sid = metric + "-synthetic-" + str(index + 1)
                folder = campaign / "final" / sid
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
                sessions.append({"session_id": sid, "metric": metric, "status": "passed",
                                 "batch": {"sha256": diagnostic.sha_file(path)}})
        diagnostic.atomic_json(campaign / "campaign.json", {"status": "attempts_completed", "mode": "assisted",
            "protocol_version": "2.0.1", "metric_order": list(diagnostic.METRICS), "sessions": sessions,
            "prepared_from": diagnostic.identity(prepared)})
        return Namespace(campaign_dir=campaign, output=self.data / "diagnostics", prepared_from=prepared)

    def fake_runner(self, fail_second=False):
        test = self

        class FakeRunner:
            def __init__(self, folder):
                self.records = []
                self.builds = 0

            def run(self, command, **kwargs):
                record = {"command": command, "exit_code": 0, "synthetic": True}
                self.records.append(record)
                if "--version" in command:
                    return record, json.dumps({"frameworkVersion": "3.44.1", "dartSdkVersion": "3.12.1"}), ""
                if "--analyze-size" in command:
                    self.builds += 1
                    if fail_second and self.builds == 2:
                        raise RuntimeError("synthetic_second_diagnostic_failure")
                    code_size = Path(next(flag.split("=", 1)[1] for flag in command if flag.startswith("--code-size-directory=")))
                    for name in ("snapshot.arm64.json", "trace.arm64.json"):
                        diagnostic.atomic_json(code_size / name, {})
                    test.apk(kwargs["cwd"] / "build/app/outputs/flutter-apk/app-release.apk", {"arm64-v8a"})
                    aggregate = test.home / ".flutter-devtools" / ("apk-code-size-analysis-" + str(self.builds) + ".json")
                    diagnostic.atomic_json(aggregate, {"children": []})
                    return record, "A summary of your APK analysis can be found at: " + str(aggregate) + "\n", ""
                return record, "", ""
        return FakeRunner

    def test_should_inventory_all_builds_and_preserve_two_diagnostic_artifacts(self):
        args = self.inputs()
        with patch.object(diagnostic, "CommandRunner", self.fake_runner()):
            result = diagnostic.run(args)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["universal_build_apks_audited"], 48)
        self.assertEqual(result["excluded_warmup_build_apks"], 16)
        self.assertEqual(result["retained_build_apks"], 32)
        self.assertEqual(len(result["runtime_apks"]), 2)
        self.assertEqual(len(result["diagnostic_builds"]), 2)
        self.assertEqual(len(result["commands"]), 7)
        for entry in result["diagnostic_builds"]:
            self.assertEqual(entry["composition"]["apk"]["observed_abis"], ["arm64-v8a"])
            for artifact in entry["artifacts"].values():
                self.assertEqual(artifact["origin"]["sha256"], artifact["preserved"]["sha256"])

    def test_should_preserve_first_diagnostic_and_error_when_second_fails(self):
        args = self.inputs()
        with patch.object(diagnostic, "CommandRunner", self.fake_runner(fail_second=True)):
            with self.assertRaisesRegex(RuntimeError, "synthetic_second"):
                diagnostic.run(args)
        result = diagnostic.read_json(args.output / "diagnostic_report.json")
        self.assertEqual(result["status"], "interrupted_review_required")
        self.assertEqual(result["diagnostic_builds"][0]["status"], "passed")
        self.assertEqual(len(result["diagnostic_builds"]), 2)
        with self.assertRaisesRegex(ValueError, "output exists"):
            diagnostic.run(args)

    def test_should_reject_old_aggregate_or_ambiguous_stdout(self):
        path = self.home / ".flutter-devtools/apk-code-size-analysis.json"
        diagnostic.atomic_json(path, {"children": []})
        line = "A summary of your APK analysis can be found at: " + str(path) + "\n"
        with self.assertRaisesRegex(ValueError, "not a new"):
            diagnostic.fresh_analysis_path(line, {path.resolve()}, self.home / ".flutter-devtools")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            diagnostic.fresh_analysis_path(line + line, set(), self.home / ".flutter-devtools")

    def test_should_reject_incomplete_campaign_without_starting_a_runner(self):
        args = self.inputs()
        path = args.campaign_dir / "campaign.json"
        state = diagnostic.read_json(path)
        state["status"] = "interrupted_review_required"
        diagnostic.atomic_json(path, state)
        with patch.object(diagnostic, "CommandRunner") as runner:
            with self.assertRaisesRegex(ValueError, "completed 40-session"):
                diagnostic.run(args)
        runner.assert_not_called()
        self.assertFalse(args.output.exists())


if __name__ == "__main__":
    unittest.main()
