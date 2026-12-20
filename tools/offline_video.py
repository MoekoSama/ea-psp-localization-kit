"""Append subtitle assets and relocate the ISO9660 video directory."""
import re
import struct
from pathlib import Path

from build_psp_iso import SECTOR, ceil_align, collect_iso_files


def both32(value):
    return struct.pack("<I", value) + struct.pack(">I", value)


def read_at(stream, offset, length):
    stream.seek(offset)
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Short ISO read")
    return data


def records(data):
    result = []
    for start in range(0, len(data), SECTOR):
        pos = start
        end = start + SECTOR
        while pos < end and data[pos]:
            length = data[pos]
            if length < 34 or pos + length > end:
                raise ValueError("Invalid directory record")
            result.append((pos, bytearray(data[pos:pos + length])))
            pos += length
    return result


def name(record):
    return bytes(record[33:33 + record[32]])


def extent(record):
    return struct.unpack_from("<I", record, 2)[0], struct.unpack_from("<I", record, 10)[0]


def find_directory(stream, descriptor):
    root = descriptor[156:190]
    lba, size = extent(root)
    for part in (b"psp_game", b"usrdir"):
        entries = records(read_at(stream, lba * SECTOR, size))
        matches = [(pos, rec) for pos, rec in entries if name(rec).lower() == part]
        if len(matches) != 1 or not matches[0][1][25] & 2:
            raise ValueError(f"Missing directory {part!r}")
        lba, size = extent(matches[0][1])
    matches = [(pos, rec) for pos, rec in records(read_at(stream, lba * SECTOR, size))
               if name(rec).lower() == b"video"]
    if len(matches) != 1 or not matches[0][1][25] & 2:
        raise ValueError("Missing video directory")
    pos, rec = matches[0]
    return lba * SECTOR + pos, *extent(rec)


def renamed(template, identifier):
    old_end = 33 + template[32] + (template[32] % 2 == 0)
    system_use = template[old_end:]
    new_end = 33 + len(identifier) + (len(identifier) % 2 == 0)
    result = bytearray(template[:33]) + bytearray(new_end - 33) + system_use
    if len(result) > 255:
        raise ValueError("Directory record too long")
    result[0] = len(result)
    result[32] = len(identifier)
    result[33:33 + len(identifier)] = identifier
    return result


def pack_directory(entries):
    output = bytearray()
    for rec in entries:
        remaining = SECTOR - len(output) % SECTOR
        if len(rec) > remaining:
            output.extend(bytes(remaining))
        output.extend(rec)
    output.extend(bytes((-len(output)) % SECTOR))
    return output


def add_video(iso: Path, folder: Path):
    """Modify a candidate ISO in place. Caller must supply a disposable candidate."""
    payloads = {}
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        if not re.fullmatch(r"video_\d{2}(?:\.stf|(?:english|eng_us)\.loc)", path.name, re.I):
            raise ValueError(f"Unexpected video asset {path.name}")
        key = path.name.lower().encode("ascii")
        if key in payloads:
            raise ValueError("Duplicate asset")
        payloads[key] = path.read_bytes()
    if not payloads:
        raise ValueError("No video assets")
    with iso.open("r+b") as stream:
        descriptors, before = collect_iso_files(stream)
        if len(descriptors) != 1 or descriptors[0][1][0] != 1:
            raise ValueError("Expected single PVD")
        sec, pvd = descriptors[0]
        parent_record, old_lba, old_size = find_directory(stream, pvd)
        entries = [rec for _, rec in records(read_at(stream, old_lba * SECTOR, old_size))]
        if len(entries) < 3 or name(entries[0]) != b"\x00" or name(entries[1]) != b"\x01":
            raise ValueError("Invalid video directory")
        if extent(entries[0]) != (old_lba, old_size):
            raise ValueError("Invalid self record")
        existing = {name(rec).lower(): rec for rec in entries[2:]}
        if len(existing) != len(entries) - 2 or any(rec[25] & 2 for rec in entries[2:]):
            raise ValueError("Unexpected video directory contents")
        stream.seek(0, 2)
        length = stream.tell()
        if length % SECTOR:
            raise ValueError("Unaligned ISO length")
        cursor = ceil_align(length // SECTOR, 16)
        placed = {}
        for key, payload in payloads.items():
            placed[key] = (cursor, len(payload))
            cursor = ceil_align(cursor + (len(payload) + SECTOR - 1) // SECTOR, 16)
        new_lba = cursor
        for key, (lba, size) in placed.items():
            rec = existing.get(key)
            if rec is None:
                rec = renamed(entries[2], key)
                existing[key] = rec
            rec[2:18] = both32(lba) + both32(size)
        ordered = [entries[0], entries[1]] + [existing[k] for k in sorted(existing)]
        directory = pack_directory(ordered)
        ordered[0][2:18] = both32(new_lba) + both32(len(directory))
        directory = pack_directory(ordered)
        end_lba = ceil_align(new_lba + len(directory) // SECTOR, 16)
        # Update each path table's video entry, preserving its byte order.
        table_size = struct.unpack_from("<I", pvd, 132)[0]
        patches = []
        for offset, endian in ((140, "<"), (144, "<"), (148, ">"), (152, ">")):
            lba = struct.unpack_from(endian + "I", pvd, offset)[0]
            if not lba:
                continue
            table = read_at(stream, lba * SECTOR, table_size)
            pos = 0
            hits = []
            while pos < len(table):
                n = table[pos]
                if not n or pos + 8 + n > len(table):
                    raise ValueError("Invalid path table")
                if struct.unpack_from(endian + "I", table, pos + 2)[0] == old_lba and table[pos + 8:pos + 8 + n].lower() == b"video":
                    hits.append(pos + 2)
                pos += 8 + n + (n % 2)
            if len(hits) != 1:
                raise ValueError("Video path table entry not unique")
            patches.append((lba * SECTOR + hits[0], struct.pack(endian + "I", new_lba)))
        if len(patches) < 2:
            raise ValueError("Missing mandatory path tables")
        for key, (lba, _) in placed.items():
            stream.seek(lba * SECTOR)
            stream.write(payloads[key])
        stream.seek(new_lba * SECTOR)
        stream.write(directory)
        stream.truncate(end_lba * SECTOR)
        for offset, value in patches:
            stream.seek(offset)
            stream.write(value)
        stream.seek(parent_record + 2)
        stream.write(both32(new_lba) + both32(len(directory)))
        stream.seek(sec * SECTOR + 80)
        stream.write(both32(end_lba))
        stream.flush()
        _, after = collect_iso_files(stream)
        prefix = "psp_game/usrdir/video/"
        expected = {prefix + key.decode("ascii") for key in placed}
        if set(after) != set(before) | expected:
            raise ValueError("ISO member set mismatch")
        for key in set(before) - expected:
            if [(r["lba"], r["size"]) for r in before[key]] != [(r["lba"], r["size"]) for r in after[key]]:
                raise ValueError(f"Unexpected member change {key}")
        for key, (lba, size) in placed.items():
            path = prefix + key.decode("ascii")
            if len(after[path]) != 1 or extent_from_map(after[path][0]) != (lba, size):
                raise ValueError(f"Invalid member extent {path}")
            if read_at(stream, lba * SECTOR, size) != payloads[key]:
                raise ValueError(f"Payload readback mismatch {path}")


def extent_from_map(record):
    return record["lba"], record["size"]
