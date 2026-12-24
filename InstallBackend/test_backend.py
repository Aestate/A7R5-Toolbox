# SPDX-License-Identifier: GPL-3.0-only
"""Bounded host-side tests. The Native class is never instantiated."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import backend


def main_job(data_root, *, action="install", name="job", **overrides):
    """Create a job in the real task layout with its expected engine path."""
    data_root = Path(data_root)
    job = data_root / "InstallTasks" / name
    job.mkdir(parents=True, exist_ok=True)
    engine = data_root / "InstallRuntime" / "v1.0" / "A7R5-Studio" / "A7R5Studio" / "engine"
    request = dict(schema=1, action=action, approved=True, current="4.00",
                   engine=str(engine), **overrides)
    (job / "request.json").write_text(json.dumps(request))
    return job


class Fake:
    def __init__(self, *, ready=True, backup_ok=True, update_ok=True, changed=False, installed=False):
        self.ready, self.backup_ok, self.update_ok = ready, backup_ok, update_ok
        self.changed, self.installed = changed, installed
        self.calls = []
        self.raw = b"local test fixture only"
        digest = hashlib.sha256(self.raw).hexdigest()
        self.common = SimpleNamespace(PARTITION_BYTES=len(self.raw), SOURCE_SHA=digest,
                                      TARGET_SHA=digest if installed else "modified")
        self.base = dict(model="ILCE-7RM5", instance="fixture", kind="ordinary", location_id=123)

    def info(self):
        self.calls.append("info")

    def probe(self):
        self.calls.append("probe")
        return dict(model="ILCE-7RM5", driver_ready=self.ready, next_step="fixture")

    def identity(self):
        return dict(self.base, instance="changed" if self.changed else "fixture")

    def execute(self, request, job):
        self.calls.append(request["kind"])
        value = dict(kind=request["kind"], task_complete=True, device_IO=True, simulation=False,
                     can_replug=True, baseline=self.base)
        if request["kind"] == "backup":
            p = job / "session/partition1.logical.bin"
            p.parent.mkdir()
            p.write_bytes(self.raw)
            value.update(backup_complete=True, backup_sha256=self.common.SOURCE_SHA,
                         USB_recovered=True, preload_name="fixture", trust_state="installed" if self.installed else "original")
            if not self.backup_ok:
                value.update(task_complete=False, error="backup failed")
        else:
            value["report"] = {"complete_partition_readback_verified": self.update_ok}
            assert request["force_install"] is False
            manifest = json.loads(Path(request["backup_manifest"]).read_text())
            assert Path(manifest["backup_file"]).read_bytes() == self.raw
            if not self.update_ok:
                value.update(task_complete=False, error="write uncertain")
        return value


class ModelRecognition(unittest.TestCase):
    def setUp(self):
        self.item = dict(pid=0x0E0A, instance=r"USB\VID_054C&PID_0E0A\TEST",
                         desc="USB 大容量存储设备", friendly=None, service="USBSTOR")

    def test_generic_storage_requires_exact_bus_model(self):
        for label in ("USB 大容量存储设备", "USB Mass Storage Device", "USB 大量儲存裝置",
                      "USB 大容量儲存裝置", "USB 大容量記憶装置", "usb  Mass Storage DEVICE"):
            for service in ("USBSTOR", "WinUSB"):
                with self.subTest(label=label, service=service):
                    item = dict(self.item, service=service, desc=label)
                    seen = []
                    result = backend.storage_product([item], lambda i: seen.append(i) or "ILCE-7RM5")
                    self.assertEqual(seen, [item["instance"]])
                    self.assertEqual(result, [dict(item, desc="ILCE-7RM5")])
                    self.assertEqual(item["desc"], label)

    def test_original_path_and_ambiguous_devices_never_use_fallback(self):
        for changed in (dict(desc="ILCE-7RM5"), dict(desc="ILCE-7M4"), dict(desc=""),
                        dict(friendly="ILCE-7M4"), dict(service="USBCCGP"), dict(pid=0x336),
                        dict(instance=r"USB\VID_054C&PID_0E0A&MI_00\TEST"),
                        dict(instance=r"USB\VID_1111&PID_0E0A\TEST"),
                        dict(instance=r"USB\VID_054C&PID_0336\TEST"),
                        dict(instance=""), dict(instance=self.item["instance"] + "\n")):
            nodes = [dict(self.item, **changed)]
            self.assertIs(backend.storage_product(nodes, self.fail), nodes)
        for nodes in ([], [self.item, self.item]):
            self.assertIs(backend.storage_product(nodes, self.fail), nodes)

    def test_unverified_is_never_promoted(self):
        nodes = [dict(self.item, friendly="ILCE-7RM5")]
        for product in (None, "", "ILCE-7M4", "ILCE-7RM5C", "ILCE-7RM5 ", "USB Mass Storage Device"):
            self.assertIs(backend.storage_product(nodes, lambda _: product), nodes)
        def unavailable(_):
            raise PermissionError()
        self.assertIs(backend.storage_product(nodes, unavailable), nodes)

    def test_driver_assigned_label_requires_exact_usb_product(self):
        for service in ("WinUSB", "USBSTOR"):
            for desc, friendly in (("Sony A7R V", None), ("Sony A7R V", "Sony A7R V"),
                                   ("Sony  A7R V", "Sony A7R V")):
                with self.subTest(service=service, desc=desc, friendly=friendly):
                    item = dict(self.item, service=service, desc=desc, friendly=friendly)
                    seen = []
                    result = backend.storage_product([item], lambda i: seen.append(i) or "ILCE-7RM5")
                    self.assertEqual(seen, [item["instance"]])
                    self.assertEqual(result, [dict(item, desc="ILCE-7RM5")])
                    self.assertEqual((item["desc"], item["friendly"]), (desc, friendly))
        for changed in (dict(desc="Sony A7R IV"), dict(desc="Sony A7R V Service"),
                        dict(desc="ILCE-7M4"), dict(friendly="ILCE-7M4")):
            item = dict(self.item, service="WinUSB", desc="Sony A7R V")
            item.update(changed)
            nodes = [item]
            self.assertIs(backend.storage_product(nodes, self.fail), nodes)
        for product in (None, "", "ILCE-7M4", "ILCE-7RM5C", "Sony A7R V"):
            nodes = [dict(self.item, service="WinUSB", desc="Sony A7R V")]
            self.assertIs(backend.storage_product(nodes, lambda _: product), nodes)

    def test_device_property_contract(self):
        import ctypes as c
        from unittest.mock import patch, Mock
        raw = "ILCE-7RM5\0".encode("utf-16-le")
        def put(ptr, value):
            c.cast(ptr, c.POINTER(c.c_uint32))[0] = value
        def locate(node, instance, flags):
            self.assertEqual((instance.value, flags), (self.item["instance"], 0))
            put(node, 99)
            return 0
        def read(node, key, kind, buf, size, flags):
            self.assertEqual((node.value, flags), (99, 0))
            self.assertEqual(c.string_at(key, 20), bytes.fromhex("7e940b54408bbc45a8a26a0b894cbda204000000"))
            put(kind, dtype)
            put(size, n)
            c.memmove(buf, raw, len(raw))
            return rc
        cfg = SimpleNamespace(CM_Locate_DevNodeW=Mock(side_effect=locate), CM_Get_DevNode_PropertyW=Mock(side_effect=read))
        with patch.object(c, "WinDLL", create=True, return_value=cfg):
            for dtype, n, rc, expected in [(18, len(raw), 0, "ILCE-7RM5"), (7, len(raw), 0, None),
                                          (18, 2, 0, None), (18, 1026, 0, None), (18, 3, 0, None),
                                          (18, len(raw)+2, 0, None), (18, len(raw), 1, None)]:
                self.assertEqual(backend.bus_product(self.item["instance"]), expected)
            cfg.CM_Locate_DevNodeW.side_effect = lambda *_: 1
            self.assertIsNone(backend.bus_product(self.item["instance"]))


class ProbeConflict(unittest.TestCase):
    def setUp(self):
        self.device = SimpleNamespace(iProduct=2)
        self.fallback = dict(model="ILCE-7RM5", driver_ready=False, interface=None,
                             driver_error="configuration unavailable")
        self.ready = dict(model="ILCE-7RM5", driver_ready=True, interface={"number": 0})

    def check_once(self, value, result, index=2):
        calls = []

        def read(dev, slot):
            calls.append(slot)
            if isinstance(value, Exception):
                raise value
            return value

        util = SimpleNamespace(get_string=read)

        def probe():
            try:
                util.get_string(self.device, index)
            except OSError:
                pass
            return result

        actual = backend.checked_probe(probe, util)
        self.assertIs(util.get_string, read)
        self.assertEqual(calls, [index])
        return actual

    def test_conflict_survives_interface_error(self):
        actual = self.check_once("ILCE-7M4", self.fallback)
        self.assertIsNone(actual["model"])
        self.assertFalse(actual["driver_ready"])
        self.assertEqual(actual["next_step"], "机型或模式无法核实")
        self.assertEqual(self.fallback["model"], "ILCE-7RM5")

    def test_interface_alone_cannot_prove_a_model(self):
        for value in ("ILCE-7M4", "ILCE-7RM5C", None, ""):
            actual = self.check_once(value, dict(self.ready, model=value, next_step="ready"))
            self.assertFalse(actual["driver_ready"])
            self.assertIsNone(actual["model"])
            self.assertNotEqual(actual["next_step"], "ready")

    def test_storage_missing_or_matching_product_keeps_original_result(self):
        for value in (OSError("unavailable"), None, "", "ILCE-7RM5"):
            self.assertIs(self.check_once(value, self.fallback), self.fallback)

    def test_recheck_after_driver_change_and_unrelated_strings(self):
        self.assertIsNone(self.check_once("ILCE-7M4", self.fallback)["model"])
        self.assertIs(self.check_once("ILCE-7RM5", self.ready), self.ready)
        self.assertIs(self.check_once("Sony", self.ready, index=1), self.ready)

    def test_exception_restores_reader(self):
        def fail():
            raise ValueError("probe failed")
        original = lambda *_: None
        util = SimpleNamespace(get_string=original)
        with self.assertRaisesRegex(ValueError, "probe failed"):
            backend.checked_probe(fail, util)
        self.assertIs(util.get_string, original)


class UsbLocations(unittest.TestCase):
    def setUp(self):
        # Old IDs must be delegated byte-for-byte. Extended IDs never reach the old codec.
        def encode(bus, ports):
            self.assertLessEqual(max(ports), 15)
            return bus << 24 | sum(p << (20 - 4 * i) for i, p in enumerate(ports))

        def decode(value):
            if not 0 < value <= 0xffffffff or value & 15:
                raise ValueError("invalid legacy location")
            return value >> 24, [p for shift in (20, 16, 12, 8, 4) if (p := value >> shift & 15)]

        host = SimpleNamespace(winhost=SimpleNamespace(location_from_points=encode), physical_port=decode)
        backend.bind_usb_locations(host)
        self.encode, self.decode = host.winhost.location_from_points, host.physical_port

    def test_legacy_and_extended_roundtrip(self):
        self.assertEqual(self.encode(2, [15, 1, 2, 3, 4]), 0x02f12340)
        for bus, ports in [(0, [1]), (1, [15]), (2, [16]), (2, [17]), (2, [19]),
                           (5, [3, 19]), (5, [19, 3]), (255, [255, 1, 17, 2, 19])]:
            location = self.encode(bus, ports)
            self.assertEqual(self.encode(bus, tuple(ports)), location)
            self.assertEqual(self.decode(json.loads(json.dumps(location))), (bus, ports))

    def test_distinct_even_when_nibbles_would_collide(self):
        paths = [(2, [19]), (3, [3]), (2, [17]), (3, [1]), (2, [1, 19]),
                 (2, [1, 3]), (2, [19, 1]), (3, [19])]
        self.assertEqual(len({self.encode(*path) for path in paths}), len(paths))

    def test_malformed_locations_rejected(self):
        for bus, ports in [(-1, [17]), (256, [17]), (True, [19]), (1, []), (1, [1] * 6),
                           (1, [0]), (1, [19, 0]), (1, [256]), (1, [False]), (1, ["19"])]:
            with self.assertRaises(ValueError):
                self.encode(bus, ports)
        for value in (None, True, -1, 0, "19", "usb8:", "usb8:001", "usb8:0101",
                      "usb8:011300", "usb8:01zz", "usb8:01130101010101"):
            with self.assertRaises(ValueError):
                self.decode(value)


class BackendTests(unittest.TestCase):
    def run_case(self, fake, action="install", approved=True):
        with TemporaryDirectory() as d:
            p = Path(d)
            return backend.execute(dict(action=action, approved=approved, current="4.00"),
                                   p, fake, backend.Events(p/"events.jsonl"))

    def test_success_and_manifest(self):
        fake = Fake()
        self.assertEqual(self.run_case(fake)["state"], "prepared")
        self.assertEqual(fake.calls, ["probe", "backup", "update"])

    def test_not_ready_no_backup(self):
        f = Fake(ready=False)
        with self.assertRaises(ValueError): self.run_case(f)
        self.assertEqual(f.calls, ["probe"])

    def test_backup_failure_no_write(self):
        f = Fake(backup_ok=False)
        self.assertEqual(self.run_case(f)["stage"], "backup")
        self.assertNotIn("update", f.calls)

    def test_device_change_no_write(self):
        f = Fake(changed=True)
        with self.assertRaises(ValueError): self.run_case(f)
        self.assertNotIn("update", f.calls)

    def test_changed_high_port_stops_before_update(self):
        f = Fake()
        f.base.update(location_id="usb8:0113", bus=1, ports=[19])
        f.identity = lambda: dict(f.base, location_id="usb8:0111", ports=[17])
        with self.assertRaisesRegex(ValueError, "连接位置"):
            self.run_case(f)
        self.assertEqual(f.calls, ["probe", "backup"])

    def test_matching_instance_without_location_is_not_continuity(self):
        f = Fake()
        del f.base["location_id"]
        with self.assertRaisesRegex(ValueError, "连接位置"):
            self.run_case(f)
        self.assertEqual(f.calls, ["probe", "backup"])

    def test_unknown_write_result_preserved(self):
        f = Fake(update_ok=False)
        self.assertFalse(self.run_case(f)["task_complete"])
        self.assertEqual(f.calls.count("update"), 1)

    def test_native_verified_host_readback_timeout_is_prepared_with_note(self):
        class NativeOnly(Fake):
            def execute(self, request, job):
                value = super().execute(request, job)
                if request["kind"] == "update":
                    value["report"] = {
                        "complete_partition_readback_verified": False,
                        "native_partition_verified": True,
                        "host_readback_timeout": True,
                        "native_write_complete": True,
                        "native_full_readback_verified": True,
                        "native_reopened_readback_verified": True,
                    }
                return value
        result = self.run_case(NativeOnly())
        self.assertEqual(result["state"], "prepared")
        self.assertTrue(result["task_complete"])
        self.assertTrue(result["native_verified_only"])
        self.assertIn("主机全分区回读因USB超时未完成", result["message"])

    def test_host_readback_timeout_without_native_proof_stays_unknown(self):
        class MissingProof(Fake):
            def execute(self, request, job):
                value = super().execute(request, job)
                if request["kind"] == "update":
                    value["report"] = {
                        "complete_partition_readback_verified": False,
                        "native_partition_verified": True,
                        "host_readback_timeout": True,
                        "native_write_complete": True,
                        "native_full_readback_verified": False,
                        "native_reopened_readback_verified": True,
                    }
                return value
        result = self.run_case(MissingProof())
        self.assertEqual(result["state"], "incomplete")
        self.assertTrue(result["write_result_unknown"])
        self.assertFalse(result["can_replug"])

    def test_already_prepared(self):
        f = Fake(installed=True)
        self.assertTrue(self.run_case(f)["already_prepared"])
        self.assertNotIn("update", f.calls)

    def test_perdevice_installed_target_is_already_prepared(self):
        class PerDeviceInstalled(Fake):
            def execute(self, request, job):
                value = super().execute(request, job)
                if request["kind"] == "backup":
                    value.update(trust_state="installed", perdevice_installed=True)
                return value
        f = PerDeviceInstalled(installed=True)
        f.common.TARGET_SHA = "fixed-target-not-this-device"
        result = self.run_case(f)
        self.assertTrue(result["already_prepared"])
        self.assertEqual(result["state"], "prepared")
        self.assertNotIn("update", f.calls)

    def test_preimage_mismatch(self):
        f = Fake()
        original = f.execute

        def execute(request, job):
            value = original(request, job)
            if request["kind"] == "backup":
                value["trust_state"] = "unsupported"
            return value

        f.execute = execute
        with self.assertRaises(ValueError): self.run_case(f)
        self.assertNotIn("update", f.calls)

    def test_preimage_error_detail_is_reported(self):
        class Detailed(Fake):
            def execute(self, request, job):
                value = super().execute(request, job)
                if request["kind"] == "backup":
                    value["trust_state"] = "unsupported"
                    value["preimage_error"] = "p1chksum 与 vmlinux/initrd 不一致"
                return value
        with self.assertRaisesRegex(ValueError, "p1chksum 与 vmlinux/initrd 不一致"):
            self.run_case(Detailed())

    def test_perdevice_original_trust_state_is_not_compared_with_fixed_hash(self):
        f = Fake()
        f.common.SOURCE_SHA = "fixed-preimage-hash-not-this-device"
        f.common.TARGET_SHA = "fixed-target-hash"
        original = f.execute

        def execute(request, job):
            value = original(request, job)
            if request["kind"] == "backup":
                value["backup_sha256"] = hashlib.sha256(f.raw).hexdigest()
                value["trust_state"] = "original"
            return value

        f.execute = execute
        outcome = self.run_case(f)
        self.assertEqual(outcome["state"], "prepared")
        self.assertEqual(f.calls, ["probe", "backup", "update"])

    def test_confirmation(self):
        f = Fake()
        with self.assertRaises(ValueError): self.run_case(f, approved=False)
        self.assertEqual(f.calls, [])

    def test_info_does_not_probe(self):
        f = Fake()
        self.assertTrue(self.run_case(f, "info")["task_complete"])
        self.assertEqual(f.calls, ["info"])

    def test_failed_job_not_replayed(self):
        with TemporaryDirectory() as d:
            job = main_job(d)
            f = Fake(update_ok=False)
            self.assertEqual(backend.main(["--job",str(job)],lambda _:f),1)
            self.assertEqual(backend.main(["--job",str(job)],lambda _:f),3)
            self.assertEqual(f.calls.count("update"),1)

    def test_exception_keeps_update_stage(self):
        class Broken(Fake):
            def execute(self, request, job):
                if request["kind"] == "update":
                    raise RuntimeError("interrupted")
                return super().execute(request, job)
        with TemporaryDirectory() as d:
            job=main_job(d)
            self.assertEqual(backend.main(["--job",str(job)],lambda _:Broken()),1)
            result=json.loads((job/"summary.json").read_text())
            self.assertEqual(result["stage"],"update")
            self.assertTrue(result["write_result_unknown"])
            self.assertFalse(result["can_replug"])

    def test_unconfirmed_usb_is_explicit(self):
        result=self.run_case(Fake())
        self.assertTrue(result["task_complete"])
        self.assertTrue(result["screen_confirmation_pending"])
        self.assertFalse(result["USB_recovered"])

    def test_missing_identity_not_a_match(self):
        self.assertFalse(backend.same_camera({}, {}))

    def test_backup_recovery_must_be_positive(self):
        for recovered, error in [(False, None), (True, "changed"), (None, None)]:
            class Uncertain(Fake):
                def execute(self, request, job):
                    return dict(super().execute(request,job), USB_recovered=recovered, recovery_error=error)
            f = Uncertain()
            result = self.run_case(f)
            self.assertEqual(result["state"], "connection-uncertain")
            self.assertEqual(f.calls, ["probe", "backup"])

    def test_negative_readback_is_not_success(self):
        class Contradiction(Fake):
            def execute(self, request, job):
                return dict(super().execute(request,job),report={"complete_partition_readback_verified":False})
        self.assertTrue(self.run_case(Contradiction())["write_result_unknown"])

    def test_failure_before_device_io(self):
        class Early(Fake):
            def execute(self,request,job):
                return dict(kind="backup", device_IO=False,task_complete=False,can_replug=True,error="early")
        result=self.run_case(Early())
        self.assertEqual(result["state"],"not-started")
        self.assertFalse(result["device_IO"])

    def test_failed_first_read_does_not_start_update_or_report_usb_restored(self):
        class FirstRead(Fake):
            def execute(self, request, job):
                self.calls.append(request["kind"])
                return dict(kind="backup", device_IO=True, task_complete=False, can_replug=False,
                            error="0x10000006", report=dict(fixed_writes_attempted=0, partition_writes=0,
                                service_start_requested=True, service_stop_attempts=0, recovery_required=True))
        fake = FirstRead()
        result = self.run_case(fake)
        self.assertEqual(fake.calls, ["probe", "backup"])
        self.assertEqual(result["state"], "incomplete")
        self.assertFalse(result["can_replug"])
        self.assertFalse(result.get("USB_recovered"))

    def test_engine_pre_service_response_is_not_an_exit_after_service_started(self):
        for requested in (False, True, None):
            with self.subTest(requested=requested):
                class Stopped(Fake):
                    def execute(self, request, job):
                        return dict(kind="backup", device_IO=True, task_complete=False, can_replug=True,
                                    recovery_kind="pre_service_failure", report=dict(service_start_requested=requested))
                result = self.run_case(Stopped())
                self.assertEqual(result["can_replug"], requested is False)
                self.assertFalse(result["task_complete"])

    def test_rejected_absent_capture_message_separates_cleanup_and_usb_recovery(self):
        class RejectedAbsent(Fake):
            def execute(self, request, job):
                self.calls.append(request["kind"])
                if request["kind"] == "update": raise RuntimeError("update must not start")
                return dict(kind="backup", device_IO=True, task_complete=False, can_replug=False,
                            USB_recovered=False, error="RuntimeError: 机内未确认预加载配置为原厂缺失",
                            report=dict(preload_host_state="unreadable", capture_native_exit_code=42,
                                        fixed_writes_attempted=2, trigger_attempts=1, partition_writes=0,
                                        capture_verified=False, backup_persisted=False))
        fake = RejectedAbsent()
        result = self.run_case(fake)
        self.assertEqual(fake.calls, ["probe", "backup"])
        self.assertEqual(result["state"], "incomplete")
        self.assertFalse(result["task_complete"])
        self.assertFalse(result["can_replug"])
        self.assertNotIn("USB_recovered", result)
        self.assertEqual(result["message"],
                         "备份未完成，未进入更新器分区写入。机身已执行临时操作，连接恢复尚未确认。"
                         "请保留供电、连接和任务记录，勿重复安装。")

    def test_isolated_native_adapter_loads_cleanup_without_usb(self):
        import subprocess
        import sys
        program = """
