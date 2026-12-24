# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 A7R5 Toolbox contributors
"""Headless adapter for the independently obtained DaCong A7R5 v1.0 engine.
The verified upstream archive stays byte-identical; this process overlays the
reviewed confirmed-absent path for the upstream preload dependency.
No GUI, automatic retry, forced installation, SSH service or arbitrary command API.
"""
import contextlib
import hashlib
import importlib
import importlib.util
import json
import os
import re
from pathlib import Path
import sys
import time
import uuid


# The host launches this adapter with -I (isolated mode), which deliberately
# excludes the script directory. Add the reviewed backend directory explicitly
# so adjacent driver adapters (driver_setup / driver_prepare /
# driver_uninstall / prepare_session) can be imported. Engine and compat paths
# are prepended later in Native.__init__, so reviewed engine modules still win.
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))


def write_json(path, value):
    temp = path.with_suffix(".tmp")
    with temp.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.flush()
        os.fsync(out.fileno())
    for attempt in range(8):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.2)


class Events:
    def __init__(self, path):
        self.path = path
        self.pending = ""

    def emit(self, stage, message):
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(dict(stage=stage, message=message), ensure_ascii=False) + "\n")
            out.flush()

    def write(self, text):
        self.pending += text
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            try:
                value = json.loads(line)
                if isinstance(value.get("progress"), str):
                    self.emit("working", value["progress"])
            except (ValueError, AttributeError):
                pass
        return len(text)

    def flush(self):
        pass


