"""Directed filename and completed-build checks; no Flutter or ADB execution."""
import json
from pathlib import Path
import tempfile
import unittest

import recover_apk_diagnostics_0023 as recovery


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def files(self, abi="arm64-v8a"):
        for kind in ("snapshot", "trace"):
            (self.directory / f"{kind}.{abi}.json").write_text(json.dumps({kind: []}), encoding="utf-8")

    def test_should_accept_actual_arm64_v8a_names(self):
        self.files()
        result = recovery.code_size_jsons(self.directory)
        self.assertEqual(result["snapshot_json"].name, "snapshot.arm64-v8a.json")
        self.assertEqual(result["trace_json"].name, "trace.arm64-v8a.json")

    def test_should_accept_single_legacy_spelling(self):
        self.files("arm64")
        result = recovery.code_size_jsons(self.directory)
        self.assertEqual(result["snapshot_json"].name, "snapshot.arm64.json")

    def test_should_reject_ambiguous_names_without_selecting_a_file(self):
        self.files()
        self.files("arm64")
        with self.assertRaisesRegex(ValueError, "exactly one snapshot"):
            recovery.code_size_jsons(self.directory)

    def test_should_reject_missing_trace(self):
        (self.directory / "snapshot.arm64-v8a.json").write_text('{"snapshot": []}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "exactly one trace"):
            recovery.code_size_jsons(self.directory)

    def test_should_reject_mixed_abi_spellings(self):
        (self.directory / "snapshot.arm64-v8a.json").write_text('{"snapshot": []}', encoding="utf-8")
        (self.directory / "trace.arm64.json").write_text('{"trace": []}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different ARM64 spellings"):
            recovery.code_size_jsons(self.directory)

    def test_should_reject_wrong_json_structure(self):
        self.files()
        (self.directory / "snapshot.arm64-v8a.json").write_text('{"unexpected": []}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected code-size JSON structure"):
            recovery.code_size_jsons(self.directory)

    def report(self):
        folder = self.directory / "commands"
        folder.mkdir()
        command = ["fvm", "flutter", "build", "apk", "--analyze-size"]
        record = {"command": command, "cwd": str(self.directory), "exit_code": 0, "timed_out": False,
                  "stdout": "build.stdout.log", "stderr": "build.stderr.log"}
        for channel in ("stdout", "stderr"):
            path = folder / record[channel]
            path.write_text("synthetic output", encoding="utf-8")
            record[channel + "_sha256"] = recovery.sha_file(path)
        entry = {"variant": "single_package", "build_command": command, "cwd": str(self.directory),
                 "build_command_record": record}
        return {"status": "interrupted_review_required", "error": "FileNotFoundError:snapshot.arm64.json",
                "diagnostic_builds": [entry], "commands": [record]}

    def test_should_reuse_only_a_proven_successful_build(self):
        report = self.report()
        entry = recovery.completed_single(report, self.directory)
        self.assertEqual(entry["variant"], "single_package")
        report["commands"][0]["exit_code"] = 1
        with self.assertRaisesRegex(ValueError, "not proven successful"):
            recovery.completed_single(report, self.directory)

    def test_should_reject_changed_prior_log_even_after_success(self):
        report = self.report()
        (self.directory / "commands/build.stdout.log").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "log identity changed"):
            recovery.completed_single(report, self.directory)


if __name__ == "__main__":
    unittest.main()
