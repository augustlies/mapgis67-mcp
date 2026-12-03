from __future__ import annotations

import io
import json
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from mapgis_mcp.worker_host import WorkerError, WorkerHost, WorkerTimeout
from mapgis_mcp.worker_runtime import ALLOWED_METHODS, PROTOCOL_VERSION, run, run_worker

PARENT = {
    "pid": 100,
    "session_id": 3,
    "active_console_session_id": 3,
    "session_state": "Active",
    "winstation": "Console",
}


def ready(**overrides):
    result = {
        "type": "ready",
        "protocol_version": PROTOCOL_VERSION,
        "mode": "self_check",
        "pid": 200,
        "bits": 32,
        "session_id": 3,
        "active_console_session_id": 3,
        "session_state": "Active",
        "winstation": "Console",
        "apartment": {"type": "STA", "type_value": 0, "qualifier_value": 0},
        "capabilities": sorted(ALLOWED_METHODS),
        "native_capabilities": [],
    }
    result.update(overrides)
    return result


class FakePipe:
    def __init__(self, initial=(), responder=None, hold_write=False):
        self.lines = [json.dumps(item).encode() + b"\n" for item in initial]
        self.responder = responder
        self.closed = threading.Event()
        self.hold_write = hold_write
        self.write_started = threading.Event()
        self.max_active = 0
        self.active = 0
        self.lock = threading.Lock()

    def write(self, data):
        self.write_started.set()
        if self.hold_write:
            self.closed.wait(5)
            if self.closed.is_set():
                raise BrokenPipeError("pipe closed")
        request = json.loads(data.decode())
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.responder:
                response = self.responder(request)
                if response is not None:
                    self.lines.append(json.dumps(response).encode() + b"\n")
        finally:
            with self.lock:
                self.active -= 1
        return len(data)

    def flush(self):
        pass

    def readline(self, size=-1):
        while not self.lines and not self.closed.is_set():
            time.sleep(.002)
        if self.lines:
            value = self.lines.pop(0)
            return value if size < 0 else value[:size]
        return b""


class FakeProcess:
    def __init__(self, responder=None, handshake=None, crash=False, ignore_terminate=False, hold_write=False):
        self.stdin = FakePipe(initial=[handshake or ready()], responder=responder, hold_write=hold_write)
        self.stdout = self.stdin
        self.exited = crash
        self.terminated = False
        self.killed = False
        self.ignore_terminate = ignore_terminate

    def poll(self):
        return 1 if self.exited else None

    def terminate(self):
        self.terminated = True
        if not self.ignore_terminate:
            self.exited = True
            self.stdin.closed.set()

    def kill(self):
        self.killed = True
        self.exited = True
        self.stdin.closed.set()

    def wait(self, timeout=None):
        if not self.exited and timeout is not None:
            raise subprocess.TimeoutExpired("fake-worker", timeout)
        return 0


def host_for(proc, **kwargs):
    return WorkerHost(["fake-worker"], popen=lambda *a, **k: proc,
                      dialog_detector=lambda: False,
                      parent_context=lambda: dict(PARENT), **kwargs)


def test_handshake_requires_x86_same_active_console_and_sta():
    malformed = ready()
    malformed.pop("winstation")
    for bad in (
        malformed,
        ready(bits=64),
        ready(session_id=4),
        ready(session_state="Disconnected"),
        ready(winstation="RDP-Tcp#1"),
        ready(apartment={"type": "MTA", "type_value": 1, "qualifier_value": 0}),
        ready(native_capabilities=["MapGIS"]),
        ready(mode="native"),
    ):
        proc = FakeProcess(handshake=bad)
        with pytest.raises(WorkerError):
            host_for(proc)
        assert proc.terminated


def test_parent_context_must_be_active_console():
    proc = FakeProcess()
    with pytest.raises(WorkerError, match="active Console"):
        WorkerHost(["fake"], popen=lambda *a, **k: proc, dialog_detector=lambda: False,
                   parent_context=lambda: dict(PARENT, session_state="Disconnected"))
    assert not proc.stdin.write_started.is_set()


def test_watchdog_is_mandatory_and_checked_before_launch():
    with pytest.raises(WorkerError, match="watchdog"):
        WorkerHost(["fake"], popen=lambda *a, **k: pytest.fail("must not launch"),
                   parent_context=lambda: dict(PARENT))
    with pytest.raises(WorkerError, match="modal dialog"):
        WorkerHost(["fake"], popen=lambda *a, **k: pytest.fail("must not launch"),
                   dialog_detector=lambda: True, parent_context=lambda: dict(PARENT))


def test_noop_and_self_check_only_and_serialized_requests():
    proc = FakeProcess(lambda req: {"id": req["id"], "result": {"status": "noop", "native_calls": 0}})
    host = host_for(proc)
    assert host.call("noop", {}) == {"status": "noop", "native_calls": 0}
    assert host.call("self_check", {}) == {"status": "noop", "native_calls": 0}
    assert proc.stdin.max_active == 1
    sent_before = len(proc.stdin.lines)
    with pytest.raises(WorkerError, match="denied"):
        host.call("mapgis.update_attributes", {})
    assert len(proc.stdin.lines) == sent_before
    host.close()


