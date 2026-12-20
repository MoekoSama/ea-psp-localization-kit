#!/usr/bin/env python3
"""RefPack (0x10FB) decompressor and fast LZ77 compressor per refpack-rs spec.

Commands:
  Short  2B `0PPL-LLBB:PPPP-PPPP` len 3-10, pos 1-1024, lit 0-3
  Medium 3B `10LL-LLLL:BBPP-PPPP:PPPP-PPPP` len 4-67, pos 1-16384, lit 0-3
  Long   4B `110P-LLBB:PPPP-PPPP:PPPP-PPPP:LLLL-LLLL` len 5-1028, pos 1-131072, lit 0-3
  Literal 1B `111B-BBBB` len = (b&0x1F)*4+4 (4..112)
  Stop    1B `1111-11BB` + (b&3) trailing literal bytes
Pointer commands carry BB literal bytes (after operands, before the copy).
Copies are byte-wise RLE (overlap allowed).
Header: flags byte (bit0 set: +3 skipped bytes), 0xFB, 24-bit BE uncompressed size.
"""
import struct


def decompress(data):
    flags = data[0]
    assert data[1] == 0xFB, data[:2].hex()
    pos = 2 + (3 if flags & 0x01 else 0)
    size = int.from_bytes(data[pos:pos + 3], 'big')
    pos += 3
    out = bytearray()
    while True:
        b = data[pos]
        pos += 1
        if b >= 0xFC:                                   # stop (+0-3 literals)
            out += data[pos:pos + (b & 0x03)]
            break
        elif b >= 0xE0:                                 # literal
            n = ((b & 0x1F) << 2) + 4
            out += data[pos:pos + n]
            pos += n
        elif b >= 0xC0:                                 # long
            lit = b & 0x03
            p = ((b & 0x10) << 12) | (data[pos] << 8) | data[pos + 1]
            pos += 2
            l = (((b & 0x0C) << 6) | data[pos]) + 5
            pos += 1
            out += data[pos:pos + lit]
            pos += lit
            src = len(out) - p - 1
            for i in range(l):
                out.append(out[src + i])
        elif b >= 0x80:                                 # medium
            l = (b & 0x3F) + 4
            b1 = data[pos]
            b2 = data[pos + 1]
            pos += 2
            lit = b1 >> 6
            p = ((b1 & 0x3F) << 8) | b2
            out += data[pos:pos + lit]
            pos += lit
            src = len(out) - p - 1
            for i in range(l):
                out.append(out[src + i])
        else:                                           # short
            lit = b & 0x03
            l = ((b >> 2) & 0x07) + 3
            p = ((b & 0x60) << 3) | data[pos]
            pos += 1
            out += data[pos:pos + lit]
            pos += lit
            src = len(out) - p - 1
            for i in range(l):
                out.append(out[src + i])
    if size and len(out) != size:
        raise ValueError(f'size mismatch: {len(out)} != {size}')
    return bytes(out)


def _emit_literals(out: bytearray, data: bytes, start: int, end: int) -> int:
    """Emit full 4-byte-multiple literal blocks from data[start:end]; returns remaining start."""
    pos = start
    while end - pos >= 4:
        n = min(112, ((end - pos) >> 2) << 2)
        out.append(0xE0 | ((n - 4) >> 2))
        out += data[pos:pos + n]
        pos += n
    return pos


def compress(data: bytes, *, depth: int = 16) -> bytes:
    """Fast hash-table LZ77 RefPack (0x10FB) compressor, exact round-trip safe."""
    n = len(data)
    if n >= (1 << 24):
        raise ValueError(f'RefPack input exceeds 16 MiB limit: {n}')
    out = bytearray(b'\x10\xfb' + n.to_bytes(3, 'big'))
    if n == 0:
        out.append(0xFC)
        return bytes(out)

    # Map 3-byte prefix -> recent offsets list (bounded chain for speed)
    chains: dict[bytes, list[int]] = {}
    lit_start = 0
    i = 0
    max_chain = depth

    while i < n:
        best_len = 0
        best_dist = 0
        if i + 3 <= n:
            key = data[i:i + 3]
            cands = chains.get(key)
            if cands:
                # Search from most recent match for smaller distance (shorter opcode)
                for src in reversed(cands):
                    dist = i - src
                    if dist > 131072 or dist <= 0:
                        continue
                    # Fast prefix extension (supports RLE overlap when dist < match_len)
                    max_l = min(1028, n - i)
                    ml = 3
                    if dist >= max_l:
                        # Quick upper slice check
                        while ml < max_l and data[src + ml] == data[i + ml]:
                            ml += 1
                    else:
                        # Overlap-safe bytewise extension
                        while ml < max_l and data[i + ml - dist] == data[i + ml]:
                            ml += 1
                    if ml > best_len or (ml == best_len and dist < best_dist):
                        best_len = ml
                        best_dist = dist
                        if best_len == 1028 and best_dist <= 1024:
                            break
                cands.append(i)
                if len(cands) > max_chain:
                    del cands[0]
            else:
                chains[key] = [i]

        # Decide whether match is worthwhile (min 3 for short, 4 for medium, 5 for long)
        use_match = False
        if best_len >= 3:
            p = best_dist - 1
            if best_len <= 10 and p < 1024:
                use_match = True
            elif 4 <= best_len <= 67 and p < 16384:
                use_match = True
            elif 5 <= best_len <= 1028 and p < 131072:
                use_match = True

        if not use_match:
            i += 1
            continue

        # Flush pending literals up to <= 3 carried by the pointer command
        lit_rem = i - lit_start
        if lit_rem > 3:
            lit_start = _emit_literals(out, data, lit_start, i)
            lit_rem = i - lit_start
            if lit_rem > 3:
                # Never happens because (i - lit_start) % 4 <= 3
                raise AssertionError('literal align error')

        p = best_dist - 1
        if 3 <= best_len <= 10 and p < 1024:
            b0 = ((p >> 8) << 5) | ((best_len - 3) << 2) | lit_rem
            out.append(b0)
            out.append(p & 0xFF)
        elif 4 <= best_len <= 67 and p < 16384:
            out.append(0x80 | (best_len - 4))
            out.append((lit_rem << 6) | (p >> 8))
            out.append(p & 0xFF)
        else:
            lval = best_len - 5
            b0 = 0xC0 | ((p >> 16) << 4) | ((lval >> 8) << 2) | lit_rem
            out.append(b0)
            out.append((p >> 8) & 0xFF)
            out.append(p & 0xFF)
            out.append(lval & 0xFF)

        if lit_rem:
            out += data[lit_start:i]

        # Populate hash chain lightly for skipped positions so future matches stay strong
        end_pos = i + best_len
        step = 1 if best_len <= 32 or depth > 16 else 4
        for j in range(i + 1, min(end_pos, n - 2), step):
            k2 = data[j:j + 3]
            c2 = chains.get(k2)
            if c2 is None:
                chains[k2] = [j]
            else:
                c2.append(j)
                if len(c2) > max_chain:
                    del c2[0]

        i = end_pos
        lit_start = i

    # Flush tail literals and emit Stop opcode
    lit_start = _emit_literals(out, data, lit_start, n)
    rem = n - lit_start
    out.append(0xFC | rem)
    out += data[lit_start:n]
    return bytes(out)


def recompress(data: bytes) -> bytes:
    """Compress with round-trip verification."""
    c = compress(data)
    if decompress(c) != data:
        raise AssertionError('RefPack compress round-trip mismatch')
    return c