# DEVPKEY_Device_BusReportedDeviceDesc, devpkey.h. Query the present device
# instance already found by SetupAPI, never a second search by model or VID.
def bus_product(instance):
    import ctypes as c
    import struct
    cfg = c.WinDLL("cfgmgr32", winmode=0x0800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    locate = cfg.CM_Locate_DevNodeW
    locate.argtypes = [c.POINTER(c.c_uint32), c.c_wchar_p, c.c_uint32]
    locate.restype = c.c_uint32
    read = cfg.CM_Get_DevNode_PropertyW
    read.argtypes = [c.c_uint32, c.c_void_p, c.POINTER(c.c_uint32), c.c_void_p,
                     c.POINTER(c.c_uint32), c.c_uint32]
    read.restype = c.c_uint32
    node = c.c_uint32()
    if locate(c.byref(node), c.create_unicode_buffer(instance), 0) != 0:
        return None
    fmt = uuid.UUID("540b947e-8b40-45bc-a8a2-6a0b894cbda2")
    key = c.create_string_buffer(struct.pack("<16sI", fmt.bytes_le, 4), 20)
    buf = c.create_string_buffer(1024)
    size, kind = c.c_uint32(c.sizeof(buf)), c.c_uint32()
    if read(node, key, c.byref(kind), buf, c.byref(size), 0) != 0:
        return None
    n = size.value
    if kind.value != 0x12 or not 2 <= n <= c.sizeof(buf) or n % 2:  # DEVPROP_TYPE_STRING
        return None
    text = buf.raw[:n].decode("utf-16-le")
    return text[:-1] if text.endswith("\0") and "\0" not in text[:-1] else None


def generic_storage(label):
    return "".join(label.split()).casefold() in {
        "usb大容量存储设备", "usb大容量儲存裝置", "usb大量儲存裝置",
        "usbmassstoragedevice", "usb大容量記憶装置",
    }


def driver_named(label):
    """The PnP description wdi-simple assigns when binding our WinUSB driver.

    wdi-simple's --name "Sony A7R V" replaces the Windows device description,
    while the USB iProduct string remains ILCE-7RM5. The host must still verify
    that product string before treating this as the A7 R V model.
    """
    return " ".join((label or "").split()).casefold() == "sony a7r v"


def storage_product(nodes, lookup):
    """Only repair a generic Windows label or our driver-assigned label.

    Every other model follows the original path. The repair is a local view
    only; it never writes the registry/device or mutates the snapshot.
    """
    if len(nodes) != 1:
        return nodes
    item = nodes[0]
    friendly = (item.get("friendly") or "").strip()
    desc = item.get("desc") or ""
    if not (generic_storage(desc or friendly) or driver_named(desc) or driver_named(friendly)):
        return nodes
    instance = item.get("instance") or ""
    if (item.get("pid") != 0x0E0A or
            not re.fullmatch(r"USB\\VID_054C&PID_0E0A\\[a-zA-Z0-9_.&-]+", instance, re.I | re.ASCII) or
            (item.get("service") or "").upper() not in ("USBSTOR", "WINUSB")):
        return nodes
    if (friendly and friendly != "ILCE-7RM5" and not generic_storage(friendly)
            and not driver_named(friendly)):
        return nodes
    try:
        product = lookup(instance)
    except (OSError, AttributeError, UnicodeError):
        return nodes
    if product != "ILCE-7RM5":
        return nodes
    # Local view only. No device/registry write, no changes to the original snapshot.
    return [dict(item, desc=product)]


def bind_usb_model(host):
    original = host.winhost.sony_nodes

    def present_nodes():
        return storage_product(original(), bus_product)

    host.winhost.sony_nodes = present_nodes


def bind_usb_locations(host):
    """Pair v1.0's two Windows topology functions in this job's interpreter only."""
    legacy_encode = host.winhost.location_from_points
    legacy_decode = host.physical_port

    def encode(bus, ports):
        if (type(bus) is not int or not 0 <= bus <= 255 or type(ports) not in (list, tuple)
                or not 1 <= len(ports) <= 5):
            raise ValueError("USB端口信息不完整")
        if any(type(p) is not int or not 1 <= p <= 255 for p in ports):
            raise ValueError("USB端口号超出范围")
        if max(ports) <= 15:
            return legacy_encode(bus, ports)
        # One byte per libusb component. A tagged string cannot alias a legacy integer.
        return "usb8:" + bytes([bus, *ports]).hex()

    def decode(location):
        if type(location) is int:
            return legacy_decode(location)
        if type(location) is not str or not location.startswith("usb8:") or not 9 <= len(location) <= 17:
            raise ValueError("USB位置未知")
        raw = bytes.fromhex(location[5:])
        if len(raw) < 2 or encode(raw[0], list(raw[1:])) != location:
            raise ValueError("USB端口不能绑定到已知拓扑")
        return raw[0], list(raw[1:])

    # identify()/snapshot() encode. common.config() imports the inverse from host.
    host.winhost.location_from_points = encode
    host.physical_port = decode


def checked_probe(probe, usb_util):
    """Keep explicit USB product conflicts even if the later interface read fails."""
    # v1.0 returns the Windows model on any descriptor/configuration exception.
    # Observe its existing iProduct read in this single-job interpreter only.
    original = usb_util.get_string
    conflict = False

    def read_string(dev, index, *args, **kwargs):
        nonlocal conflict
        value = original(dev, index, *args, **kwargs)
        if index == dev.iProduct and value and value != "ILCE-7RM5":
            conflict = True
        return value

    usb_util.get_string = read_string
    try:
        result = probe()
    finally:
        usb_util.get_string = original

    # Do not treat an unreadable product under USBSTOR as a conflicting model.
    if conflict or (result.get("driver_ready") is True and result.get("model") != "ILCE-7RM5"):
        return dict(result, model=None, driver_ready=False, next_step="机型或模式无法核实")
    return result


class Native:
    def __init__(self, directory):
        engine = Path(directory).resolve(strict=True)
        compat = Path(__file__).resolve().with_name("engine_compat")
        sys.path[:0] = [str(engine), str(engine / "site"), str(engine / "vendor/pmca_source")]
        self.boot = importlib.import_module("bootstrap")
        self.common = importlib.import_module("common")
        self.host = importlib.import_module("host")
        bind_usb_locations(self.host)
        bind_usb_model(self.host)
        # The extracted v1.0 tree stays byte-identical to the verified archive.
        # Only this process overlays the reviewed stock-absent payload path.
        spec = importlib.util.spec_from_file_location(
            "a7r5_preload_templates", compat / "preload_templates.py")
        if spec is None or spec.loader is None:
            raise ImportError("缺少首次安装兼容组件")
        templates = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(templates)
        templates.install(self.common)
        sys.path.insert(0, str(compat))

    def info(self):
        return self.boot.selfcheck()

    def probe(self):
        return checked_probe(self.boot.probe, importlib.import_module("usb.util"))

    def execute(self, request, job):
        if request["kind"] == "backup":
            # -I excludes the script directory. Load only our adjacent, reviewed adapter.
            spec = importlib.util.spec_from_file_location(
                "a7r5_backup_cleanup", Path(__file__).with_name("backup_cleanup.py"))
            cleanup = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cleanup)
            cleanup.bind(importlib.import_module("capture_operation").Operation,
                         importlib.import_module("transport").FileResultError)
        return self.boot.execute("device", request, job)

    def identity(self):
        return self.host.identify()

    def pnp_nodes(self):
        """Read-only Windows PnP rows (including service identity before WinUSB)."""
        return self.host.winhost.sony_nodes()

    def prepare(self, folder, events, trace):
        import driver_setup
        if not driver_setup.is_admin():
            raise driver_setup.DriverSetupError(
                "自动准备驱动需要管理员权限；请确认本次 UAC 请求，未安装任何驱动。")
        from driver_prepare import prepare_job

        def emit(message):
            events.emit("prepare", message)

        return prepare_job(folder, pnp_nodes=self.pnp_nodes, emit=emit, trace=trace)

    def restore_msc(self, folder, events, trace):
        from driver_uninstall import restore_msc_job

        def emit(message):
            events.emit("restore-msc", message)

        trace.update(stage="restore-msc", device_IO=False)
        return restore_msc_job(folder, emit=emit, pnp_nodes=self.pnp_nodes)


