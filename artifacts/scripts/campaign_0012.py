"""Fresh-only, assisted serial campaign for the four frozen benchmark calendars.

Owns only its session subprocesses. It never changes power settings, clicks UI,
repeats attempts, or resumes interrupted output. A human/agent audit is required
before any subsequent acquisition using a newly documented configuration.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
METRICS = ("build", "cold-start", "memory", "navigation")
SESSION_SCRIPT = Path(__file__).with_name("session_0012.py")


class CampaignError(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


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


def event(kind, **fields):
    print(json.dumps({"campaign_status": kind, "at_utc": now(), **fields},
                     ensure_ascii=False, allow_nan=False), flush=True)


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", value):
        raise CampaignError("Invalid campaign/session identifier")
    return value


def positive(value, name):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise CampaignError("Invalid finite positive deadline: " + name)
    return value


def prepare_inputs(config_dir, prepared_from, serial):
    if not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]+", serial):
        raise CampaignError("Explicit Android serial required")
    plans, positions = [], set()
    for metric in METRICS:
        path = (Path(config_dir) / (metric + ".json")).resolve(strict=True)
        config = read_json(path)
        if (config.get("metric") != metric or config.get("protocol_version") != "2.0.1"
                or config.get("status") != "frozen" or config.get("mode") != "release"):
            raise CampaignError("Expected frozen release 2.0.1 configuration for " + metric)
        ids = config.get("session_ids")
        if not isinstance(ids, list) or not ids:
            raise CampaignError("Empty or invalid calendar: " + metric)
        positive(config.get("session_idle_seconds"), "session_idle_seconds")
        for field in ("warmup_pairs", "observation_pairs"):
            if type(config.get(field)) is not int or config[field] < 1:
                raise CampaignError("Invalid pair count: " + metric + ":" + field)
        if metric != "build" and config.get("expected_device", {}).get("serial") != serial:
            raise CampaignError("Serial disagrees with frozen device: " + metric)
        for sid in ids:
            identifier(sid)
            if sid in positions:
                raise CampaignError("Duplicate calendar position: " + sid)
            positions.add(sid)
            plans.append({"metric": metric, "session_id": sid, "config": str(path),
                          "config_sha256": sha(path), "idle_seconds": config["session_idle_seconds"],
                          "warmup_pairs": config["warmup_pairs"],
                          "observation_pairs": config["observation_pairs"], "status": "not_started"})
    prepared_path = Path(prepared_from).resolve(strict=True)
    prepared = read_json(prepared_path)
    for key in ("single_package", "multi_package"):
        item = prepared.get("apps", {}).get(key, {})
        if not isinstance(item.get("path"), str):
            raise CampaignError("Prepared APK path missing: " + key)
        path = (ROOT / item["path"]).resolve(strict=True)
        if path.stat().st_size != item.get("bytes") or sha(path) != item.get("sha256"):
            raise CampaignError("Prepared APK identity mismatch: " + key)
    return plans, {"path": str(prepared_path), "sha256": sha(prepared_path)}


def require_unused_positions(plans, data_root):
    wanted = {p["session_id"] for p in plans}
    for batch in Path(data_root).rglob("batch.json"):
        # Existing evidence is read, never repaired or overwritten by a campaign.
        try:
            previous = read_json(batch)
        except (OSError, ValueError) as error:
            raise CampaignError("Cannot audit an existing batch: " + str(batch)) from error
        if previous.get("batch_id") in wanted:
            raise CampaignError("Calendar position already has evidence: " + str(batch))


@contextmanager
def campaign_lock(path, campaign_id):
    try:
        with Path(path).open("x", encoding="utf-8") as stream:
            json.dump({"owner_pid": os.getpid(), "campaign_id": campaign_id, "at_utc": now()}, stream)
    except FileExistsError as error:
        raise CampaignError("Campaign lock exists; review owner/evidence, never auto-remove") from error
    try:
        yield
    finally:
        # Remove only the exact lock still owned by this process and campaign.
        if Path(path).exists():
            current = read_json(path)
            if current.get("owner_pid") == os.getpid() and current.get("campaign_id") == campaign_id:
                Path(path).unlink()


def check_control(folder, deadline):
    if (Path(folder) / "cancel.request").exists():
        raise CampaignError("campaign_cancel_requested")
    if time.monotonic() >= deadline:
        raise CampaignError("campaign_timeout")


def idle(folder, seconds, deadline):
    end = time.monotonic() + seconds
    while True:
        check_control(folder, deadline)
        remaining = end - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(0.25, remaining))


def request_cancel(folder, reason):
    path = Path(folder) / "cancel.request"
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump({"at_utc": now(), "reason": reason, "owner_pid": os.getpid()}, stream)
    except FileExistsError:
        pass


def stop_owned_process(process, folder, grace_seconds, reason):
    request_cancel(folder, reason)
    report = {"session_pid": process.pid, "cancel_requested_at_utc": now(),
              "grace_seconds": grace_seconds, "forced_termination": False}
    try:
        report["exit_code"] = process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        report["forced_termination"] = True
        if os.name == "nt":
            try:
                result = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                        capture_output=True, text=True, timeout=15)
                report.update(tree_exit_code=result.returncode, tree_stdout=result.stdout,
                              tree_stderr=result.stderr)
            except (OSError, subprocess.TimeoutExpired) as error:
                report["tree_error"] = str(error)
        if process.poll() is None:
            process.kill()
        try:
            report["exit_code"] = process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            report["process_exit_unverified"] = True
        report["device_cleanup_requires_review"] = True
    report["finished_at_utc"] = now()
    return report


def run_session(command, folder, record, state, persist, campaign_deadline,
                session_timeout, cleanup_grace):
    log_dir = Path(folder) / "session-logs"
    log_dir.mkdir(exist_ok=True)
    prefix = log_dir / record["session_id"]
    output, readers, process = queue.Queue(), [], None
    result = {"started_at_utc": now(), "command": command,
              "timeout_seconds": session_timeout,
              "stdout": str(prefix) + ".stdout.log",
              "stderr": str(prefix) + ".stderr.log"}

    def pump(source, destination, label):
        try:
            for line in iter(source.readline, b""):
                destination.write(line)
                destination.flush()
                output.put((label, line))
        except Exception as error:
            output.put(("reader_error", (label + ":" + str(error)).encode("utf-8")))
        finally:
            source.close()

    def relay():
        while True:
            try:
                label, raw = output.get_nowait()
            except queue.Empty:
                return
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if label == "reader_error":
                result.setdefault("log_capture_errors", []).append(text)
            print(json.dumps({"session_id": record["session_id"], "stream": label,
                              "session_output": text}, ensure_ascii=False), flush=True)

    with Path(result["stdout"]).open("xb") as out, Path(result["stderr"]).open("xb") as err:
        try:
            process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       shell=False)
            result["session_pid"] = process.pid
            record["execution"] = result
            persist()
            for source, destination, label in ((process.stdout, out, "stdout"), (process.stderr, err, "stderr")):
                thread = threading.Thread(target=pump, args=(source, destination, label), daemon=True)
                readers.append(thread)
                thread.start()
            session_deadline = time.monotonic() + session_timeout
            while True:
                relay()
                check_control(folder, campaign_deadline)
                if time.monotonic() >= session_deadline:
                    raise CampaignError("session_timeout:" + record["session_id"])
                try:
                    result["exit_code"] = process.wait(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    pass
        except BaseException as error:
            result["error"] = type(error).__name__ + ":" + str(error)
            if process is not None and process.poll() is None:
                result["termination"] = stop_owned_process(process, folder, cleanup_grace, result["error"])
                result["exit_code"] = process.poll()
            raise
        finally:
            for thread in readers:
                thread.join(timeout=2)
            relay()
            if any(thread.is_alive() for thread in readers):
                result.setdefault("log_capture_errors", []).append("reader_did_not_finish")
            out.flush()
            err.flush()
            result["stdout_sha256"] = sha(result["stdout"])
            result["stderr_sha256"] = sha(result["stderr"])
            result["finished_at_utc"] = now()
            record["execution"] = result
            persist()
    if result.get("log_capture_errors"):
        raise CampaignError("Session log capture incomplete")
    return result


def require_successful_batch(path, record):
    batch = read_json(path)
    expected = 2 * (record["warmup_pairs"] + record["observation_pairs"])
    observations = batch.get("observations", [])
    if (batch.get("batch_id") != record["session_id"] or batch.get("metric") != record["metric"]
            or batch.get("phase") != "final" or batch.get("protocol_version") != "2.0.1"
            or batch.get("configuration_sha256") != record["config_sha256"]
            or batch.get("status") != "passed" or batch.get("session_complete") is not True
            or len(observations) != expected or any(row.get("valid") is not True for row in observations)
            or batch.get("cleanup_failure") or batch.get("display_policy", {}).get("restored") is False):
        raise CampaignError("session_data_incomplete_or_invalid:" + record["session_id"])
    return {"path": str(path), "sha256": sha(path), "status": batch["status"],
            "observations": len(observations), "session_complete": True}


def run_campaign(args):
    identifier(args.campaign_id)
    for key in ("session_timeout_seconds", "campaign_timeout_seconds", "cleanup_grace_seconds"):
        positive(getattr(args, key), key)
    output_root = args.output_root.resolve()
    if not output_root.is_relative_to(ROOT / "artifacts/data"):
        raise CampaignError("Campaign output must remain under repository artifacts/data")
    folder = output_root / args.campaign_id
    if folder.exists():
        raise CampaignError("Campaign directory already exists; automatic resume is forbidden")
    plans, prepared = prepare_inputs(args.config_dir, args.prepared_from, args.serial)
    lock_path = ROOT / "artifacts/data/.campaign-0012.lock"
    with campaign_lock(lock_path, args.campaign_id):
        require_unused_positions(plans, ROOT / "artifacts/data")
        folder.mkdir(parents=True, exist_ok=False)
        (folder / ".gitignore").write_text("*.apk\n**/*.apk\n", encoding="utf-8")
        (folder / ".gitattributes").write_text("*.log -text\n**/*.log -text\n", encoding="utf-8")
        state = {"schema_version": 1, "mode": "assisted", "campaign_id": args.campaign_id,
                 "owner_pid": os.getpid(), "status": "preparing", "started_at_utc": now(),
                 "protocol_version": "2.0.1", "metric_order": list(METRICS), "serial": args.serial,
                 "prepared_from": prepared, "session_script": str(SESSION_SCRIPT),
                 "session_script_sha256": sha(SESSION_SCRIPT), "campaign_script_sha256": sha(__file__),
                 "session_timeout_seconds": args.session_timeout_seconds,
                 "campaign_timeout_seconds": args.campaign_timeout_seconds,
                 "cleanup_grace_seconds": args.cleanup_grace_seconds, "sessions": plans,
                 "resume_policy": "fresh_only_no_replacement_no_automatic_resume"}
        persist = lambda: atomic_json(folder / "campaign.json", state)
        persist()
        deadline = time.monotonic() + args.campaign_timeout_seconds
        try:
            state["status"] = "running"
            persist()
            for record in plans:
                check_control(folder, deadline)
                if (sha(record["config"]) != record["config_sha256"] or
                        sha(SESSION_SCRIPT) != state["session_script_sha256"] or
                        sha(prepared["path"]) != prepared["sha256"]):
                    raise CampaignError("Campaign inputs changed after preparation")
                record.update(status="idle", idle_started_at_utc=now())
                state["current_session"] = record["session_id"]
                persist()
                event("session_idle", session_id=record["session_id"], seconds=record["idle_seconds"])
                idle(folder, record["idle_seconds"], deadline)
                record.update(status="running", idle_finished_at_utc=now())
                persist()
                command = [sys.executable, "-B", str(SESSION_SCRIPT), "--assisted",
                           "--campaign-dir", str(folder), "--metric", record["metric"],
                           "--config", record["config"], "--phase", "final",
                           "--batch-id", record["session_id"], "--output-root", str(folder),
                           "--serial", args.serial, "--prepared-from", prepared["path"]]
                if args.adb:
                    command += ["--adb", str(args.adb.resolve())]
                event("session_started", session_id=record["session_id"], metric=record["metric"])
                execution = run_session(command, folder, record, state, persist, deadline,
                                        args.session_timeout_seconds, args.cleanup_grace_seconds)
                if execution["exit_code"] != 0:
                    raise CampaignError("session_process_failed:" + record["session_id"])
                batch_path = folder / "final" / record["session_id"] / "batch.json"
                record["batch"] = require_successful_batch(batch_path, record)
                record["status"] = "passed"
                persist()
                event("session_passed", session_id=record["session_id"])
            state.update(status="attempts_completed", finished_at_utc=now())
            persist()
            event("attempts_completed", campaign_dir=str(folder), sessions=len(plans))
            return folder, state
        except BaseException as error:
            for record in plans:
                if record["status"] in ("idle", "running"):
                    record["status"] = "interrupted_review_required"
            state.update(status="interrupted_review_required", finished_at_utc=now(),
                         error=type(error).__name__ + ":" + str(error))
            request_cancel(folder, state["error"])
            persist()
            event("interrupted_review_required", campaign_dir=str(folder), error=state["error"],
                  remaining=[p["session_id"] for p in plans if p["status"] != "passed"])
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--config-dir", type=Path, default=ROOT / "docs/benchmarks/protocol_v2_1")
    parser.add_argument("--prepared-from", type=Path, required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--adb", type=Path)
    parser.add_argument("--output-root", type=Path, default=ROOT / "artifacts/data/benchmark_runs_v2")
    parser.add_argument("--session-timeout-seconds", type=float, default=7200)
    parser.add_argument("--campaign-timeout-seconds", type=float, default=21600)
    parser.add_argument("--cleanup-grace-seconds", type=float, default=180)
    args = parser.parse_args()
    try:
        run_campaign(args)
    except (CampaignError, OSError, ValueError) as error:
        event("failed", error=type(error).__name__ + ":" + str(error))
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
