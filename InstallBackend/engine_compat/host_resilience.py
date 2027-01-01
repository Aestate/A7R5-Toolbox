"""Host-side resilience for transient USB/Windows stalls.

These helpers do not change the camera protocol or the fixed-read/write
allowlists.  They only give a healthy-but-slow device more time, retry a
Windows file replace that antivirus briefly holds open, and classify the
timeout exception used by the two post-terminal fallback paths.
"""
import contextlib
import hashlib
import json
import os
import time
from collections import Counter
from pathlib import Path


# The upstream session caps a single bulk read at 8000 ms.  The first real
# stock-4.00 install returned DONE / native readback success on the camera, but
# the following host read waited exactly 8.005 s without a response header.
# One real backup then stopped at the former 20 s ceiling (no response to the
# next chunk); give a slow camera a little more bounded time.  The session
# still has its own overall deadline and every state/allowlist check is
# unchanged.  This is only a mitigation, not a guarantee for a stalled link.
BULK_READ_TIMEOUT_MS = 30000


def is_usb_timeout(error):
    """Return True for the libusb timeout raised by the bundled PyUSB."""
    return type(error).__name__ == "USBTimeoutError"


def native_write_proof(report, candidate_sha, expected_candidate):
    """Return True only for the exact native write/readback proof path.

    Used by the narrow host-timeout fallbacks. The camera must have reported
    native write complete, full readback verified and reopened readback
    verified, and the native logical partition hash and the compiled candidate
    must both match the manifest.
    """
    return (report.get("native_write_complete") is True
            and report.get("native_full_readback_verified") is True
            and report.get("native_reopened_readback_verified") is True
            and report.get("native_logical_partition_sha256") == candidate_sha
            and expected_candidate is not None
            and hashlib.sha256(expected_candidate).hexdigest() == candidate_sha)


def state_repeat_timeout_allowed(report, candidate_sha, expected_candidate, *,
                                 force, sector_readback, expected_preload_absent, error):
    """Allow only a final redundant state-repeat read to time out.

    At this point the host full-partition readback has already matched the
    candidate, so the native proof plus the already-verified host readback are
    sufficient. This deliberately does not cover forced/sector downloads or
    content-baseline paths.
    """
    return (not force and not sector_readback and expected_preload_absent
            and is_usb_timeout(error)
            and native_write_proof(report, candidate_sha, expected_candidate))


def observe_with_paired_transition(host_module, before, job, seconds=45, interval=2,
                                   *, clock=time.monotonic, sleep=time.sleep):
    """Wait for baseline ordinary MSC while tolerating the 096F paired port.

    On some Windows USB 3 ports the ordinary/service identity (0E0A/0336)
    is reported on port 24, while the short-lived transition identity 096F is
    reported on its paired port 9. They are the same physical socket. Only
    the transition kind may use a different location during recovery; the
    final ordinary device must still match the baseline location, media and
    drivers. This mirrors host.observe() but does not abort the whole wait on
    that documented paired-port transition.
    """
    media = Counter(tuple(row) for row in before["media"])
    drivers = set(before["drivers"])
    if not drivers:
        raise ValueError("缺少当前驱动基线")
    baseline = before.get("location_id")
    begin = clock()
    stable = 0
    proof = dict(recovered=False, observations=[], camera_protocol_requests=0)
    for number in range(32):
        left = seconds - (clock() - begin)
        if left <= 0:
            break
        label = "host-" + str(number)
        try:
            value = host_module.snapshot(job, label, min(5, left), baseline)
        except ValueError as error:
            if "USB位置变化" not in str(error):
                raise
            snapshot = json.loads((Path(job) / (label + ".json")).read_text(encoding="utf-8"))
            if snapshot.get("kind") != "transition":
                raise
            value = snapshot
        if value.get("kind") == "transition" and value.get("location_id") != baseline:
            stable = 0
        elif value.get("location_id") not in (None, baseline):
            raise ValueError("恢复位置不符")
        elif value["kind"] == "ordinary":
            now_media = Counter(tuple(row) for row in value["media"])
            now_drivers = set(value["drivers"])
            if now_media - media or now_drivers - drivers:
                raise ValueError("出现基线之外的媒体或驱动")
            stable = stable + 1 if now_media == media and now_drivers == drivers else 0
        else:
            stable = 0
        proof["observations"].append(value)
        if stable >= 2:
            return dict(proof, recovered=True)
        sleep(min(interval, max(0, seconds - (clock() - begin))))
    return proof


def replace_with_retry(source, target, *, attempts=8, delay=0.2):
    """Retry os.replace when Windows reports a transient sharing/permission error."""
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except OSError as error:
            transient = (getattr(error, "winerror", None) in (5, 32)
                         or getattr(error, "errno", None) in (13, 16, 32))
            if not transient or attempt + 1 == attempts:
                raise
            time.sleep(delay)


@contextlib.contextmanager
def longer_bulk_reads(minimum_ms=BULK_READ_TIMEOUT_MS):
    """Give reads that hit the engine's 8000 ms cap a longer bounded wait.

    Only the exact 8000 ms values returned by session.timeout() are widened;
    shorter timeouts caused by a nearly exhausted session deadline are kept.
    A missing PyUSB installation (e.g. a pure offline test) is a no-op.
    """
    try:
        import usb.core
    except Exception:
        yield
        return
    original = usb.core.Device.read

    def read(device, endpoint, size_or_buffer, timeout=None):
        if timeout is not None and int(timeout) == 8000 and minimum_ms > 8000:
            timeout = minimum_ms
        return original(device, endpoint, size_or_buffer, timeout=timeout)

    usb.core.Device.read = read
    try:
        yield
    finally:
        usb.core.Device.read = original