def completed(value):
    return (value.get("task_complete") is True and value.get("device_IO") is True
            and value.get("simulation") is False and value.get("can_replug") is True
            and not value.get("error"))


def stable(value):
    return value.get("USB_recovered") is True and not value.get("recovery_error")


def same_camera(before, after):
    # Windows instance is an additional continuity check, not a guarantee of a unique camera identity.
    return (before.get("model") == after.get("model") == "ILCE-7RM5"
            and bool(before.get("instance")) and before.get("instance") == after.get("instance")
            and before.get("location_id") is not None
            and before.get("location_id") == after.get("location_id")
            and after.get("kind") == "ordinary")


def execute(request, folder, native, events, trace=None):
    trace = {} if trace is None else trace
    trace.update(stage="preflight", device_IO=False)
    action = request["action"]
    if action == "info":
        native.info()
        return dict(state="ready", message="运行组件检查通过，未访问相机。", task_complete=True, device_IO=False)
    if action == "probe":
        events.emit("probe", "正在检查相机模式、WinUSB 驱动和接口…")
        probe = native.probe()
        write_json(folder / "probe.json", probe)
        ready = probe.get("driver_ready") is True and probe.get("model") == "ILCE-7RM5"
        return dict(state="ready" if ready else "not-ready", task_complete=ready, device_IO=True,
                    message=probe.get("next_step", "未确认相机接口。"))
    if action == "prepare":
        if request.get("approved") is not True:
            raise ValueError("未收到本次驱动准备确认。")
        events.emit("prepare", "正在准备两阶段 WinUSB 驱动并测试连接；不会读取备份或写入机身。")
        return native.prepare(folder, events, trace)
    if action == "restore-msc":
        if request.get("approved") is not True:
            raise ValueError("未收到本次恢复 MSC 的确认。")
        events.emit("restore-msc", "正在仅移除普通 054C:0E0A 的 OEM 驱动；保留 054C:0336 驱动，不会写入机身或存储卡。")
        return native.restore_msc(folder, events, trace)
    if action != "install" or request.get("approved") is not True:
        raise ValueError("未收到本次安装确认。")
    if request.get("current") != "4.00":
        raise ValueError("首次安装仅支持已确认的原厂 4.00。")
    events.emit("probe", "检查安装前连接…")
    probe = native.probe()
    write_json(folder / "probe.json", probe)
    if probe.get("driver_ready") is not True or probe.get("model") != "ILCE-7RM5":
        raise ValueError(probe.get("next_step", "相机尚未就绪。"))
    backup_dir = folder / "backup"
    backup_dir.mkdir()
    events.emit("backup", "正在备份本机更新器，请保持供电和 USB 连接…")
    trace.update(stage="backup", device_IO=True)
    backup = native.execute(dict(kind="backup", run_id=uuid.uuid4().hex), backup_dir)
    if not isinstance(backup, dict):
        raise ValueError("无法识别备份回执。请保留连接和任务，未进入更新器写入。")
    trace["last"] = backup
    if not completed(backup) or backup.get("backup_complete") is not True:
        not_started = (backup.get("kind") == "backup" and backup.get("device_IO") is False
                       and backup.get("task_complete") is False and backup.get("can_replug") is True
                       and backup.get("backup_complete") is not True and backup.get("report") is None
                       and not any((backup_dir / name).exists()
                                   for name in ("ATTEMPT_LOCK", "session", "session-result.json")))
        # Keep the engine's explicit pre-service exit distinct from an interrupted session.
        failure_report = backup.get("report")
        before_service = (backup.get("recovery_kind") == "pre_service_failure"
                          and backup.get("can_replug") is True and backup.get("device_IO") is True
                          and isinstance(failure_report, dict) and failure_report.get("service_start_requested") is False)
        rejected_absent = (isinstance(failure_report, dict)
                           and failure_report.get("preload_host_state") == "unreadable"
                           and failure_report.get("capture_native_exit_code") == 42
                           and type(failure_report.get("fixed_writes_attempted")) is int
                           and failure_report["fixed_writes_attempted"] > 0
                           and backup.get("USB_recovered") is not True and backup.get("can_replug") is not True)
        message = ("备份未完成，未进入更新器分区写入。机身已执行临时操作，连接恢复尚未确认。"
                   "请保留供电、连接和任务记录，勿重复安装。") if rejected_absent else (
                   ("备份尚未开始。" if not_started else "备份未完成，未进入写入。")
                   + (backup.get("error") or "请核对任务记录。"))
        return dict(state="not-started" if not_started else "incomplete", stage="backup",
                    task_complete=False, device_IO=not not_started, can_replug=not_started or before_service,
                    message=message)
    trace["stage"] = "backup-check"
    trace["safe_stop"] = stable(backup)
    path = backup_dir / "session/partition1.logical.bin"
    with path.open("rb") as raw:
        digest = hashlib.sha256(raw.read()).hexdigest()
    if path.stat().st_size != native.common.PARTITION_BYTES or digest != backup.get("backup_sha256"):
        raise ValueError("本机备份长度或读回摘要不一致，未进入写入。")
    if not stable(backup):
        return dict(state="connection-uncertain", stage="recovery", device_IO=True,
                    task_complete=False, USB_recovered=False, can_replug=False,
                    recovery_error=backup.get("recovery_error"),
                    message="备份已核对，USB 恢复未确认，未进入写入。请保留连接、供电和备份。"
                            + str(backup.get("recovery_error") or ""))
    installed_target = (backup.get("trust_state") == "installed"
                        and (digest == native.common.TARGET_SHA
                             or backup.get("perdevice_installed") is True))
    if installed_target:
        return dict(state="prepared", task_complete=True, already_prepared=True, can_replug=True,
                    device_IO=True, USB_recovered=backup.get("USB_recovered", False), screen_confirmation_pending=True,
                    message="本机更新器已是对应版本，无需重复写入。请确认菜单已恢复。")
    if backup.get("trust_state") != "original":
        detail = backup.get("preimage_error")
        raise ValueError("本机更新器前像未通过原厂/逐设备结构校验，未进入写入。"
                         + ("原因：" + detail if detail else "请查看任务 backup/result.json 的 preimage_error。"))
    trace["stage"] = "manifest"
    if backup.get("preload_name") == "stock-absent" and backup.get("preload_state") != "absent":
        raise ValueError("备份回执的缺失预加载状态不一致，未进入写入。")
    manifest = dict(kind="backup", task_complete=True, device_IO=True, simulation=False,
                    backup_sha256=digest, backup_file=str(path.resolve()), preload_name=backup["preload_name"], baseline=backup.get("baseline"),
                    preload_state=backup.get("preload_state", "content"), run_id=backup.get("run_id"), backup_task=str(backup_dir.resolve()))
    manifest_path = backup_dir / "backup-manifest.json"
    write_json(manifest_path, manifest)
    trace["stage"] = "continuity"
    if not same_camera(backup.get("baseline", {}), native.identity()):
        raise ValueError("备份后的相机或连接位置有变化，未进入写入。请保留备份与现场。")
    update_dir = folder / "update"
    update_dir.mkdir()
    events.emit("update", "本机备份已验证，正在安装并读回核对更新器…")
    trace.update(stage="update", safe_stop=False)
    updated = native.execute(dict(kind="update", run_id=uuid.uuid4().hex,
                                 force_install=False, backup_manifest=str(manifest_path.resolve())), update_dir)
    if not isinstance(updated, dict):
        raise ValueError("无法识别写入回执。请保留连接和任务，勿重复安装。")
    report = updated.get("report")
    host_verified = isinstance(report, dict) and report.get("complete_partition_readback_verified") is True
    native_only = (isinstance(report, dict)
                   and report.get("native_partition_verified") is True
                   and report.get("host_readback_timeout") is True
                   and report.get("native_write_complete") is True
                   and report.get("native_full_readback_verified") is True
                   and report.get("native_reopened_readback_verified") is True)
    if not completed(updated) or not isinstance(report, dict) or not (host_verified or native_only):
        return dict(state="incomplete", stage="update", task_complete=False, device_IO=True,
                    write_result_unknown=True, can_replug=False,
                    message=updated.get("error") or "写入或完整读回尚未核实。请保留连接与任务。")
    usb = stable(updated)
    message = ("首次准备及读回完成。" if not native_only else
               "首次准备写入和机内完整读回已完成；主机全分区回读因USB超时未完成。")
    message += ("USB 恢复已确认。" if usb else "USB 恢复尚未确认。") + "请确认机身已恢复正常菜单。"
    return dict(state="prepared", task_complete=True, device_IO=True, can_replug=True,
                USB_recovered=usb, screen_confirmation_pending=True,
                native_verified_only=native_only, message=message)


