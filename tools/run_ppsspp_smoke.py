#!/usr/bin/env python3
"""Run isolated cold-boot PPSSPP (PSPModel=0 32MB, Sound=True) smoke tests for all 4 NFS PSP titles,
capture 480x272 screenshots of rendered Chinese text, and assert zero memory/UMD errors in ppsspp.log."""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"E:\汉化工程\ea-psp-localization-kit")
RUNTIME = ROOT / "work" / "ppsspp_runtime"
SMOKE_ISOS = ROOT / "work" / "smoke_isos"
OUT_ROOT = ROOT / "deliver" / "verification" / "ppsspp_smoke"
OUT_ROOT.mkdir(parents=True, exist_ok=True)


class Debugger:
    def __init__(self, port: int, timeout: float = 25.0):
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                self.stream = socket.create_connection(("127.0.0.1", port), timeout=4)
                self.stream.settimeout(4)
                key = base64.b64encode(os.urandom(16)).decode()
                self.stream.sendall((
                    f"GET /debugger HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                    "Sec-WebSocket-Protocol: debugger.ppsspp.org\r\n\r\n"
                ).encode())
                header = bytearray()
                while not header.endswith(b"\r\n\r\n"):
                    header.extend(self.exact(1))
                if b" 101 " not in header:
                    raise ConnectionError(bytes(header[:200]))
                self.stream.settimeout(25)
                self.ticket = 0
                return
            except Exception as exc:
                last_error = exc
                try:
                    self.stream.close()
                except Exception:
                    pass
                time.sleep(0.5)
        raise ConnectionError(f"PPSSPP debugger connection failed: {last_error}")

    def exact(self, count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = self.stream.recv(count - len(data))
            if not chunk:
                raise ConnectionError("Debugger socket closed")
            data.extend(chunk)
        return bytes(data)

    def send(self, payload: bytes, opcode: int = 1):
        mask = os.urandom(4)
        size = len(payload)
        header = bytes([0x80 | opcode])
        if size < 126:
            header += bytes([0x80 | size])
        elif size < 65536:
            header += b"\xfe" + struct.pack(">H", size)
        else:
            header += b"\xff" + struct.pack(">Q", size)
        self.stream.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def receive(self) -> dict:
        payload = bytearray()
        while True:
            first, second = self.exact(2)
            size = second & 127
            if size == 126:
                size = struct.unpack(">H", self.exact(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self.exact(8))[0]
            mask = self.exact(4) if second & 128 else None
            chunk = self.exact(size)
            if mask:
                chunk = bytes(b ^ mask[i % 4] for i, b in enumerate(chunk))
            if first & 15 == 9:
                self.send(chunk, 10)
                continue
            if first & 15 == 8:
                raise ConnectionError("Debugger closed connection")
            payload.extend(chunk)
            if first & 0x80:
                return json.loads(payload)

    def request(self, event: str, **params) -> dict:
        self.ticket += 1
        ticket = self.ticket
        self.send(json.dumps(dict(event=event, ticket=ticket, **params)).encode())
        while True:
            result = self.receive()
            if result.get("ticket") == ticket:
                if result.get("event") == "error":
                    raise RuntimeError(result)
                return result

    def press(self, button: str, hold: float = 0.14, sleep_after: float = 0.5):
        self.request("input.buttons.send", buttons={button: True})
        time.sleep(hold)
        self.request("input.buttons.send", buttons={button: False})
        if sleep_after > 0:
            time.sleep(sleep_after)

    def read_mem(self, address: int, size: int) -> bytes:
        res = self.request("memory.read", address=address, size=size)
        return base64.b64decode(res["base64"], validate=True)

    def screenshot(self, out_path: Path, pix_fmt: str = "auto"):
        # Prefer native gpu.buffer.screenshot if supported (auto handles RGBA8888/RGB565/double buffering!)
        try:
            res = self.request("gpu.buffer.screenshot", type="display")
            b64 = res.get("base64")
            if b64:
                out_path.write_bytes(base64.b64decode(b64))
                return "gpu.buffer.screenshot"
        except Exception:
            pass
        # Fallback: direct VRAM read at 0x04000000
        if pix_fmt == "rgba8888":
            raw = self.read_mem(0x04000000, 512 * 272 * 4)
            arr = np.frombuffer(raw, dtype=np.uint8).reshape(272, 512, 4)[:, :480, :3]
            Image.fromarray(arr, "RGB").save(out_path)
            return "vram_rgba8888"
        raw = self.read_mem(0x04000000, 512 * 272 * 2)
        pixels = np.frombuffer(raw, dtype="<u2").reshape(272, 512)[:, :480]
        rgb = np.stack((pixels & 31, (pixels >> 5) & 63, (pixels >> 11) & 31), axis=-1)
        rgb *= np.array([8, 4, 8], dtype=np.uint16)
        Image.fromarray(rgb.astype("uint8"), "RGB").save(out_path)
        return "vram_rgb565"

    def close(self):
        try:
            self.stream.close()
        except Exception:
            pass


def find_free_port(start: int = 28510) -> int:
    for p in range(start, start + 50):
        try:
            with socket.socket() as s:
                s.bind(("127.0.0.1", p))
                return p
        except OSError:
            continue
    raise RuntimeError("No free port")


def launch_ppsspp(iso: Path, ev_dir: Path, port: int, desktop_name: str):
    ev_dir.mkdir(parents=True, exist_ok=True)
    memstick = ev_dir / "memstick"
    memstick.mkdir(parents=True, exist_ok=True)
    cfg = ev_dir / "ppsspp_smoke.ini"
    cfg.write_text(f"""[General]
FirstRun = False
SaveNewTextures = False
AutoRun = True
RemoteDebuggerOnStartup = True
RemoteDebuggerLocal = True
RemoteISOPort = {port}
RemoteShareOnStartup = False
PauseOnLostFocus = False
PauseWhenMinimized = False
EnableCheats = False
EnablePlugins = False
CheckForNewVersion = False
DiscordRichPresence = False
UISound = False
ReportingHost =
WindowWidth = 480
WindowHeight = 272
[Graphics]
GraphicsBackend = OPENGL
SoftwareRenderer = True
InternalResolution = 1
FrameSkip = 0
FullScreen = False
[Sound]
Enable = True
[SystemParam]
PSPModel = 0
Language = 1
""", encoding="utf-8")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateDesktopW.restype = wintypes.HANDLE
    handle = user32.CreateDesktopW(desktop_name, None, None, 0, 0x1FF, None)
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateDesktopW failed")
    startup = subprocess.STARTUPINFO()
    startup.lpDesktop = "winsta0\\" + desktop_name
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 1
    host_log = (ev_dir / "host.log").open("wb")
    proc = subprocess.Popen(
        [
            str(RUNTIME / "PPSSPPWindows64.exe"),
            "--windowed",
            f"--appendconfig={cfg}",
            f"--log={ev_dir / 'ppsspp.log'}",
            str(iso.resolve()),
        ],
        cwd=RUNTIME,
        startupinfo=startup,
        stdout=host_log,
        stderr=host_log,
    )
    return proc, host_log


def run_game_smoke(slug: str, expected_id: str, steps: list[tuple], pix_fmt: str = "rgb565") -> dict:
    iso = SMOKE_ISOS / f"{slug}_smoke.iso"
    assert iso.exists(), f"Missing smoke ISO: {iso}"
    ev_dir = OUT_ROOT / slug
    if ev_dir.exists():
        # Clean previous logs/shots
        for p in ev_dir.glob("*.png"):
            p.unlink()
        for p in ev_dir.glob("*.log"):
            p.unlink()
    port = find_free_port()
    proc, host_log = launch_ppsspp(iso, ev_dir, port, f"NFS4Smoke_{slug}")
    dbg = None
    shots = []
    game_info = {}
    try:
        dbg = Debugger(port, timeout=25.0)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            st = dbg.request("game.status")
            if st.get("game"):
                game_info = st["game"]
                break
            time.sleep(0.3)
        print(f"[{slug}] Connected: id={game_info.get('id')} title={game_info.get('title')}", flush=True)
        assert game_info.get("id") == expected_id, f"Expected {expected_id}, got {game_info}"

        for action in steps:
            kind = action[0]
            if kind == "wait":
                time.sleep(action[1])
            elif kind == "press":
                btn = action[1]
                after = action[2] if len(action) > 2 else 0.8
                dbg.press(btn, sleep_after=after)
            elif kind == "shot":
                lbl = action[1]
                out_png = ev_dir / f"{lbl}.png"
                mode = dbg.screenshot(out_png, pix_fmt=pix_fmt)
                shots.append({"label": lbl, "path": str(out_png), "mode": mode})
                print(f"  [{slug}] shot {lbl}.png ({mode})", flush=True)
    finally:
        if dbg:
            dbg.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
        host_log.close()

    # Audit ppsspp.log for fatal memory/UMD errors (strict gate: missing log or non-zero error fails!)
    log_path = ev_dir / "ppsspp.log"
    if not log_path.exists():
        raise RuntimeError(f"[{slug}] Missing required PPSSPP log: {log_path}")
    log_txt = log_path.read_text(encoding="utf-8", errors="replace")
    bad_mem = log_txt.count("Bad memory access")
    umd_err = log_txt.count("DVDUMD_READ E[")

    def sha256_file(p: Path) -> str:
        h = hashlib.sha256()
        with p.open("rb") as fh:
            while chunk := fh.read(4 * 1024 * 1024):
                h.update(chunk)
        return h.hexdigest()

    result = {
        "slug": slug,
        "expected_id": expected_id,
        "actual_id": game_info.get("id"),
        "title": game_info.get("title"),
        "iso_path": str(iso),
        "iso_sha256": sha256_file(iso),
        "script_sha256": sha256_file(Path(__file__)),
        "bad_memory_access": bad_mem,
        "dvdumd_read_errors": umd_err,
        "target_errors_clean": (bad_mem == 0 and umd_err == 0),
        "shots": shots,
        "log_path": str(log_path),
    }
    (ev_dir / "smoke_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[{slug}] DONE: bad_mem={bad_mem}, umd_err={umd_err}, shots={len(shots)}", flush=True)
    if bad_mem > 0 or umd_err > 0:
        raise RuntimeError(f"[{slug}] Target PPSSPP error gate FAILED: bad_mem={bad_mem}, umd_err={umd_err}")
    return result


SCRIPTS = {
    "underground_rivals": ("ULUS10007", "rgb565", [
        ("wait", 7.0), ("shot", "01_boot"),
        ("press", "start", 2.0), ("shot", "02_after_start1"),
        ("press", "cross", 2.5), ("shot", "03_after_cross1"),
        ("wait", 4.0), ("press", "start", 2.5), ("shot", "04_title_or_prompt"),
        ("press", "cross", 3.0), ("shot", "05_title_fadein"),
        ("wait", 3.5), ("shot", "06_title_zh"),
        ("press", "start", 3.0), ("shot", "07_menu1"),
        ("press", "start", 2.5), ("shot", "08_menu2"),
    ]),
    "prostreet": ("ULAS42129", "rgb565", [
        ("wait", 7.0), ("shot", "01_savedata"),
        ("press", "cross", 2.0), ("press", "cross", 2.0), ("press", "circle", 2.0),
        ("wait", 5.0), ("shot", "02_after_dialog"),
        ("press", "start", 2.0), ("press", "cross", 2.0), ("shot", "03_psa_or_intro"),
        ("wait", 8.0), ("shot", "04_title"),
        ("press", "start", 3.0), ("shot", "05_after_title"),
        ("press", "cross", 3.0), ("shot", "06_menu1"),
        ("press", "cross", 3.0), ("shot", "07_menu2"),
    ]),
    "undercover": ("ULUS10376", "rgb565", [
        ("wait", 7.0), ("shot", "01_savedata"),
        ("press", "cross", 2.5), ("press", "start", 2.0), ("shot", "02_logo"),
        ("wait", 10.0), ("shot", "03_after_psa"),
        ("press", "start", 2.5), ("press", "cross", 2.5), ("shot", "04_title"),
        ("wait", 5.0), ("shot", "05_title2"),
        ("press", "start", 3.0), ("shot", "06_menu1"),
        ("press", "cross", 3.0), ("shot", "07_menu2"),
    ]),
    "shift": ("ULUS10462", "rgba8888", [
        ("wait", 9.0), ("shot", "01_lang"),
        ("press", "cross", 3.0), ("shot", "02_after_lang"),
        ("wait", 4.0), ("press", "cross", 2.5), ("shot", "03_psa"),
        ("wait", 4.0), ("press", "start", 2.5), ("shot", "04_title1"),
        ("wait", 2.0), ("shot", "05_title2"),
        ("press", "start", 3.0), ("shot", "06_after_title"),
        ("press", "cross", 3.0), ("shot", "07_menu1"),
        ("press", "cross", 3.0), ("shot", "08_menu2"),
    ]),
}


def main():
    targets = sys.argv[1:] or list(SCRIPTS.keys())
    agg_path = OUT_ROOT / "all_smoke_results.json"
    agg: dict = {}
    if agg_path.exists():
        try:
            loaded = json.loads(agg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                agg = loaded
        except Exception:
            agg = {}
    for t in targets:
        eid, pfmt, steps = SCRIPTS[t]
        agg[t] = run_game_smoke(t, eid, steps, pix_fmt=pfmt)
    agg_path.write_text(json.dumps(agg, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
