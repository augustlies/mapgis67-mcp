#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$ROOT/infra/docker-compose.yml"
MODE="${1:---preflight}"
RDP_PORT="${MAPGIS_RDP_HOST_PORT:-3389}"

failures=()
add_failure() { failures+=("$1"); }

if [[ "$MODE" != "--preflight" && "$MODE" != "--accept" ]]; then
    echo "Usage: $0 [--preflight|--accept]" >&2
    exit 2
fi

if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
    echo 'FAIL: Docker Compose v2 is required.' >&2
    exit 1
fi

rendered="$(MAPGIS_RDP_HOST_PORT="$RDP_PORT" MAPGIS_WINDOWS_PASSWORD="${MAPGIS_WINDOWS_PASSWORD:-phase0-render-only}" \
    docker compose -f "$COMPOSE_FILE" config --format json)"
python3 -c '
import json, sys
c = json.load(sys.stdin)
s = c["services"]["windows"]
assert s["image"] == "docker.io/dockurr/windows:latest", s["image"]
assert s["environment"]["VERSION"] == "10l"
assert s["environment"]["CPU_CORES"] == "4"
assert s["environment"]["RAM_SIZE"] == "8G"
assert s["environment"]["DISK_SIZE"] == "100G"
assert s["environment"]["USERNAME"] == "MapGISAdmin"
assert bool(s["environment"]["PASSWORD"])
assert s["mem_limit"] in ("10g", 10 * 1024**3, str(10 * 1024**3)), s.get("mem_limit")
assert any(d["source"] == "/dev/kvm" and d["target"] == "/dev/kvm" for d in s["devices"])
assert "NET_ADMIN" in s["cap_add"]
assert any(v["target"] == "/shared" and v["read_only"] for v in s["volumes"])
assert any(v["target"] == "/oem" and v["read_only"] for v in s["volumes"])
expected = {"2222", "18765", "8006", sys.argv[1]}
actual = s["ports"]
assert all(p["host_ip"] == "127.0.0.1" for p in actual), actual
assert expected <= {p["published"] for p in actual}, actual
print("Compose render: PASS")
' "$RDP_PORT" <<<"$rendered"

if [[ ! -c /dev/kvm ]]; then
    add_failure '/dev/kvm is unavailable'
fi
if ! grep -m1 -E -q '\b(vmx|svm)\b' /proc/cpuinfo; then
    add_failure 'CPU virtualization extensions vmx/svm are unavailable'
fi
for port in 2222 18765 8006 "$RDP_PORT"; do
    if ss -H -ltn "( sport = :$port )" | grep -q . || ss -H -lun "( sport = :$port )" | grep -q .; then
        if [[ "$port" == 3389 ]]; then
            add_failure 'Host port 3389 is already occupied; set MAPGIS_RDP_HOST_PORT to an available loopback port'
        else
            add_failure "Host port $port is already occupied; change its Compose mapping before using this host"
        fi
    fi
done

if ((${#failures[@]})); then
    printf 'Preflight: BLOCKED\n' >&2
    printf '  - %s\n' "${failures[@]}" >&2
    echo 'No container was started.' >&2
    exit 1
fi

if [[ "$MODE" == "--preflight" ]]; then
    echo 'Preflight: PASS. No container was started.'
    exit 0
fi

SSH_HOST="${MAPGIS_SSH_HOST:-127.0.0.1}"
SSH_PORT="${MAPGIS_SSH_PORT:-2222}"
SSH_USER="${MAPGIS_SSH_USER:-MapGISAdmin}"
SSH_KEY="${MAPGIS_SSH_KEY:-$HOME/.ssh/id_ed25519}"
if [[ ! -r "$SSH_KEY" ]]; then
    echo "FAIL: SSH private key is not readable at MAPGIS_SSH_KEY=$SSH_KEY" >&2
    exit 1
fi

remote_script="$(cat <<'POWERSHELL'
$ErrorActionPreference = 'Stop'
$cl = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $cl)) { throw 'vswhere.exe not found. Install VS2022 Build Tools first.' }
$vs = & $cl -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'VS2022 x86 C++ toolchain is missing.' }
$devcmd = Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
$work = Join-Path $env:TEMP ('mapgis-phase0-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$source = Join-Path $work 'wer_probe.c'
$exe = Join-Path $work 'wer_probe.exe'
$buildBatch = Join-Path $work 'build-x86.cmd'
@'
#include <windows.h>
int main(void) { RaiseException(EXCEPTION_ACCESS_VIOLATION, EXCEPTION_NONCONTINUABLE, 0, 0); return 99; }
'@ | Set-Content -LiteralPath $source -Encoding ascii
@"
@echo off
call "$devcmd" -no_logo -arch=x86
if errorlevel 1 exit /b %errorlevel%
cl.exe /nologo /W4 /Od /MT /Fe:"$exe" "$source"
exit /b %errorlevel%
"@ | Set-Content -LiteralPath $buildBatch -Encoding ascii
$buildProcess = Start-Process -FilePath $env:ComSpec -ArgumentList @('/d', '/c', "`"$buildBatch`"") -Wait -PassThru -NoNewWindow
if ($buildProcess.ExitCode -ne 0) { throw "x86 compilation failed: $($buildProcess.ExitCode)" }
$bytes = [IO.File]::ReadAllBytes($exe)
$peOffset = [BitConverter]::ToInt32($bytes, 0x3c)
$machine = [BitConverter]::ToUInt16($bytes, $peOffset + 4)
if ($machine -ne 0x14c) { throw ('Expected PE32 x86 machine 0x014c, got 0x{0:x4}' -f $machine) }
$dumpDir = Join-Path $env:ProgramData 'MapGIS\Dumps'
New-Item -ItemType Directory -Path $dumpDir -Force | Out-Null
$before = @(Get-ChildItem -LiteralPath $dumpDir -Filter 'wer_probe*.dmp' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName)
$process = Start-Process -FilePath $exe -PassThru -Wait
if ($process.ExitCode -ne -1073741819) { throw "Crash probe returned unexpected exit code $($process.ExitCode)." }
$deadline = (Get-Date).AddSeconds(90)
do {
    Start-Sleep -Seconds 2
    $dumps = @(Get-ChildItem -LiteralPath $dumpDir -Filter 'wer_probe*.dmp' -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notin $before })
} while (-not $dumps.Count -and (Get-Date) -lt $deadline)
if (-not $dumps.Count) { throw "No WER dump appeared in $dumpDir within 90 seconds." }
$sessionId = (Get-Process -Id $PID).SessionId
Write-Output ('SSH PASS; SessionId={0}; PE machine=0x{1:x4}; crash exit={2}; WER dump={3}' -f $sessionId, $machine, $process.ExitCode, $dumps[0].FullName)
Remove-Item -LiteralPath $work -Recurse -Force
POWERSHELL
)"
encoded="$(printf '%s' "$remote_script" | iconv -f UTF-8 -t UTF-16LE | base64 -w0)"
ssh -o BatchMode=yes -o ConnectTimeout=10 -p "$SSH_PORT" -i "$SSH_KEY" \
    "$SSH_USER@$SSH_HOST" "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand $encoded"
