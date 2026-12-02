"""只读扫描 MapGIS DLL/OCX 的 PE 资源，检测是否内嵌 TypeLib。

纯字节解析：不 LoadLibrary、不 LoadTypeLib、不 regsvr32、不执行任何代码。
64 位 Python 即可运行，与 32/64 位无关。

两个兼容点（实测踩到过）：
1. TypeLib 资源常以字符串类型 "TYPELIB" 出现，而不是数字类型 8。
2. VB6 系链接器写出的资源目录，高位含义与 PE 规范相反；
   因此不靠高位判断，而靠"目标偏移处是否像一个合法目录"来判定层级。
"""
import json
import struct
from pathlib import Path

ROOTS = {
    "D_GIS": Path(r"D:\GIS\mapgis67\program"),
    "AI_PLAYGROUND": Path(r"D:\AI Playground\GIS\mapgis67\program"),
}
OUT = Path(r"D:\AI Playground\MapGIS67-Phase0\probe-output\pe-typelib-resources.json")

RT_TYPELIB = 8
MAX_DIR_DEPTH = 3


def parse_pe(data: bytes):
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return None
    coff = e_lfanew + 4
    machine, nsect, _ts, _sp, _nsym, opt_size, _chars = struct.unpack_from("<HHIIIHH", data, coff)
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    is_pe32_plus = magic == 0x20B
    dd_off = opt + (112 if is_pe32_plus else 96)
    nrva = struct.unpack_from("<I", data, opt + (108 if is_pe32_plus else 92))[0]
    dirs = []
    for i in range(min(nrva, 16)):
        rva, size = struct.unpack_from("<II", data, dd_off + i * 8)
        dirs.append((rva, size))
    sect_off = opt + opt_size
    sections = []
    for i in range(nsect):
        b = sect_off + i * 40
        name = data[b:b + 8].rstrip(b"\x00").decode("latin-1")
        vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, b + 8)
        sections.append((name, vaddr, vsize, raddr, rsize))
    return {"machine": hex(machine), "pe32plus": is_pe32_plus,
            "dirs": dirs, "sections": sections}


def rva_to_off(pe, rva):
    for _n, vaddr, vsize, raddr, rsize in pe["sections"]:
        if vaddr <= rva < vaddr + max(vsize, rsize):
            return raddr + (rva - vaddr)
    return None


def resname(data: bytes, base: int, name_field: int) -> str:
    off = base + (name_field & 0x7FFFFFFF)
    ln = struct.unpack_from("<H", data, off)[0]
    return data[off + 2:off + 2 + ln * 2].decode("utf-16-le", "replace")


def looks_like_dir(data: bytes, base: int, pos: int, res_span: int) -> bool:
    """目标偏移处是否像一个资源目录（头部计数合理、条目落在资源区内）。"""
    if pos + 16 > len(data) or not (base <= pos < base + res_span):
        return False
    _ch, _ts, _maj, _mi, nn, ni = struct.unpack_from("<IIHHHH", data, pos)
    total = nn + ni
    if total == 0 or total > 64:
        return False
    end = pos + 16 + total * 8
    if end > len(data) or end > base + res_span:
        return False
    for i in range(total):
        nf, of = struct.unpack_from("<II", data, pos + 16 + i * 8)
        tgt = of & 0x7FFFFFFF
        if tgt <= 0 or base + tgt >= base + res_span:
            return False
        if nf & 0x80000000:
            no = base + (nf & 0x7FFFFFFF)
            if no + 2 > len(data):
                return False
            ln = struct.unpack_from("<H", data, no)[0]
            if ln == 0 or ln > 128:
                return False
    return True


def collect(data: bytes, pe, base: int, pos: int, depth: int, res_span: int, out: list):
    """深度优先：目录就下钻，否则按数据项读取。"""
    if depth > MAX_DIR_DEPTH or pos + 16 > len(data):
        return
    _ch, _ts, _maj, _mi, nn, ni = struct.unpack_from("<IIHHHH", data, pos)
    for i in range(nn + ni):
        ent = pos + 16 + i * 8
        if ent + 8 > len(data):
            return
        _nf, of = struct.unpack_from("<II", data, ent)
        tgt = base + (of & 0x7FFFFFFF)
        if looks_like_dir(data, base, tgt, res_span):
            collect(data, pe, base, tgt, depth + 1, res_span, out)
        else:
            if tgt + 16 <= len(data):
                rva, sz, cp, reserved = struct.unpack_from("<IIII", data, tgt)
                if reserved == 0 and 0 < sz <= res_span:
                    out.append({"rva": rva, "size": sz, "codepage": cp})


def find_typelib(data: bytes, pe):
    res_rva, res_size = pe["dirs"][2]
    if not res_rva:
        return []
    base = rva_to_off(pe, res_rva)
    if base is None:
        return []
    _ch, _ts, _maj, _mi, nn, ni = struct.unpack_from("<IIHHHH", data, base)
    found = []
    for i in range(nn + ni):
        ent = base + 16 + i * 8
        nf, of = struct.unpack_from("<II", data, ent)
        if nf & 0x80000000:
            label = resname(data, base, nf)
            is_tl = label.upper() == "TYPELIB"
        else:
            label = nf & 0xFFFF
            is_tl = label == RT_TYPELIB
        if not is_tl:
            continue
        items = []
        tgt = base + (of & 0x7FFFFFFF)
        if looks_like_dir(data, base, tgt, res_size):
            collect(data, pe, base, tgt, 1, res_size, items)
        elif tgt + 16 <= len(data):
            rva, sz, cp, reserved = struct.unpack_from("<IIII", data, tgt)
            if reserved == 0 and 0 < sz <= res_size:
                items.append({"rva": rva, "size": sz, "codepage": cp})
        found.extend(items)
    return found


def main():
    report = {}
    for label, root in ROOTS.items():
        if not root.is_dir():
            report[label] = {"error": f"missing {root}"}
            continue
        files = sorted(p for p in root.iterdir() if p.suffix.lower() in (".dll", ".ocx", ".exe"))
        entries = []
        for p in files:
            try:
                data = p.read_bytes()
                pe = parse_pe(data)
                if not pe:
                    entries.append({"name": p.name, "error": "not PE"})
                    continue
                tl = find_typelib(data, pe)
                entries.append({
                    "name": p.name,
                    "size": len(data),
                    "machine": pe["machine"],
                    "typelib_count": len(tl),
                    "typelib_sizes": [t["size"] for t in tl],
                })
            except Exception as e:  # noqa: BLE001
                entries.append({"name": p.name, "error": repr(e)})
        report[label] = {"root": str(root), "total": len(files), "entries": entries}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    for label in ROOTS:
        r = report[label]
        if "entries" not in r:
            print(f"{label}: {r}")
            continue
        with_tl = [e for e in r["entries"] if e.get("typelib_count")]
        print(f"\n=== {label} ({r['root']}) 共 {r['total']} 个 PE ===")
        print(f"含 TYPELIB 资源的文件数: {len(with_tl)}")
        for e in with_tl:
            print(f"  {e['name']:<24} 资源数={e['typelib_count']} 字节={e['typelib_sizes']}")
        mach = {}
        for e in r["entries"]:
            k = e.get("machine", "ERR")
            mach[k] = mach.get(k, 0) + 1
        print(f"架构分布: {mach}")
    print(f"\njson: {OUT}")


if __name__ == "__main__":
    main()
