#!/usr/bin/env python3
"""Append-and-patch PSP ISO9660 builder (16-sector aligned, zero untouched LBA shift, full readback verification).
Adapted from verified PSP ISO patching pattern (reference: E:\\Codex\\work\\ima-v35\\tools\\iso_build.py).
"""
import hashlib
import re
import shutil
import struct
import sys
import time
from pathlib import Path

SECTOR = 2048
ALIGN_SECTORS = 16  # 32 KiB PSP UMD standard alignment


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ceil_align(n: int, align: int) -> int:
    return (n + align - 1) // align * align


def collect_iso_files(stream) -> tuple[list[tuple[int, bytes]], dict[str, list[dict]]]:
    """Read all PVD/SVD descriptors and walk directory records -> {lower_path: [rec_info, ...]}."""
    def read(off, sz):
        stream.seek(off)
        d = stream.read(sz)
        assert len(d) == sz, f"Short read at {off:#x}"
        return d

    descriptors = []
    for sec in range(16, 32):
        vd = read(sec * SECTOR, SECTOR)
        assert vd[1:6] == b"CD001", f"Bad VD magic at sector {sec}"
        if vd[0] == 255:
            break
        if vd[0] in (1, 2):
            descriptors.append((sec, vd))
    assert descriptors, "No ISO9660 volume descriptors found"

    files_map: dict[str, list[dict]] = {}

    def walk(ext: int, size: int, joliet: bool, prefix: str, seen_dirs: set[int]):
        assert ext not in seen_dirs
        seen_dirs = seen_dirs | {ext}
        n_secs = (size + SECTOR - 1) // SECTOR
        for s in range(n_secs):
            sec_off = (ext + s) * SECTOR
            data = read(sec_off, SECTOR)
            p = 0
            while p < SECTOR and data[p] != 0:
                rlen = data[p]
                assert rlen >= 34 and p + rlen <= SECTOR, f"Corrupt dir rec at {sec_off + p:#x}"
                rec = data[p : p + rlen]
                nlen = rec[32]
                raw_name = rec[33 : 33 + nlen]
                if raw_name not in (b"\x00", b"\x01"):
                    name = raw_name.decode("utf-16-be" if joliet else "ascii").split(";")[0]
                    child = f"{prefix}/{name}".lstrip("/")
                    lba_le, lba_be = struct.unpack_from("<I", rec, 2)[0], struct.unpack_from(">I", rec, 6)[0]
                    sz_le, sz_be = struct.unpack_from("<I", rec, 10)[0], struct.unpack_from(">I", rec, 14)[0]
                    assert lba_le == lba_be and sz_le == sz_be, f"Endian mismatch for {child}"
                    if rec[25] & 2:
                        walk(lba_le, sz_le, joliet, child, seen_dirs)
                    else:
                        files_map.setdefault(child.lower(), []).append(
                            dict(
                                path=child,
                                rec_fields_off=sec_off + p + 2,
                                lba=lba_le,
                                size=sz_le,
                                joliet=joliet,
                            )
                        )
                p += rlen

    for sec, vd in descriptors:
        root_lba = struct.unpack_from("<I", vd, 158)[0]
        root_sz = struct.unpack_from("<I", vd, 166)[0]
        walk(root_lba, root_sz, vd[0] == 2, "", set())

    return descriptors, files_map


