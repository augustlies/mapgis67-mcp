# License detection modes

`MAPGIS_LICENSE_MODE` selects `auto` (default), `dogserver`, `hardware_dog`,
or `explicit`. Any other value selects `auto` and is preserved verbatim in
`mode_requested`. Values are case sensitive.

## Evidence always comes first

`check_readiness()` reads the UTF-8 JSON file named by
`MAPGIS_DOGSERVER_READINESS_EVIDENCE`. Missing, unreadable or malformed evidence
is treated as absent. Before any process or device enumeration, valid evidence
allows execution in all four modes with `code=null` and
`license_source="readiness_evidence"`, even without a service process.

Valid evidence requires `verified=true`, `ready=true`, a nonempty `source` other
than `process_query` or `process_enumeration`, and an ISO-format `checked_at`.
The returned evidence keeps `path`, `source`, `verified`, `ready`, `checked_at`.
Process presence alone is not independent readiness evidence.

## Mode behavior without valid evidence

| Mode | Probe order and decision | Result code |
| --- | --- | --- |
| `dogserver` | Preserve the existing strict `dogserver_preflight` decision. Successful enumeration with no service is a definite absence; a process without independent evidence remains unknown. No hardware or explicit fallback. | No process: `ERR_DOGSERVER_NOT_RUNNING`; present or unknown: `ERR_DOGSERVER_STATUS_UNKNOWN`. |
| `hardware_dog` | Enumerate present PnP devices and match configured name or instance-id fragments. No process or explicit fallback. | Match: allow, `null`; no match after successful enumeration: `ERR_DOGSERVER_NOT_RUNNING`; unconfigured or probe denied: `ERR_LICENSE_UNCERTAIN`. |
| `explicit` | Trust the caller only when `MAPGIS_DOGSERVER_EXTERNAL=1`. No process or hardware probe. | Trusted: allow, `null`; otherwise `ERR_LICENSE_UNCERTAIN`. |
| `auto` | First apply the existing strict service-process decision, requiring independent readiness evidence; then try configured hardware matching; finally try explicit trust. Stop at the first successful path. | Success: `null`; otherwise always `ERR_LICENSE_UNCERTAIN`, never `ERR_DOGSERVER_NOT_RUNNING`. |

Every result contains `allowed`, `code`, `license_mode`, `license_source`,
`observed` (raw subprobe results), and `readiness_evidence` (or `null`).
`license_source` identifies the successful or selected dedicated path;
an unsuccessful `auto` result has `license_source=null`.
Native region-engine results also expose `license_mode` and `license_source`.

## Configuring a licensed USB dongle

In Windows Device Manager, find the actual dongle's device name or instance ID.
Copy a distinctive fragment into `MAPGIS_HARDWARE_DOG_MATCH`. Multiple fragments
are comma separated; surrounding whitespace and empty fragments are ignored.
Matching is case insensitive: a substring in either `FriendlyName` or
`InstanceId` is sufficient. There is no built-in vendor-name list.

Example placeholders (replace these with this machine's actual device values):

```powershell
$env:MAPGIS_LICENSE_MODE = 'hardware_dog'
$env:MAPGIS_HARDWARE_DOG_MATCH = 'My licensed USB device, USB/DEVICE_ID_FROM_DEVICE_MANAGER'
```

The default probe runs `powershell.exe -NoProfile -NonInteractive -Command`
with `Get-PnpDevice -PresentOnly | Select-Object Status,Class,FriendlyName,InstanceId | ConvertTo-Json -Compress`,
a 10-second timeout, hidden window, and UTF-8 output. Command failures, timeouts
and invalid JSON yield `probe_denied`, not a definite absence.
Without configured fragments, no device enumeration is attempted.

硬件狗路径尚未在真实正版狗环境验证，`MAPGIS_HARDWARE_DOG_MATCH` 的匹配串需用户按本机设备管理器实际名称填写。

## Explicit trust and native execution

`MAPGIS_DOGSERVER_EXTERNAL=1` is an explicit caller assertion that the licensing
environment is ready. It allows `explicit` mode and the last fallback of `auto`;
it does not override `dogserver` or `hardware_dog` decisions. Other values do not
enable trust. It does not discover hardware or verify a license itself.

This gate only reports problems early. The native worker's actual execution
result remains the real criterion. If confirmed absence of authorization leads
to a `#32770` dialog, the existing watchdog handles it.
No licensing-preflight path starts, stops or terminates `DogServer67.exe`;
no code path in this gate automatically launches the authorization service.
