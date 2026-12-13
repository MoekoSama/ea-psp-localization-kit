import argparse
import ctypes
import subprocess
import sys
import time
from pathlib import Path
from ctypes import wintypes

import numpy as np
from PIL import Image

RUNTIME = Path(__file__).parent / "emulator"
sys.path.insert(0, str(Path(__file__).parent))
import ppsspp_driver as bb


def snapshot(debugger, path):
    raw = debugger.read_mem(0x04000000, 512 * 272 * 2)
    pixels = np.frombuffer(raw, dtype=np.uint16).reshape(272, 512)[:, :480]
    rgb = np.stack((
        ((pixels & 0x001F) << 3).astype(np.uint8),
        (((pixels >> 5) & 0x003F) << 2).astype(np.uint8),
        (((pixels >> 11) & 0x001F) << 3).astype(np.uint8),
    ), axis=-1)
    Image.fromarray(rgb, "RGB").save(path)
    print(f"{path.name}: mean-luma={rgb.mean():.1f}")


def press(debugger, button, delay=1.0):
    debugger.press(button, duration=3, sleep_after=delay)


def main():
    parser = argparse.ArgumentParser(description="Run an isolated PSP-1000 Carbon OTC check.")
    parser.add_argument("iso", nargs="?", type=Path, default=Path(
        r"E:\deepseek-harness\nfs_psp_feasibility\deliver\汉化镜像\NFS_Carbon_Own_the_City_Asia_CHS.iso"))
    parser.add_argument("--name", default="baseline", help="Evidence subdirectory under runs/")
    args = parser.parse_args()
    iso = args.iso.resolve()
    if not iso.is_file() or iso.suffix.lower() != ".iso":
        raise SystemExit(f"ISO not found: {iso}")
    out = Path(__file__).parent / "runs" / args.name
    out.mkdir(parents=True, exist_ok=True)
    log = out / "ppsspp.log"
    proc = bb.launch(iso, out, sound=True)
    debugger = None
    try:
        debugger = bb.Debugger(timeout=30)
        # PPSSPP opens its debugger before the ISO's emulated CPU is ready.
        time.sleep(10)
        snapshot(debugger, out / "01_startup.png")
        time.sleep(8)
        snapshot(debugger, out / "02_opening_movie.png")
        press(debugger, "cross", 4)
        snapshot(debugger, out / "03_title_or_menu.png")
        press(debugger, "cross", 3)
        time.sleep(5)
        snapshot(debugger, out / "04_menu_or_save_setup.png")
        press(debugger, "cross", 2)
        time.sleep(12)
        snapshot(debugger, out / "05_loading_or_gameplay.png")
        press(debugger, "start", 2)
        time.sleep(2)
        snapshot(debugger, out / "06_hud_or_pause.png")
        # Allow boot-time and initial-play transitions to expose MEMMAP/DVD failures.
        time.sleep(20)
    finally:
        if debugger:
            debugger.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
    if log.exists():
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        faults = [line for line in lines if any(term in line.lower() for term in
                  ("memfault", "bad memory access", "dvdumd_read", "memmap"))]
        (out / "runtime_summary.txt").write_text(
            f"ISO: {iso}\nSound: enabled\nPSPModel: 0\nMatched runtime error lines: {len(faults)}\n" +
            "\n".join(faults), encoding="utf-8")
        print(f"Runtime error matches: {len(faults)} (see {out / 'runtime_summary.txt'})")


if __name__ == "__main__":
    main()
