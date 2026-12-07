import json
import subprocess

import pytest

from mapgis_mcp import native_preflight as preflight
from mapgis_mcp import region_engine, worker_runtime


def status(pids):
    return dict(status="enumerated", process_name="DogServer67", enumeration_succeeded=True,
                process_seen=bool(pids), pids=pids)


@pytest.fixture(autouse=True)
def isolated_license_probes(monkeypatch):
    for name in (preflight.LICENSE_MODE_ENV, preflight.HARDWARE_DOG_MATCH_ENV,
                 preflight.EXTERNAL_ENV, preflight.READINESS_EVIDENCE_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(preflight, "process_status", lambda: status([]))
    original_popen = subprocess.Popen

    def guarded_popen(command, *args, **kwargs):
        executable = command if isinstance(command, (str, bytes)) else command[0]
        if "dogserver67" in str(executable).casefold():
            pytest.fail("DogServer67.exe must never be launched")
        return original_popen(command, *args, **kwargs)

    def reject_ensure(*args, **kwargs):
        pytest.fail("License preflight must never call ensure_dogserver")

    monkeypatch.setattr(subprocess, "Popen", guarded_popen)
    monkeypatch.setattr(worker_runtime, "ensure_dogserver", reject_ensure)


@pytest.fixture
def evidence():
    return dict(verified=True, ready=True, source="operator readiness probe",
                checked_at="2026-12-07T00:00:00+00:00")


@pytest.mark.parametrize("pids,code", [([], "ERR_DOGSERVER_NOT_RUNNING"),
                                      ([1], "ERR_DOGSERVER_STATUS_UNKNOWN")])
def test_dogserver_preserves_strict_legacy_contract(pids, code):
    result = preflight.license_preflight("dogserver", status=status(pids))
    assert result["allowed"] is False
    assert result["code"] == code
    assert result["license_source"] == "dogserver"


def test_hardware_unconfigured():
    result = preflight.license_preflight("hardware_dog")
    assert result["allowed"] is False
    assert result["code"] == "ERR_LICENSE_UNCERTAIN"
    assert preflight.HARDWARE_DOG_MATCH_ENV in result["reason"]


@pytest.mark.parametrize("denied", [False, True])
def test_hardware_probe_denied(monkeypatch, denied):
    monkeypatch.setenv(preflight.HARDWARE_DOG_MATCH_ENV, "USB-test")

    def enumerate_devices():
        if denied:
            return dict(status="probe_denied", error="denied")
        raise PermissionError("denied")

    hardware = preflight.hardware_dog_status(enumerate_devices=enumerate_devices)
    assert hardware["status"] == "probe_denied"
    assert hardware["enumeration_succeeded"] is False
    result = preflight.license_preflight("hardware_dog", hardware=hardware)
    assert result["allowed"] is False
    assert result["code"] == "ERR_LICENSE_UNCERTAIN"


@pytest.mark.parametrize("field", ["FriendlyName", "InstanceId"])
def test_hardware_matches_case_insensitive_fragments(monkeypatch, field):
    monkeypatch.setenv(preflight.HARDWARE_DOG_MATCH_ENV, " , usb-test , other , ")
    devices = [{field: "prefix USB-TEST suffix", "Class": "USB", "Status": "OK"}]
    hardware = preflight.hardware_dog_status(enumerate_devices=lambda: devices)
    assert hardware["match_fragments"] == ["usb-test", "other"]
    assert hardware["matches"] == devices
    monkeypatch.setattr(preflight, "hardware_dog_status", lambda: hardware)
    result = preflight.license_preflight("hardware_dog")
    assert result["allowed"] is True
    assert result["code"] is None
    assert result["license_source"] == "hardware_dog"


def test_hardware_no_match():
    hardware = preflight.hardware_dog_status("usb-test", enumerate_devices=lambda: [
        dict(FriendlyName="unrelated", InstanceId="USB/OTHER")])
    result = preflight.license_preflight("hardware_dog", hardware=hardware)
    assert hardware["status"] == "no_match"
    assert result["allowed"] is False
    assert result["code"] == "ERR_DOGSERVER_NOT_RUNNING"


@pytest.mark.parametrize("enabled", [False, True])
def test_explicit_environment(monkeypatch, enabled):
    if enabled:
        monkeypatch.setenv(preflight.EXTERNAL_ENV, "1")
    result = preflight.license_preflight("explicit")
    assert result["allowed"] is enabled
    assert result["code"] == (None if enabled else "ERR_LICENSE_UNCERTAIN")
    assert result["license_source"] == "explicit"


def test_auto_absence_is_uncertain(monkeypatch):
    hardware = preflight.hardware_dog_status("usb-test", enumerate_devices=lambda: [])
    monkeypatch.setattr(preflight, "hardware_dog_status", lambda: hardware)
    result = preflight.check_readiness()
    assert result["allowed"] is False
    assert result["code"] == "ERR_LICENSE_UNCERTAIN"
    assert result["code"] != "ERR_DOGSERVER_NOT_RUNNING"


@pytest.mark.parametrize("mode", sorted(preflight.LICENSE_MODES))
def test_evidence_file_precedes_all_probes(monkeypatch, tmp_path, evidence, mode):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence), encoding="utf-8")
    monkeypatch.setenv(preflight.READINESS_EVIDENCE_ENV, str(path))
    monkeypatch.setenv(preflight.LICENSE_MODE_ENV, mode)

    def reject_probe():
        pytest.fail("Evidence must be checked before any probe")

    monkeypatch.setattr(preflight, "process_status", reject_probe)
    monkeypatch.setattr(preflight, "hardware_dog_status", reject_probe)
    result = preflight.check_readiness()
    assert result["allowed"] is True
    assert result["code"] is None
    assert result["license_source"] == "readiness_evidence"
    assert result["readiness_evidence"] == dict(path=str(path), **evidence)


