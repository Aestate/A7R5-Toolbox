# SPDX-License-Identifier: GPL-3.0-only
"""Focused checks for the narrow host-timeout proof helpers."""
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engine_compat import host_resilience


class USBTimeoutError(Exception):
    pass


class HostResilienceChecks(unittest.TestCase):
    def setUp(self):
        self.candidate = b"verified candidate bytes"
        self.sha = hashlib.sha256(self.candidate).hexdigest()
        self.report = {
            "native_write_complete": True,
            "native_full_readback_verified": True,
            "native_reopened_readback_verified": True,
            "native_logical_partition_sha256": self.sha,
        }
        self.options = dict(force=False, sector_readback=False,
                            expected_preload_absent=True)

    def test_native_proof_requires_all_three_flags_and_both_hashes(self):
        self.assertTrue(host_resilience.native_write_proof(self.report, self.sha, self.candidate))
        for key in ("native_write_complete", "native_full_readback_verified",
                    "native_reopened_readback_verified"):
            broken = dict(self.report)
            broken[key] = False
            self.assertFalse(host_resilience.native_write_proof(broken, self.sha, self.candidate))
        self.assertFalse(host_resilience.native_write_proof(
            dict(self.report, native_logical_partition_sha256="0" * 64), self.sha, self.candidate))
        self.assertFalse(host_resilience.native_write_proof(self.report, self.sha, b"other"))

    def test_state_repeat_timeout_only_after_full_proof_and_host_readback_path(self):
        self.assertTrue(host_resilience.state_repeat_timeout_allowed(
            self.report, self.sha, self.candidate, error=USBTimeoutError(), **self.options))
        self.assertFalse(host_resilience.state_repeat_timeout_allowed(
            self.report, self.sha, self.candidate, error=OSError("timeout"), **self.options))
        for key, value in (("force", True), ("sector_readback", True),
                           ("expected_preload_absent", False)):
            opts = dict(self.options)
            opts[key] = value
            self.assertFalse(host_resilience.state_repeat_timeout_allowed(
                self.report, self.sha, self.candidate, error=USBTimeoutError(), **opts))
        broken = dict(self.report)
        broken["native_reopened_readback_verified"] = False
        self.assertFalse(host_resilience.state_repeat_timeout_allowed(
            broken, self.sha, self.candidate, error=USBTimeoutError(), **self.options))


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeHost:
    def __init__(self, snapshots):
        self.snapshots = snapshots
        self.index = 0
        self.calls = []

    def snapshot(self, job, label, timeout=5, location=None):
        value = dict(self.snapshots[min(self.index, len(self.snapshots) - 1)])
        self.index += 1
        self.calls.append((label, timeout, location))
        (Path(job) / (label + ".json")).write_text(json.dumps(value), encoding="utf-8")
        if value.get("kind") != "absent" and value.get("location_id") != location:
            raise ValueError("本次检查期间USB位置变化，请重新发起检查")
        return value


class PairedTransitionChecks(unittest.TestCase):
    def setUp(self):
        self.before = dict(location_id="usb8:0117", media=[], drivers=["WinUSB"])
        self.clock = FakeClock()
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    @staticmethod
    def ordinary(location="usb8:0117"):
        return dict(kind="ordinary", location_id=location, media=[], drivers=["WinUSB"],
                    pid=0x0E0A, present=True)

    @staticmethod
    def transition(location="usb8:0109"):
        return dict(kind="transition", location_id=location, media=[], drivers=[],
                    pid=0x096F, present=True)

    def observe(self, snapshots, seconds=30):
        host = FakeHost(snapshots)
        return host, host_resilience.observe_with_paired_transition(
            host, self.before, self.tmp.name, seconds=seconds, interval=1,
            clock=self.clock, sleep=self.clock.sleep)

    def test_paired_transition_does_not_abort_recovery(self):
        host, proof = self.observe([self.transition(), self.transition(),
                                    self.ordinary(), self.ordinary()])
        self.assertTrue(proof["recovered"])
        self.assertEqual([item["location_id"] for item in proof["observations"]],
                         ["usb8:0109", "usb8:0109", "usb8:0117", "usb8:0117"])
        self.assertTrue(all(call[2] == self.before["location_id"] for call in host.calls))

    def test_transition_alone_is_not_recovery(self):
        _, proof = self.observe([self.transition(), self.transition()], seconds=2)
        self.assertFalse(proof["recovered"])

    def test_ordinary_on_different_location_still_fails(self):
        with self.assertRaisesRegex(ValueError, "USB位置变化"):
            self.observe([self.ordinary("usb8:0109")])


class BulkReadTimeoutChecks(unittest.TestCase):
    def test_default_ceiling_is_30s_and_only_widens_the_8s_cap(self):
        seen = []

        class FakeDevice:
            @staticmethod
            def read(device, endpoint, size_or_buffer, timeout=None):
                seen.append(timeout)
                return b""

        core = types.ModuleType("usb.core")
        core.Device = FakeDevice
        usb = types.ModuleType("usb")
        usb.core = core
        with patch.dict(sys.modules, {"usb": usb, "usb.core": core}):
            original = FakeDevice.read
            with host_resilience.longer_bulk_reads():
                FakeDevice.read(None, 0, 1, timeout=8000)
                FakeDevice.read(None, 0, 1, timeout=4000)
            self.assertIs(FakeDevice.read, original)
        self.assertEqual(seen, [30000, 4000])
        self.assertEqual(host_resilience.BULK_READ_TIMEOUT_MS, 30000)


if __name__ == "__main__":
    unittest.main()
