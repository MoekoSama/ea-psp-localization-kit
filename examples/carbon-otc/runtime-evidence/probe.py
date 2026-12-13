"""Drive a separate software-OpenGL PPSSPP instance and capture Carbon frames."""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

import ppsspp_driver as bb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sample_pools import BASE, sample

OUT = HERE / (sys.argv[2] if len(sys.argv) > 2 else 'candidate-interactive')
OUT.mkdir(exist_ok=True)
ISO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent / 'candidate-subtitles/NFS_Carbon_OTC_Asia_CHS_candidate.iso'
proc = bb.launch(ISO, OUT, sound=True)
debugger = None


def capture(label):
    raw = debugger.read_mem(0x04000000, 512 * 272 * 2)
    pixels = np.frombuffer(raw, dtype='<u2').reshape(272, 512)[:, :480]
    rgb = np.stack((pixels & 31, (pixels >> 5) & 63, (pixels >> 11) & 31), axis=-1)
    rgb *= np.array([8, 4, 8], dtype=np.uint16)
    Image.fromarray(rgb.astype('uint8'), 'RGB').save(OUT / f'{label}.png')
    try:
        pools = sample(debugger, BASE)
    except AssertionError as error:
        pools = {'sample_error': str(error)}
    with (OUT / 'scene-pools.jsonl').open('a', encoding='utf-8') as file:
        file.write(json.dumps(dict(scene=label, **pools)) + '\n')
    print(label, pools, flush=True)


try:
    debugger = bb.Debugger(timeout=15)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        state = debugger.request('game.status')
        if state.get('game'):
            break
        time.sleep(0.3)
    assert state['game']['id'] == 'ULAS42080'
    print('Ready. Commands: shot NAME, press BUTTON [SECONDS], wait SECONDS, quit', flush=True)
    for line in sys.stdin:
        command, *args = line.split()
        if command == 'quit':
            break
        if command == 'shot':
            capture(args[0])
        elif command == 'press':
            button = args[0]
            debugger.request('input.buttons.send', buttons={button: True})
            time.sleep(float(args[1]) if len(args) > 1 else 0.12)
            debugger.request('input.buttons.send', buttons={button: False})
        elif command == 'wait':
            time.sleep(float(args[0]))
finally:
    if debugger:
        debugger.close()
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=5)
