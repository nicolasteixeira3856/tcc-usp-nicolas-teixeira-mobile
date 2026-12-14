"""Directed, synthetic campaign tests: no ADB, Flutter or physical measurement."""
from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

import campaign_0012 as campaign


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "artifacts/data").mkdir(parents=True)
        self.configs = self.root / "configs"
        self.configs.mkdir()
        self.patch_root = patch.object(campaign, "ROOT", self.root)
        self.patch_root.start()
        self.addCleanup(self.patch_root.stop)
        self.out = io.StringIO()
        self.capture = redirect_stdout(self.out)
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)
        apps = {}
        for name in ("single_package", "multi_package"):
            apk = self.root / (name + ".apk")
            apk.write_bytes(name.encode())
            apps[name] = {"path": apk.name, "bytes": apk.stat().st_size, "sha256": campaign.sha(apk)}
        self.prepared = self.root / "prepared.json"
        campaign.atomic_json(self.prepared, {"apps": apps})
        for metric in campaign.METRICS:
            campaign.atomic_json(self.configs / (metric + ".json"), {
                "metric": metric, "protocol_version": "2.0.1", "status": "frozen", "mode": "release",
                "session_ids": [metric + "-synthetic-01"], "session_idle_seconds": 60,
                "warmup_pairs": 1, "observation_pairs": 1, "expected_device": {"serial": "synthetic"}})
        self.args = Namespace(campaign_id="synthetic-campaign", config_dir=self.configs,
                              prepared_from=self.prepared, serial="synthetic", adb=None,
                              output_root=self.root / "artifacts/data/runs",
                              session_timeout_seconds=60, campaign_timeout_seconds=300,
                              cleanup_grace_seconds=1)

    def fake_session(self, command, folder, record, state, persist, *args):
        self.assertIn("--assisted", command)
        self.assertEqual(state["status"], "running")
        self.assertEqual(campaign.read_json(folder / "campaign.json")["owner_pid"], campaign.os.getpid())
        batch = folder / "final" / record["session_id"] / "batch.json"
        batch.parent.mkdir(parents=True)
        campaign.atomic_json(batch, {"batch_id": record["session_id"], "metric": record["metric"],
            "phase": "final", "protocol_version": "2.0.1", "configuration_sha256": record["config_sha256"],
            "status": "passed", "session_complete": True, "observations": [{"valid": True}] * 4})
        return {"exit_code": 0}

    def test_should_execute_all_metrics_serially_and_preserve_calendar_idles(self):
        with patch.object(campaign, "idle") as idle, patch.object(
                campaign, "run_session", side_effect=self.fake_session) as run:
            folder, state = campaign.run_campaign(self.args)
        self.assertEqual([call.args[2]["metric"] for call in run.call_args_list], list(campaign.METRICS))
        self.assertEqual([call.args[1] for call in idle.call_args_list], [60] * 4)
        self.assertEqual(state["status"], "attempts_completed")
        self.assertTrue(all(row["status"] == "passed" for row in state["sessions"]))
        self.assertTrue((folder / "campaign.json").is_file())
        self.assertFalse((self.root / "artifacts/data/.campaign-0012.lock").exists())

    def test_should_stop_entire_campaign_on_first_failed_session(self):
        with patch.object(campaign, "idle"), patch.object(campaign, "run_session",
                return_value={"exit_code": 1}) as run:
            with self.assertRaisesRegex(campaign.CampaignError, "session_process_failed"):
                campaign.run_campaign(self.args)
        self.assertEqual(run.call_count, 1)
        folder = self.args.output_root / self.args.campaign_id
        state = campaign.read_json(folder / "campaign.json")
        self.assertEqual(state["status"], "interrupted_review_required")
        self.assertTrue((folder / "cancel.request").exists())
        self.assertEqual([r["status"] for r in state["sessions"]][1:], ["not_started"] * 3)

    def test_should_reject_success_exit_with_invalid_or_missing_batch(self):
        def invalid(*args):
            result = self.fake_session(*args)
            folder, record = args[1], args[2]
            path = folder / "final" / record["session_id"] / "batch.json"
            batch = campaign.read_json(path)
            batch["observations"][0]["valid"] = False
            campaign.atomic_json(path, batch)
            return result
        with patch.object(campaign, "idle"), patch.object(campaign, "run_session", side_effect=invalid) as run:
            with self.assertRaisesRegex(campaign.CampaignError, "incomplete_or_invalid"):
                campaign.run_campaign(self.args)
        self.assertEqual(run.call_count, 1)

    def test_should_refuse_existing_campaign_and_existing_calendar_evidence(self):
        folder = self.args.output_root / self.args.campaign_id
        folder.mkdir(parents=True)
        (folder / "preserve.txt").write_text("original")
        with self.assertRaisesRegex(campaign.CampaignError, "automatic resume"):
            campaign.run_campaign(self.args)
        self.assertEqual((folder / "preserve.txt").read_text(), "original")
        self.args.campaign_id = "another-campaign"
        campaign.atomic_json(folder / "batch.json", {"batch_id": "build-synthetic-01"})
        with self.assertRaisesRegex(campaign.CampaignError, "already has evidence"):
            campaign.run_campaign(self.args)
        self.assertFalse((self.args.output_root / self.args.campaign_id).exists())

    def test_should_stop_before_process_on_cancel_or_changed_config(self):
        def cancel(folder, seconds, deadline):
            campaign.request_cancel(folder, "synthetic")
            campaign.check_control(folder, deadline)
        with patch.object(campaign, "idle", side_effect=cancel), patch.object(campaign, "run_session") as run:
            with self.assertRaisesRegex(campaign.CampaignError, "cancel_requested"):
                campaign.run_campaign(self.args)
        run.assert_not_called()

    def test_should_reject_duplicate_calendar_and_wrong_frozen_binary(self):
        path = self.configs / "memory.json"
        config = campaign.read_json(path)
        config["session_ids"] = ["build-synthetic-01"]
        campaign.atomic_json(path, config)
        with self.assertRaisesRegex(campaign.CampaignError, "Duplicate"):
            campaign.prepare_inputs(self.configs, self.prepared, "synthetic")
        config["session_ids"] = ["memory-synthetic-01"]
        campaign.atomic_json(path, config)
        (self.root / "single_package.apk").write_bytes(b"changed")
        with self.assertRaisesRegex(campaign.CampaignError, "APK identity mismatch"):
            campaign.prepare_inputs(self.configs, self.prepared, "synthetic")

    def test_should_preserve_foreign_campaign_lock(self):
        path = self.root / "artifacts/data/.campaign-0012.lock"
        path.write_text("foreign evidence")
        with self.assertRaisesRegex(campaign.CampaignError, "lock exists"):
            campaign.run_campaign(self.args)
        self.assertEqual(path.read_text(), "foreign evidence")

    def test_should_capture_real_child_stdout_stderr_and_exit_without_hardware(self):
        folder = self.root / "artifacts/data/process"
        folder.mkdir()
        record = {"session_id": "synthetic"}
        command = [sys.executable, "-B", "-c", "import sys; print('install_started'); print('diagnostic', file=sys.stderr)"]
        result = campaign.run_session(command, folder, record, {}, lambda: None,
                                      time.monotonic() + 10, 10, 1)
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("install_started", Path(result["stdout"]).read_text())
        self.assertIn("diagnostic", Path(result["stderr"]).read_text())
        self.assertEqual(result["stdout_sha256"], campaign.sha(result["stdout"]))
        self.assertIn("install_started", self.out.getvalue())

    def test_should_request_cooperative_cancel_and_preserve_timeout_record(self):
        folder = self.root / "artifacts/data/timeout"
        folder.mkdir()
        record = {"session_id": "synthetic-timeout"}
        command = [sys.executable, "-B", "-c",
                   "import pathlib,time,sys; p=pathlib.Path(sys.argv[1]);\nwhile not p.exists(): time.sleep(.01)",
                   str(folder / "cancel.request")]
        with self.assertRaisesRegex(campaign.CampaignError, "session_timeout"):
            campaign.run_session(command, folder, record, {}, lambda: None,
                                 time.monotonic() + 10, 0.05, 2)
        result = record["execution"]
        self.assertTrue((folder / "cancel.request").exists())
        self.assertFalse(result["termination"]["forced_termination"])
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("stdout_sha256", result)

    def test_should_force_only_owned_process_when_cleanup_does_not_finish(self):
        folder = self.root / "artifacts/data/forced"
        folder.mkdir()
        process = Mock(pid=123456)
        process.wait.side_effect = [subprocess.TimeoutExpired("synthetic", 1), 9]
        process.poll.return_value = None
        with patch.object(campaign.subprocess, "run", return_value=Namespace(
                returncode=0, stdout="synthetic", stderr="")) as kill_tree:
            result = campaign.stop_owned_process(process, folder, 1, "synthetic")
        self.assertTrue(result["forced_termination"])
        self.assertTrue(result["device_cleanup_requires_review"])
        if campaign.os.name == "nt":
            self.assertEqual(kill_tree.call_args.args[0], ["taskkill", "/PID", "123456", "/T", "/F"])


if __name__ == "__main__":
    unittest.main()