import runpy, sys, types
ns = runpy.run_path(sys.argv[1])
class FileResultError(ValueError):
    action, path, result = "read", "/etc/ld.so.preload", 0x10000006
error = FileResultError()
class Operation:
    may_have_written, safe_to_stop = False, False
    def __call__(self, driver, output, log, report):
        raise error
sys.modules["capture_operation"] = types.SimpleNamespace(Operation=Operation)
sys.modules["transport"] = types.SimpleNamespace(FileResultError=FileResultError)
def execute(action, request, job):
    if request["kind"] == "update":
        return {"unchanged": True}
    report = dict(upload_stage="not_started", fixed_writes_attempted=0,
                  trigger_attempts=0, partition_writes=0, camera_file_write_commands_sent=False,
                  preload_written=False, debug_commands_sent=False, loader_upload_attempted=False,
                  upload_complete=False, loader_execution_observed=False)
    operation = Operation()
    try:
        operation(None, None, None, report)
    except FileResultError as caught:
        assert caught is error
    return {"cleanup": operation.safe_to_stop, "marker": report.get("backup_pre_upload_cleanup")}
native = ns["Native"].__new__(ns["Native"])
native.boot = types.SimpleNamespace(execute=execute)
assert native.execute({"kind":"update"}, None) == {"unchanged":True}
assert native.execute({"kind":"backup"}, None) == {"cleanup":True,"marker":True}
"""
        with TemporaryDirectory() as unrelated:
            result = subprocess.run(
                [sys.executable, "-I", "-B", "-c", program, str(Path(backend.__file__).resolve())],
                cwd=unrelated, capture_output=True, text=True, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_session_evidence_conflicts_with_not_started(self):
        for marker in ("session", "session-result.json", "ATTEMPT_LOCK", "report"):
            with self.subTest(marker=marker):
                class Conflict(Fake):
                    def execute(self, request, job):
                        if marker != "report":
                            (job / marker).touch()
                        return dict(kind="backup", task_complete=False, can_replug=True,
                                    device_IO=False, report={} if marker == "report" else None)
                result = self.run_case(Conflict())
                self.assertEqual(result["state"], "incomplete")
                self.assertFalse(result["can_replug"])

    def test_malformed_write_receipt_does_not_inherit_backup_status(self):
        for malformed in (None, [], {"report": None}, {"report": []}):
            with self.subTest(value=malformed), TemporaryDirectory() as d:
                class Malformed(Fake):
                    def execute(self, request, job):
                        good = super().execute(request, job)
                        if request["kind"] == "backup":
                            return good
                        return dict(good, **malformed) if isinstance(malformed, dict) else malformed
                job = main_job(d)
                fake = Malformed()
                self.assertEqual(backend.main(["--job", str(job)], lambda _: fake), 1)
                result = json.loads((job/"summary.json").read_text())
                self.assertTrue(result["write_result_unknown"])
                self.assertFalse(result["can_replug"])
                self.assertFalse(result.get("USB_recovered"))
                self.assertEqual(fake.calls.count("update"), 1)

    def test_orphan_install_not_reentered(self):
        with TemporaryDirectory() as d:
            old=main_job(d, name="old")
            job=main_job(d, name="new")
            (old/"STARTED").mkdir()
            f=Fake()
            self.assertEqual(backend.main(["--job",str(job)],lambda _:f),1)
            self.assertEqual(f.calls,[])

    def test_confirmed_absent_preload_is_written_to_manifest(self):
        with TemporaryDirectory() as d:
            p = Path(d)
            fake = Fake()
            original = fake.execute

            def execute(request, job):
                value = original(request, job)
                if request["kind"] == "backup":
                    value.update(preload_name="stock-absent", preload_state="absent")
                return value

            fake.execute = execute
            outcome = backend.execute(dict(action="install", approved=True, current="4.00"),
                                      p, fake, backend.Events(p / "events.jsonl"))
            self.assertEqual(outcome["state"], "prepared")
            manifest = json.loads((p / "backup/backup-manifest.json").read_text())
            self.assertEqual(manifest["preload_name"], "stock-absent")
            self.assertEqual(manifest["preload_state"], "absent")
            self.assertEqual(fake.calls, ["probe", "backup", "update"])

    def test_absent_name_without_confirmed_state_stops_before_update(self):
        with TemporaryDirectory() as d:
            p = Path(d)
            fake = Fake()
            original = fake.execute

            def execute(request, job):
                value = original(request, job)
                if request["kind"] == "backup":
                    value.update(preload_name="stock-absent")
                    value.pop("preload_state", None)
                return value

            fake.execute = execute
            with self.assertRaisesRegex(ValueError, "缺失预加载状态"):
                backend.execute(dict(action="install", approved=True, current="4.00"),
                                p, fake, backend.Events(p / "events.jsonl"))
            self.assertEqual(fake.calls, ["probe", "backup"])


if __name__ == "__main__":
    unittest.main()
