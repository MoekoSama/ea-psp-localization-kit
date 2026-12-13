#!/usr/bin/env python3
"""EA BIGF/VIV archive parser & builder (LE total size, BE count/hdr, off+size per entry)."""
import os
import struct
import sys
import zlib


def parse_big_bytes(data: bytes):
    if data[:4] != b'BIGF':
        return None
    total = struct.unpack_from('<I', data, 4)[0]
    nfiles, hdr = struct.unpack_from('>II', data, 8)
    if hdr > len(data) or hdr < 16 or nfiles == 0 or nfiles > 100000:
        return None

    def try_entry(q):
        if q + 8 > hdr:
            return None
        off, size = struct.unpack_from('>II', data, q)
        if not (hdr <= off < len(data) and 0 < size and off + size <= len(data)):
            return None
        e = data.find(b'\x00', q + 8)
        if e < 0 or not (2 <= e - (q + 8) <= 80):
            return None
        name = data[q + 8:e]
        try:
            name = name.decode('ascii')
        except Exception:
            return None
        if not all(32 < ord(c) < 127 for c in name):
            return None
        return (name, off, size, e + 1)

    entries = []
    q = 16
    last_end = 16
    while len(entries) < nfiles and q < hdr:
        found = None
        for dq in range(0, 12):
            r = try_entry(q + dq)
            if r and (len(entries) + 1 >= nfiles or try_entry(r[3])):
                found = r
                break
        if not found:
            break
        name, off, size, nxt = found
        entries.append((name, off, size))
        last_end = nxt
        q = nxt
    return data, entries, data[last_end:hdr]


def parse_big(path: str):
    data = open(path, 'rb').read()
    r = parse_big_bytes(data)
    if r is None:
        return None
    return r[0], r[1]


def extract_big(path: str, outdir: str):
    data, entries = parse_big(path)
    os.makedirs(outdir, exist_ok=True)
    for name, off, size in entries:
        dst = os.path.join(outdir, name.replace('\\', os.sep))
        parent = os.path.dirname(dst)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(dst, 'wb') as w:
            w.write(data[off:off + size])
    return entries


def extract_auto(path: str, outdir: str):
    """BIGF archive, or u32 uncompressed-size + zlib stream (MW bundles)."""
    data = open(path, 'rb').read()
    if data[:4] == b'BIGF':
        return ('big', extract_big(path, outdir))
    if len(data) > 6 and data[4:6] == b'\x78\xda':
        usize = struct.unpack_from('<I', data, 0)[0]
        raw = zlib.decompress(data[4:])
        assert len(raw) == usize, f"{path}: usize {usize} != {len(raw)}"
        inner = os.path.join(outdir, '_zlib_payload.bin')
        os.makedirs(outdir, exist_ok=True)
        with open(inner, 'wb') as w:
            w.write(raw)
        return ('zlib', [('payload', 0, len(raw))])
    raise ValueError(f"{path}: unknown format {data[:4]!r}")


def build_big(entries: list[tuple[str, bytes]], hdr_tail: bytes = b'L234\x00\x00\x00\x00', align: int = 16) -> bytes:
    """Build an EA BIGF archive from [(name, payload_bytes), ...] matching original layout."""
    n = len(entries)
    dir_size = 16 + sum(8 + len(name.encode('ascii')) + 1 for name, _ in entries) + len(hdr_tail)
    data_start = (dir_size + align - 1) // align * align

    offsets = []
    cur = data_start
    for _, payload in entries:
        offsets.append(cur)
        cur = ((cur + len(payload)) + align - 1) // align * align

    total_len = cur
    out = bytearray(total_len)
    out[0:4] = b'BIGF'
    struct.pack_into('<I', out, 4, total_len)
    struct.pack_into('>II', out, 8, n, dir_size)

    pos = 16
    for (name, payload), off in zip(entries, offsets):
        struct.pack_into('>II', out, pos, off, len(payload))
        pos += 8
        nb = name.encode('ascii') + b'\x00'
        out[pos:pos + len(nb)] = nb
        pos += len(nb)
        out[off:off + len(payload)] = payload

    out[pos:pos + len(hdr_tail)] = hdr_tail
    return bytes(out)


def repack_big_bytes(orig_big_bytes: bytes, replacements: dict[str, bytes], align: int = 16) -> bytes:
    """Rebuild a BIGF archive replacing specified entries (exact or case-insensitive name match)."""
    parsed = parse_big_bytes(orig_big_bytes)
    assert parsed is not None, 'Invalid BIGF input'
    data, entries, hdr_tail = parsed
    rep_lower = {k.lower(): v for k, v in replacements.items()}
    new_entries = []
    for name, off, size in entries:
        key = name.lower()
        payload = rep_lower.get(key, data[off:off + size])
        new_entries.append((name, payload))
    if not hdr_tail:
        hdr_tail = b'L234\x00\x00\x00\x00'
    return build_big(new_entries, hdr_tail=hdr_tail, align=align)


def repack_zlib_bundle(orig_bundle_bytes: bytes, replacements: dict[str, bytes], align: int = 16) -> bytes:
    """Rebuild a zlib-wrapped BIGF bundle (e.g. bootbundle.viv, be_to_febundle.viv)."""
    assert len(orig_bundle_bytes) > 6 and orig_bundle_bytes[4:6] == b'\x78\xda'
    usize = struct.unpack_from('<I', orig_bundle_bytes, 0)[0]
    raw = zlib.decompress(orig_bundle_bytes[4:])
    assert len(raw) == usize
    new_raw = repack_big_bytes(raw, replacements, align=align)
    return struct.pack('<I', len(new_raw)) + zlib.compress(new_raw, 9)


if __name__ == '__main__':
    for path in sys.argv[1:]:
        r = parse_big(path)
        if not r:
            print(f"{path}: not parseable BIGF")
            continue
        data, entries = r
        print(f"=== {path} ({len(data):,} bytes, {len(entries)}/{struct.unpack_from('>I', data, 8)[0]} entries)")
        for name, off, size in entries[:30]:
            print(f"  {name:40s} off={off:8d} size={size:8d}")
        if len(entries) > 30:
            print(f"  ... +{len(entries)-30} more")