def test_invalid_mode_falls_back_and_preserves_request(monkeypatch):
    monkeypatch.setenv(preflight.LICENSE_MODE_ENV, "whatever")
    result = preflight.check_readiness()
    assert preflight.license_mode() == result["license_mode"] == "auto"
    assert result["mode_requested"] == "whatever"


@pytest.mark.parametrize("source", ["process_query", "process_enumeration", ""])
def test_reject_process_only_evidence(evidence, source):
    result = preflight.license_preflight("explicit", readiness_evidence=dict(evidence, source=source))
    assert result["allowed"] is False


@pytest.mark.parametrize("source", ["dogserver", "hardware_dog", "explicit"])
def test_auto_fallback_order(monkeypatch, source):
    hardware = preflight.hardware_dog_status("" if source == "dogserver" else "usb-test", enumerate_devices=lambda: [
        dict(FriendlyName="usb-test")] if source == "hardware_dog" else [])
    monkeypatch.setattr(preflight, "hardware_dog_status", lambda: hardware)
    result = preflight.license_preflight(status=status([1] if source == "dogserver" else []),
                                         external=source == "explicit")
    assert result["allowed"] is (source != "dogserver")
    assert result["code"] == ("ERR_LICENSE_UNCERTAIN" if source == "dogserver" else None)
    assert result["license_source"] == (None if source == "dogserver" else source)
    assert result["observed"]["dogserver"] == status([1] if source == "dogserver" else [])


def test_auto_process_without_evidence_allows_hardware_match():
    hardware = preflight.hardware_dog_status("usb-test", enumerate_devices=lambda: [
        dict(FriendlyName="usb-test")])
    result = preflight.license_preflight("auto", status=status([1]), hardware=hardware)
    assert result["allowed"] is True
    assert result["code"] is None
    assert result["license_source"] == "hardware_dog"
    assert result["observed"]["dogserver"] == status([1])


def test_native_result_contains_license_details(monkeypatch, tmp_path):
    monkeypatch.setenv(preflight.LICENSE_MODE_ENV, "explicit")
    result = region_engine.build_regions("missing.wl", tmp_path / "output.wp", engine="native")
    assert result["license_mode"] == "explicit"
    assert result["license_source"] == "explicit"
    assert result["error_code"] == "ERR_LICENSE_UNCERTAIN"


@pytest.mark.parametrize("payload,returncode,expected", [
    (b'[{"FriendlyName":"USB-test"}]', 0, "matched"),
    (b'{"InstanceId":"USB-test"}', 0, "matched"),
    (b'[]', 0, "no_match"),
    (b'not JSON', 0, "probe_denied"),
    (b'[]', 1, "probe_denied"),
])
def test_default_enumerator_with_fake_subprocess(monkeypatch, payload, returncode, expected):
    def fake_run(command, **kwargs):
        assert command[:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
        assert "Get-PnpDevice -PresentOnly" in command[4]
        assert kwargs["timeout"] == 10
        assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.CompletedProcess(command, returncode, stdout=payload)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert preflight.hardware_dog_status("usb-test")["status"] == expected


def test_device_enumerator_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("fake-device-enumerator", 10)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert preflight.hardware_dog_status("usb-test")["status"] == "probe_denied"


def test_bad_evidence_file_is_absent(monkeypatch, tmp_path):
    path = tmp_path / "bad-evidence.json"
    path.write_text("not JSON", encoding="utf-8")
    monkeypatch.setenv(preflight.READINESS_EVIDENCE_ENV, str(path))
    result = preflight.check_readiness()
    assert result["allowed"] is False
    assert result["code"] == "ERR_LICENSE_UNCERTAIN"


@pytest.mark.parametrize("mode", sorted(preflight.LICENSE_MODES))
def test_required_diagnostic_fields(mode):
    result = preflight.license_preflight(mode)
    assert {"allowed", "code", "license_mode", "license_source", "observed",
            "readiness_evidence"} <= result.keys()
