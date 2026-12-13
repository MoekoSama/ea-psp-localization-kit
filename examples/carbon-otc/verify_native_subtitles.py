"""Exercise Carbon's original LOC and STF parsers under Unicorn MIPS32."""
import csv
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_MIPS, UC_HOOK_CODE, UC_MODE_LITTLE_ENDIAN, UC_MODE_MIPS32, Uc
from unicorn import mips_const as reg

from inventory import HERE
from build_loc import read_loc_bytes

ENTRY_RETURN = 0x610000
LOC = 0x600000
STF = 0x602000
STF_OBJECT = 0x603000
EVENTS = 0x620000
EVENT_SIZE = 0x34
EVENT_CAPACITY = 128

boot = (HERE / 'carbon_boot.bin').read_bytes()
assert boot[:4] == b'\x7fELF' and len(boot) == 5_566_745
offset, _, _, size = struct.unpack_from('<4I', boot, 56)
cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
cpu.mem_map(0, 0x800000)
cpu.mem_write(0, boot[offset:offset + size])
cpu.reg_write(reg.UC_MIPS_REG_SP, 0x7ff000)


def call(address, *args):
    for register, value in zip((reg.UC_MIPS_REG_A0, reg.UC_MIPS_REG_A1, reg.UC_MIPS_REG_A2), args):
        cpu.reg_write(register, value)
    cpu.reg_write(reg.UC_MIPS_REG_RA, ENTRY_RETURN)
    cpu.emu_start(address, ENTRY_RETURN, count=8_000_000)
    assert cpu.reg_read(reg.UC_MIPS_REG_PC) == ENTRY_RETURN, hex(address)
    return cpu.reg_read(reg.UC_MIPS_REG_V0)


def allocate_events(machine, _address, _size, _data):
    assert machine.reg_read(reg.UC_MIPS_REG_A0) <= EVENT_CAPACITY
    assert machine.reg_read(reg.UC_MIPS_REG_A1) == EVENT_SIZE
    machine.reg_write(reg.UC_MIPS_REG_V0, EVENTS)
    machine.reg_write(reg.UC_MIPS_REG_PC, machine.reg_read(reg.UC_MIPS_REG_RA))


if __name__ == '__main__':
    candidate = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'candidate-v6'
    sample = candidate / 'assets' / 'USRDIR' / 'video'
    for index in range(10):
        original_format = (sample / f'video_{index:02}English.loc').read_bytes()
        texts = read_loc_bytes(original_format)
        cpu.mem_write(LOC, original_format)
        assert call(0x8952c, LOC, 2) == len(texts)
        for row, expected in enumerate(texts):
            pointer = call(0x896ec, LOC, row)
            assert bytes(cpu.mem_read(pointer, 2 * len(expected) + 2)).decode('utf-16-le') == expected + '\0'
        print(f'video_{index:02}: native LOC readback {len(texts)} rows', flush=True)
    cpu.hook_add(UC_HOOK_CODE, allocate_events, begin=0x3743e4, end=0x3743e4)
    for index in range(10):
        timeline = (sample / f'video_{index:02}.stf').read_bytes()
        rows = list(csv.reader(timeline.decode('ascii').splitlines(), delimiter='\t'))[1:]
        cpu.mem_write(STF, timeline)
        cpu.mem_write(STF_OBJECT, bytes(8))
        for slot in range(len(rows)):
            call(0x33df84, EVENTS + slot * EVENT_SIZE)
        call(0x33e1f4, STF_OBJECT, STF, len(timeline))
        pointer, count = struct.unpack('<II', cpu.mem_read(STF_OBJECT, 8))
        assert pointer == EVENTS and count == len(rows), (index, pointer, count, len(rows))
        events = [struct.unpack('<13i', cpu.mem_read(pointer + slot * EVENT_SIZE, EVENT_SIZE)) for slot in range(count)]
        assert [(e[5], e[4]) for e in events] == [tuple(map(int, row[:2])) for row in rows], index
        assert events[0][:4] == tuple(map(int, rows[0][2:6])), index
        assert all(e[:4] == events[0][:4] and e[6:10] == events[0][6:10] for e in events), index
        print(f'video_{index:02}: native STF parsed {count} events', flush=True)
