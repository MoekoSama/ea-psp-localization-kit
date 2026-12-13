#!/usr/bin/env python3
"""Extract 100% of localization text from all 4 Need for Speed PSP ISOs,
audit all bundle/cache duplicates, and roundtrip-verify every text container.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(r"E:\汉化工程\ea-psp-localization-kit")
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import big_parse
import refpack
import shift_codec

SECTOR = 2048
OUT_DIR = ROOT / "deliver" / "text"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Control token regex covering EA LOC & Shift placeholders:
# newlines, #B, ^1, %1%%, printf specifiers (%s/%d/%D/%%), positional (%1), {0}, <0>, <game title>, PSP button glyphs
CONTROL_RE = re.compile(
    r"(?:\r\n|\n|#[A-Za-z0-9_]+|\^[0-9A-Za-z]|%\d+%%|%%|%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?[hlL]*[diuoxXfFeEgGcspDUO]|%\d+|\{[^{}]+\}|<[0-9]+>|<[A-Za-z][A-Za-z0-9 _-]*>|[·¸¹º»¼½¾∞])"
)


def extract_controls(text: str) -> list[str]:
    return CONTROL_RE.findall(text)


def verify_control_regex() -> None:
    """Built-in regression check for edge-case control/placeholder tokens."""
    cases = [
        ("You have <0> chances left", ["<0>"]),
        ("%D GATES", ["%D"]),
        ("%D LAPS", ["%D"]),
        ("Play <game title> now", ["<game title>"]),
        ("Progress: %1%%", ["%1%%"]),
        ("Line1\r\n#B %s %2", ["\r\n", "#B", "%s", "%2"]),
        ("<îÎ>", []),  # keyboard glyph row, not a placeholder tag
    ]
    for sample, expected in cases:
        got = extract_controls(sample)
        assert got == expected, f"CONTROL_RE regression failed on {sample!r}: got {got!r}, expected {expected!r}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# ISO9660 reader
# ---------------------------------------------------------------------------

def read_iso_index(iso_path: Path) -> tuple[dict, dict[str, tuple[str, int, int]]]:
    with iso_path.open("rb") as f:
        f.seek(16 * SECTOR)
        pvd = f.read(SECTOR)
        assert pvd[1:6] == b"CD001"
        root = pvd[156:190]
        r_lba = struct.unpack_from("<I", root, 2)[0]
        r_sz = struct.unpack_from("<I", root, 10)[0]

        def read_dir(lba: int, sz: int):
            f.seek(lba * SECTOR)
            data = f.read(sz)
            out, i = [], 0
            while i < len(data):
                rlen = data[i]
                if rlen == 0:
                    i = ((i // SECTOR) + 1) * SECTOR
                    continue
                ext = struct.unpack_from("<I", data, i + 2)[0]
                fsz = struct.unpack_from("<I", data, i + 10)[0]
                flags = data[i + 25]
                nlen = data[i + 32]
                name = data[i + 33 : i + 33 + nlen].decode("ascii", "replace").split(";", 1)[0]
                out.append((name, ext, fsz, flags))
                i += rlen
            return out

        fmap: dict[str, tuple[str, int, int]] = {}

        def walk(lba: int, sz: int, prefix: str):
            for name, ext, fsz, flags in read_dir(lba, sz):
                if name in (".", "..", "\x00", "\x01") or (len(name) == 1 and name[0] in ("\x00", "\x01")):
                    continue
                p = prefix + name
                if flags & 0x02:
                    walk(ext, fsz, p + "/")
                else:
                    fmap[p.lower()] = (p, ext, fsz)

        walk(r_lba, r_sz, "")

        # Parse PARAM.SFO
        sfo = {}
        if "psp_game/param.sfo" in fmap:
            _, lba, sz = fmap["psp_game/param.sfo"]
            f.seek(lba * SECTOR)
            d = f.read(sz)
            if d[:4] == b"\x00PSF":
                _, ks, ds, cnt = struct.unpack_from("<IIII", d, 4)
                for idx in range(cnt):
                    ko, vt, vl, ml, vo = struct.unpack_from("<HHIII", d, 20 + idx * 16)
                    ke = d.index(b"\x00", ks + ko)
                    k = d[ks + ko : ke].decode("utf-8", "replace")
                    v = d[ds + vo : ds + vo + vl]
                    if vt == 0x0204:
                        sfo[k] = v.rstrip(b"\x00").decode("utf-8", "replace")
                    elif vt == 0x0404 and len(v) >= 4:
                        sfo[k] = struct.unpack("<I", v)[0]
        return sfo, fmap


def read_iso_file(f, fmap: dict, path_lower: str) -> bytes:
    _, lba, sz = fmap[path_lower]
    f.seek(lba * SECTOR)
    return f.read(sz)


# ---------------------------------------------------------------------------
# EA LOCH / LOCL + string.idx codec with roundtrip verification
# ---------------------------------------------------------------------------

def parse_ea_loc(data: bytes) -> dict:
    assert data[:4] == b"LOCH", f"Not LOCH: {data[:4]!r}"
    loch = data[:20]
    off = 20
    while off + 8 <= len(data):
        magic = data[off : off + 4]
        sz = struct.unpack_from("<I", data, off + 4)[0]
        if magic == b"LOCL":
            break
        off += 8 + sz
    assert data[off : off + 4] == b"LOCL", "Missing LOCL chunk"
    locl_size = struct.unpack_from("<I", data, off + 4)[0]
    assert off + locl_size == len(data), f"LOCL size mismatch: {off + locl_size} vs {len(data)}"
    lang_id, count = struct.unpack_from("<II", data, off + 8)
    offsets = struct.unpack_from(f"<{count}I", data, off + 16)
    rows = []
    for i in range(count):
        end = off + offsets[i + 1] if i + 1 < count else off + locl_size
        raw = data[off + offsets[i] : end]
        rows.append(raw.decode("utf-16-le", errors="replace").split("\x00", 1)[0])
    return {
        "loch": loch,
        "prefix": data[:off],
        "lang_id": lang_id,
        "count": count,
        "rows": rows,
    }


def build_ea_loc(parsed: dict, rows: list[str] | None = None) -> bytes:
    use_rows = parsed["rows"] if rows is None else rows
    count = len(use_rows)
    header_len = 16 + count * 4
    offsets = []
    pool = bytearray()
    for s in use_rows:
        offsets.append(header_len + len(pool))
        pool += s.encode("utf-16-le") + b"\x00\x00"
        while len(pool) % 4 != 0:
            pool += b"\x00"
    locl_size = header_len + len(pool)
    locl = bytearray()
    locl += b"LOCL"
    locl += struct.pack("<III", locl_size, parsed["lang_id"], count)
    locl += struct.pack(f"<{count}I", *offsets)
    locl += pool
    out = bytearray(parsed["prefix"]) + locl
    # Update total size in LOCH if present? Note upstream build_loc.py keeps LOCH 20B verbatim!
    return bytes(out)


def parse_ea_idx(data: bytes) -> dict:
    magic, count = struct.unpack_from("<II", data, 0)
    pairs = [struct.unpack_from("<II", data, 8 + i * 8) for i in range(count)]
    return {"magic": f"{magic:08X}", "entries": count, "pairs": pairs}


def unwrap_ea(data: bytes) -> tuple[bytes, list[str]]:
    layers = []
    cur = data
    while True:
        if len(cur) >= 6 and cur[4] == 0x78 and cur[5] in (0x01, 0x5E, 0x9C, 0xDA):
            exp = struct.unpack_from("<I", cur, 0)[0]
            if 0 < exp < 100_000_000:
                try:
                    dec = zlib.decompress(cur[4:])
                    if len(dec) == exp:
                        layers.append("zlib")
                        cur = dec
                        continue
                except Exception:
                    pass
        if len(cur) >= 5 and (cur[0] & 0x3E) == 0x10 and cur[1] == 0xFB:
            try:
                dec = refpack.decompress(cur)
                layers.append("refpack")
                cur = dec
                continue
            except Exception:
                pass
        break
    return cur, layers


def parse_big_mem(data: bytes) -> dict[str, bytes]:
    assert data[:4] == b"BIGF"
    count, _ = struct.unpack_from(">II", data, 8)
    off = 16
    out = {}
    for _ in range(count):
        eoff, esz = struct.unpack_from(">II", data, off)
        off += 8
        nul = data.index(b"\x00", off)
        name = data[off:nul].decode("ascii", "replace")
        off = nul + 1
        out[name] = data[eoff : eoff + esz]
    return out


# ---------------------------------------------------------------------------
# EA Canada extraction
# ---------------------------------------------------------------------------

LANG_CODE_MAP = {
    "english.loc": "en",
    "eng_us.loc": "en",
    "eng_gb.loc": "en_gb",
    "french.loc": "fr",
    "fre_fr.loc": "fr",
    "german.loc": "de",
    "ger_de.loc": "de",
    "italian.loc": "it",
    "ita_it.loc": "it",
    "spanish.loc": "es",
    "spa_es.loc": "es",
    "spa_mx.loc": "es_mx",
    "dutch.loc": "nl",
    "dut_nl.loc": "nl",
    "portuguese.loc": "pt",
    "por_pt.loc": "pt",
    "czech.loc": "cs",
    "cze_cz.loc": "cs",
    "hungarian.loc": "hu",
    "hun_hu.loc": "hu",
    "polish.loc": "pl",
    "pol_pl.loc": "pl",
    "russian.loc": "ru",
    "rus_ru.loc": "ru",
    "japanese.loc": "ja",
    "jpn_jp.loc": "ja",
    "korean.loc": "ko",
    "kor_kr.loc": "ko",
    "cht_cn.loc": "zh_tw",
}


def write_tsv(path: Path, lang_codes: list[str], strings: list[dict]):
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["stable_id", "index", "hash", *lang_codes, "zh", "controls"])
        for row in strings:
            ctrl_escaped = " ".join(esc(c) for c in row["controls"])
            w.writerow([
                row["stable_id"],
                row["index"],
                row.get("hash", ""),
                *[esc(row.get(c, "")) for c in lang_codes],
                esc(row.get("zh", "")),
                ctrl_escaped,
            ])


def load_existing_zh(json_path: Path, preserve_zh: bool) -> dict[tuple[str, str], str]:
    """Load existing non-empty zh translations keyed by (stable_id, en_source_text) so re-extraction never wipes work."""
    if not preserve_zh or not json_path.exists():
        return {}
    try:
        old = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    saved: dict[tuple[str, str], str] = {}
    for t in old.get("tables", []):
        langs = t.get("languages", [])
        en_key = "en_us" if "en_us" in langs else ("en" if "en" in langs else (langs[0] if langs else ""))
        for r in t.get("strings", []):
            zh = r.get("zh", "")
            if zh:
                saved[(r["stable_id"], r.get(en_key, ""))] = zh
    return saved


def extract_ea_game(
    slug: str,
    iso_name: str,
    table_specs: list[tuple[str, str, list[str]]],
    bundle_checks: list[tuple[str, str, str]],
    preserve_zh: bool = True,
) -> dict:
    iso_path = ROOT / iso_name
    sfo, fmap = read_iso_index(iso_path)
    iso_sha = sha256_file(iso_path)
    json_path = OUT_DIR / f"{slug}_text.json"
    saved_zh = load_existing_zh(json_path, preserve_zh)
    tables_out = []
    roundtrip_ok = 0
    roundtrip_total = 0
    total_strings = 0
    total_nonempty_en = 0
    dup_audit = []

    with iso_path.open("rb") as f:
        for tname, subdir, extra_containers in table_specs:
            prefix = f"psp_game/usrdir/{subdir}/".lower()
            loc_paths = sorted(
                p for p in fmap
                if p.startswith(prefix) and "/" not in p[len(prefix):] and p.endswith(".loc")
            )
            assert loc_paths, f"No .loc files under {prefix} in {slug}"

            # Put English first
            def lang_sort_key(p: str):
                fn = p.rsplit("/", 1)[-1]
                code = LANG_CODE_MAP.get(fn, fn[:-4])
                return (0 if code == "en" else 1, code, fn)

            loc_paths.sort(key=lang_sort_key)

            locs = {}
            sources = {}
            source_hashes = {}
            counts = {}
            aliases: dict[str, str] = {}
            for p in loc_paths:
                orig_p, _, _ = fmap[p]
                fn = p.rsplit("/", 1)[-1]
                code = LANG_CODE_MAP.get(fn, fn[:-4])
                raw = read_iso_file(f, fmap, p)
                parsed = parse_ea_loc(raw)
                # Roundtrip verify (string-exact)
                rebuilt = build_ea_loc(parsed)
                reparsed = parse_ea_loc(rebuilt)
                assert reparsed["rows"] == parsed["rows"], f"LOC roundtrip failed: {slug} {p}"
                roundtrip_total += 1
                roundtrip_ok += 1
                locs[code] = parsed["rows"]
                sources[code] = orig_p
                source_hashes[code] = sha256_bytes(raw)
                counts[code] = parsed["count"]

            # Also inspect any bundled containers (e.g., netcoreadhocboot.viv / netcoreinetboot.viv)
            # to capture bundled-only languages without duplicating rows, and audit container parity.
            if extra_containers:
                container_maps = []
                for cpath in extra_containers:
                    raw_c = read_iso_file(f, fmap, cpath.lower())
                    dec_c, c_layers = unwrap_ea(raw_c)
                    members = parse_big_mem(dec_c)
                    container_maps.append((cpath, c_layers, members))

                primary_cpath, primary_layers, primary_members = container_maps[0]
                # Verify bundled string.idx matches loose string.idx if present
                loose_idx_key = f"{prefix}string.idx"
                if loose_idx_key in fmap:
                    loose_idx_raw = read_iso_file(f, fmap, loose_idx_key)
                    for cpath, c_layers, members in container_maps:
                        idx_mk = next((k for k in members if k.lower() == "string.idx"), None)
                        if idx_mk is not None:
                            m_idx, m_layers = unwrap_ea(members[idx_mk])
                            assert m_idx == loose_idx_raw, f"Bundled string.idx mismatch in {cpath}"
                            dup_audit.append({
                                "container": cpath,
                                "container_layers": c_layers,
                                "member": idx_mk,
                                "member_layers": m_layers,
                                "loose": fmap[loose_idx_key][0],
                                "identical_bytes": True,
                                "sha256": sha256_bytes(m_idx),
                            })

                bundled_locs = sorted(
                    (k for k in primary_members if k.lower().endswith(".loc")),
                    key=lambda fn: (0 if LANG_CODE_MAP.get(fn.lower(), fn[:-4].lower()) == "en" else 1,
                                    LANG_CODE_MAP.get(fn.lower(), fn[:-4].lower()), fn.lower()),
                )
                for mk in bundled_locs:
                    code = LANG_CODE_MAP.get(mk.lower(), mk[:-4].lower())
                    m_dec, m_layers = unwrap_ea(primary_members[mk])
                    # Verify peer containers (e.g. adhoc vs inet) match byte-for-byte
                    for peer_cpath, peer_layers, peer_members in container_maps[1:]:
                        peer_mk = next((k for k in peer_members if k.lower() == mk.lower()), None)
                        assert peer_mk is not None, f"Missing {mk} in {peer_cpath}"
                        peer_dec, peer_m_layers = unwrap_ea(peer_members[peer_mk])
                        same_peer = (peer_dec == m_dec)
                        assert same_peer, f"Bundled LOC mismatch between {primary_cpath} and {peer_cpath} for {mk}"
                        dup_audit.append({
                            "container": peer_cpath,
                            "container_layers": peer_layers,
                            "member": peer_mk,
                            "member_layers": peer_m_layers,
                            "loose": f"{primary_cpath}::{mk}",
                            "identical_bytes": same_peer,
                            "sha256": sha256_bytes(peer_dec),
                        })

                    if code not in locs:
                        parsed = parse_ea_loc(m_dec)
                        rebuilt = build_ea_loc(parsed)
                        reparsed = parse_ea_loc(rebuilt)
                        assert reparsed["rows"] == parsed["rows"], f"Bundled LOC roundtrip failed: {slug} {primary_cpath}::{mk}"
                        roundtrip_total += 1
                        roundtrip_ok += 1
                        # Check if identical to an already-loaded language column (record alias)
                        for existing_code, existing_rows in locs.items():
                            if existing_rows == parsed["rows"]:
                                aliases[code] = existing_code
                                break
                        locs[code] = parsed["rows"]
                        sources[code] = f"{primary_cpath}::{mk}"
                        source_hashes[code] = sha256_bytes(m_dec)
                        counts[code] = parsed["count"]

            n = max(counts.values())
            en_code = "en" if "en" in locs else list(locs.keys())[0]
            assert counts[en_code] == n, f"Primary language {en_code} shorter than max in {slug}/{tname}: {counts}"
            idx_key = f"{prefix}string.idx"
            hashes = [None] * n
            idx_info = None
            if idx_key in fmap:
                idx_raw = read_iso_file(f, fmap, idx_key)
                idx_p = parse_ea_idx(idx_raw)
                joined = 0
                for h, i in idx_p["pairs"]:
                    if 0 <= i < n:
                        hashes[i] = f"{h:08X}"
                        joined += 1
                idx_info = {
                    "path": fmap[idx_key][0],
                    "sha256": sha256_bytes(idx_raw),
                    "magic": idx_p["magic"],
                    "entries": idx_p["entries"],
                    "joined": joined,
                }

            lang_codes = list(locs.keys())
            strings = []
            nonempty = 0
            for i in range(n):
                en_text = locs[en_code][i]
                if en_text.strip():
                    nonempty += 1
                stable_id = f"{slug}/{tname}/{i:04d}" + (f"_{hashes[i]}" if hashes[i] else "")
                rec = {
                    "stable_id": stable_id,
                    "index": i,
                }
                if hashes[i] is not None:
                    rec["hash"] = hashes[i]
                for c in lang_codes:
                    rec[c] = locs[c][i] if i < len(locs[c]) else ""
                rec["zh"] = saved_zh.get((stable_id, en_text), "")
                rec["controls"] = extract_controls(en_text)
                rec["source_sha256"] = sha256_bytes(en_text.encode("utf-8"))
                strings.append(rec)

            total_strings += n
            total_nonempty_en += nonempty
            table_entry = {
                "name": tname,
                "subdir": subdir,
                "count": n,
                "counts_by_lang": counts,
                "nonempty_en": nonempty,
                "languages": lang_codes,
                "sources": sources,
                "source_sha256": source_hashes,
                "string_idx": idx_info,
                "strings": strings,
            }
            if aliases:
                table_entry["language_aliases"] = aliases
            tables_out.append(table_entry)

            # Export TSV per table
            write_tsv(OUT_DIR / f"{slug}_{tname}.tsv", lang_codes, strings)

        # Audit bundle / netcore duplicates
        for container_path, member_name, loose_path in bundle_checks:
            cp_l = container_path.lower()
            lp_l = loose_path.lower()
            if cp_l not in fmap or lp_l not in fmap:
                continue
            raw_c = read_iso_file(f, fmap, cp_l)
            dec_c, c_layers = unwrap_ea(raw_c)
            members = parse_big_mem(dec_c)
            match_key = next((k for k in members if k.lower().replace("/", "\\") == member_name.lower().replace("/", "\\")), None)
            if match_key is None:
                dup_audit.append({"container": container_path, "member": member_name, "loose": loose_path, "status": "MEMBER_NOT_FOUND"})
                continue
            m_dec, m_layers = unwrap_ea(members[match_key])
            loose_raw = read_iso_file(f, fmap, lp_l)
            same = (m_dec == loose_raw)
            dup_audit.append({
                "container": container_path,
                "container_layers": c_layers,
                "member": match_key,
                "member_layers": m_layers,
                "loose": loose_path,
                "identical_bytes": same,
                "sha256": sha256_bytes(m_dec),
            })

    doc = {
        "game": sfo.get("TITLE", slug),
        "slug": slug,
        "disc_id": sfo.get("DISC_ID", ""),
        "psp_system_ver": sfo.get("PSP_SYSTEM_VER", ""),
        "engine": "EA Canada (BIGF / RefPack / LOCH-LOCL / FntM)",
        "source_iso": iso_name,
        "source_iso_size": iso_path.stat().st_size,
        "source_iso_sha256": iso_sha,
        "total_records": total_strings,
        "total_nonempty_en": total_nonempty_en,
        "roundtrip_verified": f"{roundtrip_ok}/{roundtrip_total} (string-exact)",
        "duplicate_audit": dup_audit,
        "tables": tables_out,
    }
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "slug": slug,
        "disc_id": doc["disc_id"],
        "title": doc["game"],
        "json_path": str(json_path),
        "tables": [(t["name"], t["count"], t["nonempty_en"], t["languages"]) for t in tables_out],
        "total_records": total_strings,
        "total_nonempty_en": total_nonempty_en,
        "roundtrip": doc["roundtrip_verified"],
        "duplicates_identical": all(d.get("identical_bytes") for d in dup_audit),
        "duplicate_count": len(dup_audit),
    }


# ---------------------------------------------------------------------------
# Shift extraction (Data.fxp + Cache/Boot.cache)
# ---------------------------------------------------------------------------

SHIFT_LANG_ORDER = [
    ("en_us", "Language/strings/mainUS.bin"),
    ("en_uk", "Language/strings/mainUK.bin"),
    ("fr", "Language/strings/mainFr.bin"),
    ("es", "Language/strings/mainSp.bin"),
    ("de", "Language/strings/mainGe.bin"),
    ("it", "Language/strings/mainIt.bin"),
    ("nl", "Language/strings/mainDu.bin"),
    ("cs", "Language/strings/mainCz.bin"),
    ("pl", "Language/strings/mainPo.bin"),
    ("ru", "Language/strings/mainRu.bin"),
    ("ja", "Language/strings/mainJa.bin"),
]


def extract_shift(preserve_zh: bool = True) -> dict:
    slug = "shift"
    iso_name = "Need for Speed - Shift (Asia) (En,Fr,Es).iso"
    iso_path = ROOT / iso_name
    sfo, fmap = read_iso_index(iso_path)
    iso_sha = sha256_file(iso_path)
    json_path = OUT_DIR / "shift_text.json"
    saved_zh = load_existing_zh(json_path, preserve_zh)
    _, fxp0_lba, fxp0_sz = fmap["psp_game/usrdir/data.fxp"]
    _, fxp1_lba, fxp1_sz = fmap["psp_game/usrdir/data1.fxp"]

    locs = {}
    sources = {}
    source_hashes = {}
    hashes_ref = None
    exact_byte_rt = 0

    with iso_path.open("rb") as f:
        idx = shift_codec.parse_fxp_index(f, fxp0_lba * SECTOR)
        for code, member in SHIFT_LANG_ORDER:
            entry = idx["by_lower"][member.lower()]
            raw = shift_codec.read_fxp_member(f, fxp0_lba * SECTOR, fxp1_lba * SECTOR, entry)
            parsed = shift_codec.parse_shift_strings(raw)
            rebuilt = shift_codec.build_shift_strings(parsed)
            assert rebuilt == raw, f"Shift byte-exact roundtrip failed for {member} ({len(rebuilt)} vs {len(raw)})"
            exact_byte_rt += 1
            cur_hashes = [r["hash"] for r in parsed["records"]]
            if hashes_ref is None:
                hashes_ref = cur_hashes
            else:
                assert cur_hashes == hashes_ref, f"Hash order mismatch in {member}"
            locs[code] = [r["text"] for r in parsed["records"]]
            sources[code] = f"PSP_GAME/USRDIR/Data.fxp::{member}"
            source_hashes[code] = sha256_bytes(raw)

        # Audit Cache/Boot.cache copy of MainUK.bin
        boot_entry = idx["by_lower"]["cache/boot.cache"]
        boot_raw = shift_codec.read_fxp_member(f, fxp0_lba * SECTOR, fxp1_lba * SECTOR, boot_entry)
        boot_parsed = shift_codec.parse_boot_cache(boot_raw)
        boot_rebuilt = shift_codec.repack_boot_cache(boot_parsed, {})
        assert boot_rebuilt == boot_raw, "Shift Boot.cache byte-exact roundtrip failed"
        boot_uk = next(m for m in boot_parsed["members"] if m["name"].lower() == "language/strings/mainuk.bin")
        fxp_uk_raw = shift_codec.read_fxp_member(f, fxp0_lba * SECTOR, fxp1_lba * SECTOR, idx["by_lower"]["language/strings/mainuk.bin"])
        dup_audit = [{
            "container": "PSP_GAME/USRDIR/Data.fxp::Cache/Boot.cache",
            "member": boot_uk["name"],
            "loose": "PSP_GAME/USRDIR/Data.fxp::Language/strings/mainUK.bin",
            "identical_bytes": (boot_uk["data"] == fxp_uk_raw),
            "sha256": sha256_bytes(boot_uk["data"]),
        }]

    lang_codes = [c for c, _ in SHIFT_LANG_ORDER]
    n = len(hashes_ref)
    strings = []
    nonempty = 0
    for i in range(n):
        en_text = locs["en_us"][i]
        if en_text.strip():
            nonempty += 1
        stable_id = f"shift/main/{i:04d}_{hashes_ref[i]}"
        rec = {
            "stable_id": stable_id,
            "index": i,
            "hash": hashes_ref[i],
        }
        for c in lang_codes:
            rec[c] = locs[c][i]
        rec["zh"] = saved_zh.get((stable_id, en_text), "")
        rec["controls"] = extract_controls(en_text)
        rec["source_sha256"] = sha256_bytes(en_text.encode("utf-8"))
        strings.append(rec)

    table = {
        "name": "main",
        "subdir": "Language/strings",
        "count": n,
        "nonempty_en": nonempty,
        "languages": lang_codes,
        "sources": sources,
        "source_sha256": source_hashes,
        "string_idx": None,
        "strings": strings,
    }
    write_tsv(OUT_DIR / "shift_main.tsv", lang_codes, strings)

    doc = {
        "game": sfo.get("TITLE", "Need for Speed Shift"),
        "slug": slug,
        "disc_id": sfo.get("DISC_ID", ""),
        "psp_system_ver": sfo.get("PSP_SYSTEM_VER", ""),
        "engine": "Bright Light Fusion (FX1? / Boot.cache / UTF-16LE main*.bin / Neko .arena)",
        "source_iso": iso_name,
        "source_iso_size": iso_path.stat().st_size,
        "source_iso_sha256": iso_sha,
        "total_records": n,
        "total_nonempty_en": nonempty,
        "roundtrip_verified": f"{exact_byte_rt}/{len(SHIFT_LANG_ORDER)} (byte-exact) + Boot.cache (byte-exact)",
        "duplicate_audit": dup_audit,
        "tables": [table],
    }
    json_path = OUT_DIR / "shift_text.json"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "slug": slug,
        "disc_id": doc["disc_id"],
        "title": doc["game"],
        "json_path": str(json_path),
        "tables": [("main", n, nonempty, lang_codes)],
        "total_records": n,
        "total_nonempty_en": nonempty,
        "roundtrip": doc["roundtrip_verified"],
        "duplicates_identical": all(d["identical_bytes"] for d in dup_audit),
        "duplicate_count": len(dup_audit),
    }


def main():
    verify_control_regex()
    preserve_zh = "--force-clear-zh" not in sys.argv[1:]
    summaries = []
    summaries.append(extract_ea_game(
        "underground_rivals",
        "Need for Speed - Underground Rivals (USA).iso",
        [
            ("main", "locale", []),
            ("trc_be2fe", "locale/trc/be2fe", []),
            ("trc_fe2be", "locale/trc/fe2be", []),
        ],
        [],
        preserve_zh=preserve_zh,
    ))
    summaries.append(extract_ea_game(
        "prostreet",
        "Need for Speed - ProStreet (Asia).iso",
        [
            ("main", "locale", []),
            ("trc_be2fe", "locale/trc/be2fe", []),
            ("trc_fe2be", "locale/trc/fe2be", []),
            ("netcore", "netcore/locale", [
                "PSP_GAME/USRDIR/netcore/netcoreadhocboot.viv",
                "PSP_GAME/USRDIR/netcore/netcoreinetboot.viv",
            ]),
        ],
        [
            ("PSP_GAME/USRDIR/bundle/bootbundle.viv", r"locale\ENG_US.loc", "PSP_GAME/USRDIR/locale/eng_us.loc"),
            ("PSP_GAME/USRDIR/bundle/bootbundle.viv", r"locale\trc\be2fe\ENG_US.loc", "PSP_GAME/USRDIR/locale/trc/be2fe/eng_us.loc"),
            ("PSP_GAME/USRDIR/bundle/be_to_febundle.viv", r"locale\trc\be2fe\ENG_US.loc", "PSP_GAME/USRDIR/locale/trc/be2fe/eng_us.loc"),
            ("PSP_GAME/USRDIR/netcore/netcoreadhocboot.viv", "ENG_US.loc", "PSP_GAME/USRDIR/netcore/locale/eng_us.loc"),
            ("PSP_GAME/USRDIR/netcore/netcoreinetboot.viv", "ENG_US.loc", "PSP_GAME/USRDIR/netcore/locale/eng_us.loc"),
        ],
        preserve_zh=preserve_zh,
    ))
    summaries.append(extract_ea_game(
        "undercover",
        "Need for Speed - Undercover (Asia) (En,Fr).iso",
        [
            ("main", "locale", []),
            ("trc", "locale/trc", []),
            ("trc_fe2be", "locale/trc/fe2be", []),
            ("netcore", "netcore/locale", [
                "PSP_GAME/USRDIR/netcore/netcoreadhocboot.viv",
                "PSP_GAME/USRDIR/netcore/netcoreinetboot.viv",
            ]),
        ],
        [
            ("PSP_GAME/USRDIR/bundle/bootbundle.viv", r"locale\english.loc", "PSP_GAME/USRDIR/locale/english.loc"),
            ("PSP_GAME/USRDIR/bundle/bootbundle.viv", r"locale\trc\eng_us.loc", "PSP_GAME/USRDIR/locale/trc/eng_us.loc"),
            ("PSP_GAME/USRDIR/bundle/be_to_febundle.viv", r"locale\trc\eng_us.loc", "PSP_GAME/USRDIR/locale/trc/eng_us.loc"),
            ("PSP_GAME/USRDIR/netcore/netcoreadhocboot.viv", "English.loc", "PSP_GAME/USRDIR/netcore/locale/english.loc"),
            ("PSP_GAME/USRDIR/netcore/netcoreinetboot.viv", "English.loc", "PSP_GAME/USRDIR/netcore/locale/english.loc"),
        ],
        preserve_zh=preserve_zh,
    ))
    summaries.append(extract_shift(preserve_zh=preserve_zh))

    (OUT_DIR / "extraction_summary.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for s in summaries:
        print(f"=== {s['slug']} ({s['disc_id']}) {s['title']} ===")
        print(f"  total={s['total_records']} (nonempty_en={s['total_nonempty_en']}) roundtrip={s['roundtrip']} dups_ok={s['duplicates_identical']}({s['duplicate_count']})")
        for tname, cnt, ne, langs in s["tables"]:
            print(f"    - {tname:<12}: {cnt:5d} rows ({ne:5d} nonempty) langs={langs}")


if __name__ == "__main__":
    main()
