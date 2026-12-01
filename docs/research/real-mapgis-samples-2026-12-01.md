# Real MapGIS 6.x sample readback — 2026-12-01

Owner: MapGIS 总控 (collected with the Windows login identity held by MapGIS Infra; SDK line could not read that private key itself).

## Evidence location

- Installed software: `C:\3DMine Plus Mining Software Remote\` on `湖女之剑` (Windows 11 Home x64, build 26300).
- MapGIS x86 module: `bin\nt_i386\Module_Mapgis.dll` (712192 bytes) — file existence/size only, **not** loaded, linked, or called.
- Registry: `HKCU\SOFTWARE\MapGIS\MAPGIS6x编辑系统` with `MpSettings` (`PackSave=0`, display flags) and `MpParamter` values; read-only, not modified.
- Sample originals: under `demo\...` with `.WT`/`.WL`/`.WP` files. 12 files were copied to a temporary Windows directory, then to the shared workspace `sdk/samples/`. Originals were not modified.
- No public SDK headers (`.h`/`.hpp`/`.inc`) and no TypeLib for MapGIS were found in the installed tree. `VBE6EXT.OLB` is a Visual Basic extension library, not a MapGIS SDK.

## Read-only parse result

Titan, Python 3.11.2, `mapgis2shp==2.7.3` (`pymapgis` import) installed into `/tmp/mapgis67-sdk-readonly/site-packages`; Reader fully parses each file in memory, no exports retained, no writes to inputs.

Command (run on Titan with the sample directory synced):

```sh
python3 /tmp/probe_real_samples.py
```

Result — all 12 real samples parsed; count, geometry family, fields and bbox extracted:

| file | sha256 (first 16) | type | features | geometry | fields | bbox (xmin,ymin,xmax,ymax) |
|---|---|---|---|---|---|---|
| 00_图列.WL | 59d652184c75d207 | LINE | 92 | LineString | ID, 长度 | 551.246, 111.862, 651.375, 668.490 |
| 01_图列.WT | 1ce4f6557a59ef67 | POINT | 113 | Point | ID | 73.474, 113.430, 636.103, 695.636 |
| 02_PM.WL | 3e65da80c6721b7e | LINE | 34 | LineString | ID, 长度 | 6099.621, 40300.685, 6666.238, 41722.598 |
| 03_PM.WT | ebe25e54d8e3b7ce | POINT | 36 | Point | ID | 6095.675, 40293.765, 6666.802, 41722.205 |
| 04_TC.WL | aeb359ad06361fc8 | LINE | 32 | LineString | ID, 长度 | 5680.017, 40844.065, 6766.071, 41494.362 |
| 05_TC.WT | 7adb07a678b55716 | POINT | 56 | Point | ID | 5667.679, 40839.108, 6733.656, 41493.851 |
| 06_ZK.WL | 21edbf24ad36bedf | LINE | 55 | LineString | ID, 长度 | 5950.707, 40912.296, 6736.170, 41726.836 |
| 07_ZK.WT | 9029c45f24b1ee26 | POINT | 56 | Point | ID | 5910.154, 40910.452, 6802.101, 41716.074 |
| 08_倾角.WT | 2fb193c7f14052f9 | POINT | 36 | Point | ID | 5717.337, 40434.001, 6894.124, 41675.956 |
| 09_其他标注.WL | 1dc57956c5103a0f | LINE | 20 | LineString | ID, 长度 | 5507.431, 39937.653, 7056.033, 41543.711 |
| 10_其他标注.WT | 7c5dc18e62ad1267 | POINT | 52 | Point | ID | 4810.390, 39943.336, 6740.235, 41553.361 |
| 11_剖面图.WL | 3711f219ba1d93ca | LINE | 377 | LineString | ID, 长度 | 5038.891, 39416.643, 6595.262, 39847.918 |

All parsed files returned `crs: null`; do not infer an EPSG code from them. No `.WP` sample was among the first 12 collected, but a `.WP` (487007 bytes) was observed in the installed demo tree.

## What this proves and what it does not

- Proves: a Linux read-only Python path can read genuine MapGIS 6.x `.WT`/`.WL` data from this PC's installation and return counts, geometry, fields and bbox. This is evidence for read-side capability only.
- Does **not** prove: the x86 SDK ABI, any `projdll.h`/`cordcvt.h`/`Gistopo.h` signature, field offsets, `_SetPackFlag` packing, soft-delete semantics, interactive Session 1+ Worker, licence dongle, or write-back. None of those were exercised.
- The parsed fields came from pymapgis's own parser, not from an authorized SDK header. Do not treat them as verified SDK ABI.
- The x86 `Module_Mapgis.dll` was only listed as a file; no export table, symbol, or call was inspected.