def test_timeout_forces_terminate_then_kill():
    proc = FakeProcess(responder=lambda req: None, ignore_terminate=True)
    host = host_for(proc, timeout=.02, startup_timeout=.1, poll_interval=.002)
    with pytest.raises(WorkerTimeout):
        host.call("noop", {})
    assert proc.terminated and proc.killed


def test_startup_timeout_terminates_child():
    proc = FakeProcess(handshake=None)
    proc.stdout.lines.clear()
    with pytest.raises(WorkerTimeout):
        host_for(proc, startup_timeout=.02, poll_interval=.002)
    assert proc.terminated


def test_worker_crash_is_rejected():
    proc = FakeProcess()
    host = host_for(proc)
    proc.exited = True
    with pytest.raises(WorkerError, match="exited"):
        host.call("noop")


def test_watchdog_trigger_during_request_terminates_worker():
    counter = {"calls": 0}

    def detector():
        counter["calls"] += 1
        return counter["calls"] >= 2

    proc = FakeProcess(responder=lambda req: None)
    host = WorkerHost(["fake"], popen=lambda *a, **k: proc, dialog_detector=detector,
                      parent_context=lambda: dict(PARENT), timeout=.1, poll_interval=.002)
    with pytest.raises(WorkerError, match="dialog"):
        host.call("noop")
    assert proc.terminated


def test_concurrent_requests_are_serialized_without_interleaving():
    proc = FakeProcess(lambda req: (time.sleep(.02) or {"id": req["id"], "result": req["id"]}))
    host = host_for(proc)
    results = []
    threads = [threading.Thread(target=lambda n=n: results.append(host.call("noop", {"n": n}))) for n in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=2)
    assert all(not thread.is_alive() for thread in threads)
    assert sorted(results) == [1, 2]
    assert proc.stdin.max_active == 1
    host.close()


def test_malformed_and_mismatched_responses_fail_closed():
    malformed = FakeProcess(lambda req: {"id": req["id"], "result": {}, "extra": True})
    with pytest.raises(WorkerError, match="malformed"):
        host_for(malformed).call("noop")
    mismatched = FakeProcess(lambda req: {"id": -1, "result": {}})
    with pytest.raises(WorkerError, match="mismatched"):
        host_for(mismatched).call("noop")


def test_empty_x86_worker_real_subprocess_noop():
    if sys.platform != "win32":
        pytest.skip("Windows x86 child self-check")
    inventory = json.loads((Path(__file__).parents[1] / "docs/research/r2-local-evidence/x86-runtime-inventory.json").read_text(encoding="utf-8"))
    child_python = inventory["isolated_runtime"]["venv_python"]["path"]
    if not Path(child_python).is_file():
        pytest.skip("isolated x86 Python not available")
    repo_src = Path(__file__).parents[1] / "src"
    code = (
        f"import sys; sys.path.insert(0, {str(repo_src)!r}); "
        "from mapgis_mcp.worker_runtime import main; "
        "sys.argv=['worker_runtime','--mode','self_check']; main()"
    )
    from mapgis_mcp.worker_host import windows_session_context
    proc = WorkerHost(
        [child_python, "-B", "-c", code], timeout=5, startup_timeout=5,
        mode="self_check", dialog_detector=lambda: False,
        parent_context=windows_session_context,
    )
    try:
        check = proc.call("self_check", {})
        noop = proc.call("noop", {})
        assert check["bits"] == 32
        assert check["session_id"] == windows_session_context()["session_id"]
        assert check["native_calls"] == 0
        assert noop == {"status": "noop", "native_calls": 0, "accepted": True}
        assert proc.ready["native_capabilities"] == []
    finally:
        proc.close()


def test_runtime_dispatch_sta_order_and_native_rejection():
    events = []
    incoming = b"".join([
        b'{"id":1,"method":"self_check","params":{},"mode":"self_check"}\n',
        b'{"id":2,"method":"mapgis.save","params":{},"mode":"self_check"}\n',
    ])
    source = io.BytesIO(incoming)
    sink = io.BytesIO()
    context = dict(pid=20, bits=32, session_id=3, active_console_session_id=3,
                   connect_state="Active", winstation="Console")
    run_worker("self_check", stdin=source, stdout=sink,
               context_provider=lambda: context,
               sta_initializer=lambda: (lambda: events.append(("uninit",)), {"type": "STA", "type_value": 0, "qualifier_value": 0}))
    records = [json.loads(line) for line in sink.getvalue().splitlines()]
    assert records[0]["type"] == "ready"
    assert records[0]["native_capabilities"] == []
    assert records[1]["result"]["native_calls"] == 0
    assert "error" in records[2]
    assert events == [("uninit",)]


def test_legacy_generic_runtime_helper_still_roundtrips():
    events = []
    source = io.StringIO('{"id":7,"method":"echo","params":{"v":1}}\n')
    sink = io.StringIO()
    run(lambda method, params: events.append(("handler", method, params)) or params,
        stdin=source, stdout=sink,
        initialize=lambda: events.append(("init",)),
        uninitialize=lambda: events.append(("uninit",)))
    assert events == [("init",), ("handler", "echo", {"v": 1}), ("uninit",)]
    assert json.loads(sink.getvalue()) == {"id": 7, "result": {"v": 1}}