def add_carbon_video_records(stream, descriptors, files_map, additions):
    prefix = 'psp_game/usrdir/video/'
    assert len(descriptors) == 1 and descriptors[0][1][0] == 1, 'Expected Carbon single-volume PVD'
    offsets = [r['rec_fields_off'] - 2 for key, records in files_map.items()
               if key.startswith(prefix) for r in records]
    assert offsets and len({o // SECTOR for o in offsets}) == 1, 'Expected a one-sector video directory'
    base = (offsets[0] // SECTOR) * SECTOR
    stream.seek(base)
    sector = stream.read(SECTOR)
    records = []
    cursor = 0
    while sector[cursor]:
        length = sector[cursor]
        records.append(sector[cursor:cursor + length])
        cursor += length
        assert cursor < SECTOR
    assert not any(sector[cursor:]), 'Video directory has nonzero trailing data'
    assert struct.unpack_from('<I', records[0], 2)[0] == base // SECTOR
    assert struct.unpack_from('<I', records[0], 10)[0] == SECTOR
    assert len(records) == len(offsets) + 2 and all(r[25] == 0 for r in records[2:])
    for name, item in additions.items():
        identifier = name.removeprefix(prefix)
        assert re.fullmatch(r'video_0[0-9]english\.loc', identifier), name
        # Carbon lowercases UMD paths before PPSSPP's case-sensitive ISO lookup.
        encoded = identifier.encode('ascii')
        # The game's raw ISO index also reads identifiers as NUL-terminated strings.
        length = ceil_align(34 + len(encoded), 2)
        record = bytearray(records[2][:33] + bytes(length - 33))
        record[0] = length
        record[2:18] = struct.pack('<I', item['lba']) + struct.pack('>I', item['lba']) + struct.pack('<I', item['size']) + struct.pack('>I', item['size'])
        record[32] = len(encoded)
        record[33:33 + len(encoded)] = encoded
        records.append(bytes(record))
    new = b''.join(records[:2] + sorted(records[2:], key=lambda r: r[33:33 + r[32]]))
    assert len(new) <= SECTOR, 'No room for subtitle records in the Carbon video directory'
    stream.seek(base)
    stream.write(new.ljust(SECTOR, b'\x00'))


def patch_psp_iso(base_iso: Path, patch_usrdir_root: Path, out_iso: Path, label: str = "",
                  allow_carbon_video_additions: bool = False):
    """Copy base_iso, append patched USRDIR (and optional SYSDIR) files (16-sector aligned), update ISO9660 metadata, and verify."""
    t0 = time.time()
    assert base_iso.exists(), f"Missing base ISO: {base_iso}"
    usr_root = patch_usrdir_root / "USRDIR"
    assert usr_root.exists(), f"Missing patch USRDIR: {usr_root}"

    payloads: dict[str, bytes] = {}
    for p in sorted(usr_root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(usr_root).as_posix()
            iso_key = f"psp_game/usrdir/{rel}".lower()
            payloads[iso_key] = p.read_bytes()
    sys_root = patch_usrdir_root / "SYSDIR"
    if sys_root.exists():
        for p in sorted(sys_root.rglob("*")):
            if p.is_file():
                rel = p.relative_to(sys_root).as_posix()
                iso_key = f"psp_game/sysdir/{rel}".lower()
                payloads[iso_key] = p.read_bytes()
    assert payloads, f"No patch files found under {usr_root}"

    print(f"\n=== Building {label or out_iso.name} ({len(payloads)} replaced files) ===")
    out_iso.parent.mkdir(parents=True, exist_ok=True)
    tmp_iso = out_iso.with_suffix(".iso.building")
    if tmp_iso.exists():
        tmp_iso.unlink()

    print(f"  Copying base ISO ({base_iso.stat().st_size:,} B) -> {tmp_iso.name} ...")
    shutil.copyfile(base_iso, tmp_iso)

    with tmp_iso.open("r+b") as stream:
        descriptors, files_map = collect_iso_files(stream)

        # Verify every payload path exists in original ISO!
        missing = [k for k in payloads if k not in files_map]
        assert not missing or allow_carbon_video_additions, f"Patch files not found in ISO: {missing}"

        # Snapshot untouched critical files (PARAM.SFO, and EBOOT.BIN when not explicitly patched) for post-check
        guard_keys = [
            k for k in ("psp_game/sysdir/eboot.bin", "psp_game/param.sfo")
            if k in files_map and k not in payloads
        ]
        guard_before = {}
        for gk in guard_keys:
            rec = files_map[gk][0]
            stream.seek(rec["lba"] * SECTOR)
            guard_before[gk] = (rec["lba"], rec["size"], sha256_bytes(stream.read(rec["size"])))

        # Start appending at 16-sector aligned EOF
        orig_bytes = tmp_iso.stat().st_size
        assert orig_bytes % SECTOR == 0, f"Base ISO size not multiple of 2048: {orig_bytes}"
        cur_lba = ceil_align(orig_bytes // SECTOR, ALIGN_SECTORS)
        if cur_lba * SECTOR > orig_bytes:
            stream.seek(orig_bytes)
            stream.write(b"\x00" * (cur_lba * SECTOR - orig_bytes))

        placed: dict[str, dict] = {}
        for iso_key, data in sorted(payloads.items()):
            stream.seek(cur_lba * SECTOR)
            stream.write(data)
            n_secs = (len(data) + SECTOR - 1) // SECTOR
            next_lba = ceil_align(cur_lba + n_secs, ALIGN_SECTORS)
            pad_bytes = (next_lba - cur_lba) * SECTOR - len(data)
            if pad_bytes > 0:
                stream.write(b"\x00" * pad_bytes)
            placed[iso_key] = dict(lba=cur_lba, size=len(data), sha256=sha256_bytes(data))
            orig_sz = files_map[iso_key][0]["size"] if iso_key in files_map else 0
            print(f"    + {iso_key:58s} LBA={cur_lba:7d} size={orig_sz:9,d} -> {len(data):9,d} B")
            cur_lba = next_lba

        new_vol_sectors = cur_lba
        assert new_vol_sectors * SECTOR <= 1_800_000_000, f"ISO exceeds UMD 1.8GB limit: {new_vol_sectors * SECTOR}"

        # Update volume_space_size in all PVD/SVD descriptors
        vol_bytes = struct.pack("<I", new_vol_sectors) + struct.pack(">I", new_vol_sectors)
        for sec, _ in descriptors:
            stream.seek(sec * SECTOR + 80)
            stream.write(vol_bytes)

        # Patch directory records (all descriptors — PVD & Joliet if present)
        for iso_key, item in placed.items():
            if iso_key in missing:
                continue
            fields = (
                struct.pack("<I", item["lba"])
                + struct.pack(">I", item["lba"])
                + struct.pack("<I", item["size"])
                + struct.pack(">I", item["size"])
            )
            for rec in files_map[iso_key]:
                stream.seek(rec["rec_fields_off"])
                stream.write(fields)
        if missing:
            add_carbon_video_records(stream, descriptors, files_map, {k: placed[k] for k in missing})

    # Independent readback verification on freshly reopened ISO!
    with tmp_iso.open("rb") as vf:
        descs2, fmap2 = collect_iso_files(vf)
        assert fmap2.keys() == files_map.keys() | set(missing)
        for key in files_map.keys() - payloads.keys():
            assert [(r['lba'], r['size']) for r in fmap2[key]] == [(r['lba'], r['size']) for r in files_map[key]], key
        for sec, vd in descs2:
            v_le = struct.unpack_from("<I", vd, 80)[0]
            v_be = struct.unpack_from(">I", vd, 84)[0]
            assert v_le == v_be == new_vol_sectors, f"VD sector mismatch: {v_le}/{v_be} vs {new_vol_sectors}"
        for iso_key, item in placed.items():
            for rec in fmap2[iso_key]:
                assert rec["lba"] == item["lba"] and rec["size"] == item["size"], f"Dir rec mismatch for {iso_key}"
                vf.seek(rec["lba"] * SECTOR)
                got = vf.read(rec["size"])
                assert sha256_bytes(got) == item["sha256"], f"Readback SHA mismatch for {iso_key}"
        for gk, (olba, osz, osha) in guard_before.items():
            rec = fmap2[gk][0]
            assert rec["lba"] == olba and rec["size"] == osz, f"Guard file moved: {gk}"
            vf.seek(rec["lba"] * SECTOR)
            assert sha256_bytes(vf.read(rec["size"])) == osha, f"Guard file modified: {gk}"

    if out_iso.exists():
        out_iso.unlink()
    tmp_iso.rename(out_iso)
    final_sz = out_iso.stat().st_size
    print(f"  [OK] Built & verified {out_iso} ({final_sz:,} B, +{final_sz - base_iso.stat().st_size:,} B, {time.time()-t0:.1f}s)")
    return out_iso


if __name__ == "__main__":
    base = Path(r"E:\deepseek-harness\nfs_psp_feasibility")
    iso_src = Path(r"E:\汉化工程\极品飞车系列")
    iso_out = base / "deliver" / "汉化镜像"

    patch_psp_iso(
        iso_src / "Need for Speed - Most Wanted - 5-1-0 (Asia).iso",
        base / "deliver/补丁资产/MW510",
        iso_out / "NFS_Most_Wanted_5-1-0_Asia_CHS.iso",
        label="MW510 Asia CHS",
    )
    patch_psp_iso(
        iso_src / "Need for Speed - Carbon - Own the City (Asia).iso",
        base / "deliver/补丁资产/CarbonOTC",
        iso_out / "NFS_Carbon_Own_the_City_Asia_CHS.iso",
        label="CarbonOTC Asia CHS",
    )