def _reparse_or_symlink(path):
    try:
        if path.is_symlink():
            return True
        if path.exists() and (path.stat().st_file_attributes & 0x400):
            return True
    except AttributeError:
        return False
    except OSError:
        return True
    return False


def validate_job_request(folder, request):
    """Bind an elevated request to its expected root, action and engine path.

    The portable package is unsigned and the job folder lives in the user's
    profile; this is not a cryptographic nonce.  It does, however, reject a
    request that was moved out of the expected task root or redirected to a
    different engine directory, and it prevents an install request from being
    silently changed into a driver action (or vice versa).
    """
    folder = Path(folder)
    root_name = folder.parent.name
    allowed = {"InstallTasks": {"install", "info", "probe"},
               "DriverJobs": {"prepare", "restore-msc"}}
    action = request.get("action")
    if root_name not in allowed or action not in allowed[root_name]:
        raise ValueError("任务目录与请求动作不匹配，拒绝执行。")
    data_root = folder.parent.parent
    expected_engine = (data_root / "InstallRuntime" / "v1.0" / "A7R5-Studio" / "A7R5Studio" / "engine").resolve()
    try:
        requested_engine = Path(str(request.get("engine", ""))).resolve()
    except (OSError, ValueError):
        raise ValueError("安装组件路径无效，拒绝执行。") from None
    if requested_engine != expected_engine:
        raise ValueError("安装组件路径与本次任务不一致，拒绝执行。")
    return None


