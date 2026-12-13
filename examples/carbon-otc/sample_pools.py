"""Sample active Carbon EA pool occupancy through the isolated PPSSPP debugger."""
import argparse
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'runtime'))
from ppsspp_driver import Debugger

PSP_RAM_START = 0x08800000
PSP_RAM_END = 0x0A000000
BASE = 0x08804000


def count_free(backing, data):
    cursor = prev = free = largest = 0
    while cursor + 16 <= len(data):
        tag, flags, _, next_address, previous = struct.unpack_from('<HHIII', data, cursor)
        assert previous == prev
        assert tag >> 8 == 0x42 or tag & 0xff == 0x42, hex(tag)
        if not next_address:
            assert tag == 0x4253
            return free, largest
        next_offset = next_address - backing
        assert cursor + 16 <= next_offset <= len(data) - 16
        if flags & 0x4000:
            assert tag == 0x4246
            span = next_offset - cursor
            free += span
            largest = max(largest, span)
        prev, cursor = backing + cursor, next_offset
    raise AssertionError('Pool tail marker missing')


def sample(debugger, base):
    addresses = {'AipMemPool': (0x3cf888, 0x400000), 'LoadingScreenHeap': (0x3d95b4, 0x2bc00)}
    out = {}
    for pool, (relative, capacity) in addresses.items():
        backing, = struct.unpack('<I', debugger.read_mem(base + relative, 4))
        if pool == 'LoadingScreenHeap' and PSP_RAM_START <= backing < PSP_RAM_END:
            backing, = struct.unpack('<I', debugger.read_mem(backing, 4))
        if not backing:
            out[pool] = None
            continue
        assert PSP_RAM_START <= backing and backing + capacity <= PSP_RAM_END, (pool, hex(backing))
        free, largest = count_free(backing, debugger.read_mem(backing, capacity))
        out[pool] = {'capacity': capacity, 'occupied_bytes': capacity - free, 'largest_free_span': largest}
    cage, = struct.unpack('<I', debugger.read_mem(base + 0x3ca22c, 4))
    out['RenderCagePool'] = None
    if PSP_RAM_START <= cage <= PSP_RAM_END - 0x54:
        allocator, = struct.unpack('<I', debugger.read_mem(cage + 0x50, 4))
        if PSP_RAM_START <= allocator <= PSP_RAM_END - 4:
            backing, = struct.unpack('<I', debugger.read_mem(allocator, 4))
            if PSP_RAM_START <= backing <= PSP_RAM_END - 0x20:
                tail, = struct.unpack('<I', debugger.read_mem(backing + 0x1c, 4))
                capacity = tail + 0x30 - backing
                if capacity in (0x380000, 0x3b0000, 0x3c0000) and backing + capacity <= PSP_RAM_END:
                    free, largest = count_free(backing, debugger.read_mem(backing, capacity))
                    out['RenderCagePool'] = {'capacity': capacity, 'occupied_bytes': capacity - free,
                                             'largest_free_span': largest}
    graphics, = struct.unpack('<I', debugger.read_mem(base + 0x3caf18, 4))
    out['TextureVRAM'] = None
    if PSP_RAM_START <= graphics <= PSP_RAM_END - 28:
        backing, capacity = struct.unpack('<II', debugger.read_mem(graphics + 0x14, 8))
        if 0x04000000 <= backing < backing + capacity <= 0x04200000:
            free, largest = count_free(backing, debugger.read_mem(backing, capacity))
            out['TextureVRAM'] = {'capacity': capacity, 'occupied_bytes': capacity - free, 'largest_free_span': largest}
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=lambda value: int(value, 0), default=BASE)
    parser.add_argument('--seconds', type=int, default=1)
    args = parser.parse_args()
    debugger = Debugger()
    try:
        status = debugger.request('game.status')
        assert status['game']['id'] == 'ULAS42080', status
        assert debugger.read_mem(args.base + 0x3a79b8, 11) == b'AipMemPool\0', hex(args.base)
        clock = time.monotonic()
        while True:
            try:
                print(json.dumps(dict(seconds=round(time.monotonic() - clock, 2), **sample(debugger, args.base))), flush=True)
            except AssertionError as error:
                print(json.dumps({'sample_error': str(error)}), flush=True)
            if time.monotonic() - clock >= args.seconds:
                break
            time.sleep(0.4)
    finally:
        debugger.close()
