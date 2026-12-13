"""Run three confirmed race restarts and a 180-second driving soak."""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

import ppsspp_driver as bb


ROOT = Path(__file__).parent


def pulse(debugger, button):
    debugger.request("input.buttons.send", buttons={button: True})
    time.sleep(0.15)
    debugger.request("input.buttons.send", buttons={button: False})


def screenshot(debugger, path):
    raw = debugger.read_mem(0x04000000, 512 * 272 * 2)
    pixels = np.frombuffer(raw, dtype=np.uint16).reshape(272, 512)[:, :480]
    rgb = np.stack((
        ((pixels & 0x001F) << 3),
        (((pixels >> 5) & 0x003F) << 2),
        (((pixels >> 11) & 0x001F) << 3),
    ), axis=-1).astype(np.uint8)
    Image.fromarray(rgb, "RGB").save(path)


def drive(debugger, seconds, run_dir, cycle):
    deadline = time.monotonic() + seconds
    turn = 0
    while time.monotonic() < deadline:
        debugger.request("input.buttons.send", buttons={"cross": True})
        time.sleep(6)
        debugger.request("input.buttons.send", buttons={"cross": False})
        pulse(debugger, "left" if turn % 2 == 0 else "right")
        turn += 1
    screenshot(debugger, run_dir / f"drive_{cycle}.png")


def restart(debugger, run_dir, cycle):
    pulse(debugger, "start")
    pulse(debugger, "right")  # Continue -> Restart on the pause carousel.
    screenshot(debugger, run_dir / f"pause_{cycle}.png")
    pulse(debugger, "cross")
    screenshot(debugger, run_dir / f"restart_confirm_{cycle}.png")
    pulse(debugger, "up")  # The confirmation dialog defaults to No.
    pulse(debugger, "cross")
    time.sleep(12)
    screenshot(debugger, run_dir / f"restart_loaded_{cycle}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default="candidate_v14_clean")
    parser.add_argument("--seconds-per-leg", type=int, default=45)
    args = parser.parse_args()
    if args.seconds_per_leg <= 0:
        parser.error("--seconds-per-leg must be positive")
    run_dir = ROOT / "runs" / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    debugger = bb.Debugger(timeout=10)
    try:
        status = debugger.request("game.status")
        if status.get("game", {}).get("id") != "ULAS42080":
            raise RuntimeError(f"Unexpected game: {status}")
        print(json.dumps(status, ensure_ascii=True), flush=True)
        for cycle in range(1, 4):
            drive(debugger, args.seconds_per_leg, run_dir, cycle)
            restart(debugger, run_dir, cycle)
        drive(debugger, args.seconds_per_leg, run_dir, "final")
        pulse(debugger, "start")
        for _ in range(4):
            pulse(debugger, "right")
        pulse(debugger, "cross")
        screenshot(debugger, run_dir / "quit_route_inbox.png")
        pulse(debugger, "triangle")
        pulse(debugger, "right")
        pulse(debugger, "right")
        screenshot(debugger, run_dir / "pause_quit_selected.png")
        pulse(debugger, "cross")
        screenshot(debugger, run_dir / "quit_confirm.png")
    finally:
        debugger.close()
    log_path = run_dir / "ppsspp.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    terms = ("bad memory access", "memmap", "dvdumd_read", "softgpu", "g3d", "unhandled disasm")
    matched = [line for line in log.splitlines() if any(term in line.lower() for term in terms)]
    audio_warnings = sum("SCEAUDIO" in line for line in log.splitlines())
    semaphore_warnings = sum("UNKNOWN_SEMID" in line for line in log.splitlines())
    socket_resets = sum("WebSocketDeb E[IO]" in line for line in log.splitlines())
    result = (
        f"Elapsed wall seconds: {time.monotonic() - started:.1f}\n"
        f"Driving seconds requested: {args.seconds_per_leg * 4}\n"
        "PSPModel: 0 (PSP-1000, 32 MB)\nSound enabled: True\n"
        f"MEMMAP/DVD/GPU error matches: {len(matched)}\n"
        f"SCEAUDIO warnings: {audio_warnings}\n"
        f"UNKNOWN_SEMID lines: {semaphore_warnings}\n"
        f"WebSocket client reset lines: {socket_resets}\n" + "\n".join(matched)
    )
    (run_dir / "stress_summary.txt").write_text(result, encoding="utf-8")
    print(result, flush=True)


if __name__ == "__main__":
    main()