def active_other_jobs(folder):
    """Return an unfinished elevated job from either task directory, if any.

    The UI can disappear while its elevated backend is still running.  Driver
    jobs live in DriverJobs for separate history, but they are still system
    changes and must block a new install/prepare/restore task in the other root.
    """
    folder = Path(folder).resolve()
    names = ("InstallTasks", "DriverJobs")
    roots = []
    if folder.parent.name in names:
        roots.append(folder.parent)
        sibling = folder.parent.parent / ("DriverJobs" if folder.parent.name == "InstallTasks"
                                          else "InstallTasks")
        if sibling.is_dir():
            roots.append(sibling)
    for root in roots:
        for other in root.iterdir():
            if (other == folder or not (other / "STARTED").is_dir()
                    or (other / "summary.json").is_file()):
                continue
            try:
                prior = json.loads((other / "request.json").read_text(encoding="utf-8"))
            except Exception:
                raise ValueError("存在未完成且无法核实的系统任务，请保留目录并核实。")
            if prior.get("action") in ("install", "prepare", "restore-msc"):
                raise ValueError("另一次系统任务尚无最终回执，请保留任务并核实。")
    return None


def main(argv=None, factory=Native):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != "--job":
        return 2
    raw_folder = Path(argv[1])
    if _reparse_or_symlink(raw_folder):
        return 2
    folder = raw_folder.resolve(strict=True)
    events = Events(folder / "events.jsonl")
    # A single task runs once. Unknown results remain on disk and are never automatically repeated.
    try:
        (folder / "STARTED").mkdir()
    except FileExistsError:
        return 3
    result = None
    trace = {}
    try:
        request_path = folder / "request.json"
        if _reparse_or_symlink(request_path):
            raise ValueError("任务请求路径异常，拒绝执行。")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if request.get("schema") != 1 or request.get("action") not in (
                "info", "probe", "install", "prepare", "restore-msc"):
            raise ValueError("无效的安装请求。")
        validate_job_request(folder, request)
        # A parent window can disappear while its elevated child is still running.
        # Reuse durable markers across InstallTasks and DriverJobs; no timeout override.
        if request["action"] != "info":
            active_other_jobs(folder)
        with contextlib.redirect_stdout(events), contextlib.redirect_stderr(events):
            result = execute(request, folder, factory(request["engine"]), events, trace)
    except Exception as error:
        last = trace.get("last", {})
        unknown_write = trace.get("stage") == "update"
        result = dict(state="stopped-before-write" if trace.get("safe_stop") else "incomplete", task_complete=False,
                      stage=trace.get("stage", "preflight"), write_result_unknown=unknown_write,
                      USB_recovered=stable(last) if not unknown_write else False,
                      can_replug=not unknown_write and last.get("can_replug") is True,
                      message=str(error), device_IO=trace.get("device_IO", False))
    write_json(folder / "summary.json", result)
    events.emit("finished", result["message"])
    return 0 if result.get("task_complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
