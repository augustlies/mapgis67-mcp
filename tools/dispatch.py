#!/usr/bin/env python3
"""统一派单入口：按固定顺序选通道，跑一次，失败才换，不重复探测。

用法：
    python tools/dispatch.py --dispatch temp/xxx.md --task v14-wb-fix
    python tools/dispatch.py --health                 # 只看通道可用性，不消耗模型
    python tools/dispatch.py --dispatch ... --channel codex   # 强制指定（用户点名时用）

约定（用户拍板）：
  1. 默认顺序：pi(casa astra 6.2, thinking=high) -> codex(星驰 gpt-6.1-sol)
  2. 用户明确指定通道时，指定优先，不自动改
  3. 每个通道只跑一次；硬失败（不可用/退出码非0/无产出）才换下一个，总尝试 <= 2
  4. 不做重复探测：先用零成本的健康检查判断可用性，再决定跑哪个
  5. 必须报出实际用的通道与命令原文
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAGPIE_HOST, MAGPIE_PORT = "127.0.0.1", 3425
CASA_MODEL = "api-linuxdo/gpt-6.2-astra"
UA = "node"  # casa 按 UA 拦截，必须带正常 UA
# Windows 下 npm 只提供 pi.CMD / pi.ps1，CreateProcess 不会按 PATHEXT 解析 .cmd，
# 用字面量 "pi" 启动会 FileNotFoundError。健康检查与 build 必须共用这个已解析路径。
PI_EXE = shutil.which("pi") or "pi"

# Windows 控制台默认 GBK，中文输出会变问号；强制 UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def pi_health() -> tuple[bool, str]:
    """零成本检查：pi 可执行是否解析到、本地 magpie 代理在不在、casa 模型有没有被关掉。"""
    if not os.path.isfile(PI_EXE):
        return False, "pi 不在 PATH（未解析到 pi.CMD/pi.exe）"
    if not _port_open(MAGPIE_HOST, MAGPIE_PORT):
        return False, f"magpie 代理 {MAGPIE_HOST}:{MAGPIE_PORT} 未监听"
    url = f"http://{MAGPIE_HOST}:{MAGPIE_PORT}/v1/models"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        return False, f"models 查询失败: {exc}"
    ids = {m.get("id", "") for m in payload.get("data", [])}
    if CASA_MODEL not in ids:
        return False, f"casa 模型未提供（magpie Providers 里可能被关掉）: {CASA_MODEL}"
    return True, "ok"


def codex_exe() -> str | None:
    """codex 是 Windows 应用，PATH 里查不到；按已知位置探测，取最新可用的一个。"""
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    candidates: list[Path] = [
        home / ".codex" / "bin" / "codex.exe",
        home / ".codex" / ".sandbox-bin" / "codex.exe",
        *sorted(local.glob("OpenAI/Codex/bin/*/codex.exe")),
        *sorted(Path(r"C:\Program Files\WindowsApps").glob("OpenAI.Codex_*/app/resources/codex.exe")),
    ]
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return str(max(existing, key=lambda p: p.stat().st_mtime))
    return shutil.which("codex")


def codex_health() -> tuple[bool, str]:
    """零成本检查：codex 可执行 + 星驰 profile 配置存在。不发网络请求。"""
    exe = codex_exe()
    if not exe:
        return False, "codex 不存在（已探测 .codex\\bin、.codex\\.sandbox-bin、AppData\\Local\\OpenAI\\Codex、WindowsApps 与 PATH）"
    cfg = Path.home() / ".codex" / "xingchi.config.toml"
    if not cfg.is_file():
        return False, f"缺星驰 profile: {cfg}"
    return True, "ok"


CHANNELS = {
    "pi": {
        "health": pi_health,
        "build": lambda dispatch, task: [
            PI_EXE, "--no-session",
            "--provider", "magpie",
            "--model", CASA_MODEL,
            "--thinking", "high",
            "-p", f"@{dispatch}",
        ],
        "log": lambda task: f"pi-{task}.log",
    },
    "codex": {
        "health": codex_health,
        "build": lambda dispatch, task: [
            codex_exe() or "codex", "exec", "-p", "xingchi",
            "--config", 'approval_policy="never"',
            "-s", "danger-full-access",
            f"请严格按 {dispatch} 这份派单执行。",
        ],
        "log": lambda task: f"codex-{task}.log",
    },
}

DEFAULT_ORDER = ["pi", "codex"]


def run_once(name: str, dispatch: Path, task: str) -> dict:
    spec = CHANNELS[name]
    cmd = spec["build"](str(dispatch), task)
    log = REPO / "temp" / spec["log"](task)
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with log.open("w", encoding="utf-8") as fh:
        fh.write(f"# channel={name}\n# cmd={' '.join(cmd)}\n# cwd={REPO}\n\n")
        fh.flush()
        proc = subprocess.run(cmd, cwd=REPO, stdout=fh, stderr=subprocess.STDOUT)
    return {
        "channel": name,
        "cmd": " ".join(cmd),
        "exit_code": proc.returncode,
        "log": str(log),
        "seconds": round(time.time() - started, 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispatch")
    ap.add_argument("--task", default="task")
    ap.add_argument("--channel", choices=[*CHANNELS, "auto"], default="auto")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.health:
        for name in DEFAULT_ORDER:
            ok, why = CHANNELS[name]["health"]()
            print(f"{name}: {'OK' if ok else 'UNAVAILABLE'} ({why})")
        return 0

    if not args.dispatch:
        ap.error("需要 --dispatch 或 --health")
    dispatch = Path(args.dispatch).resolve()
    if not dispatch.is_file():
        print(f"派单不存在: {dispatch}", file=sys.stderr)
        return 2

    order = [args.channel] if args.channel != "auto" else DEFAULT_ORDER
    attempts, chosen = [], None
    for name in order:
        ok, why = CHANNELS[name]["health"]()
        if not ok:
            attempts.append({"channel": name, "skipped": why})
            print(f"[skip] {name}: {why}")
            continue
        if args.dry_run:
            print(f"[dry-run] {name}: {' '.join(CHANNELS[name]['build'](str(dispatch), args.task))}")
            return 0
        print(f"[run] {name}")
        result = run_once(name, dispatch, args.task)
        attempts.append(result)
        print(json.dumps(result, ensure_ascii=False))
        if result["exit_code"] == 0:
            chosen = name
            break
        print(f"[fail] {name} exit={result['exit_code']}，换下一个通道（不再重试同一通道）")

    print("\n=== 交付必须原样回报 ===")
    print(f"CHANNEL_USED={chosen or 'NONE'}")
    print(f"ATTEMPTS={json.dumps(attempts, ensure_ascii=False)}")
    return 0 if chosen else 1


if __name__ == "__main__":
    sys.exit(main())
