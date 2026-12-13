"""Build Carbon OTC's built-in Chinese cutscene subtitle resources."""
import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "upstream"))
import build_loc

SOURCE_STF = Path(r"E:\deepseek-harness\nfs_psp_feasibility\deliver\导出资源\CarbonOTC\视频")
SOURCE_TEXT = Path(r"E:\汉化工程\极品飞车系列\Need for Speed - Carbon - Own the City (Asia)\video\mp4")
FPS_NUM, FPS_DEN = 30000, 1001
ASS_EVENT = re.compile(r"^Dialogue: (.*)$")
ASS_TAG = re.compile(r"\{[^}]*\}")


def time_seconds(value: str, ass: bool = False) -> float:
    value = value.replace(",", ".")
    h, m, tail = value.split(":")
    s, frac = tail.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(frac) / (100 if ass else 1000)


def read_srt(path: Path) -> list[dict]:
    blocks = re.split(r"\r?\n\s*\r?\n", path.read_text(encoding="utf-8-sig").strip())
    cues = []
    for block in blocks:
        lines = block.splitlines()
        assert len(lines) >= 4 and lines[0].isdigit(), f"Malformed SRT block in {path}: {block!r}"
        match = re.fullmatch(r"(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})", lines[1])
        assert match, f"Malformed SRT timestamp in {path}: {lines[1]!r}"
        en, zh = lines[2], "\n".join(lines[3:])
        assert en and zh and not any(ord(c) < 32 and c not in "\n\r\t" for c in en + zh)
        start, end = (time_seconds(t) for t in match.groups())
        assert end > start and (not cues or start >= cues[-1]["end"]), path
        cues.append({"start": start, "end": end, "en": en, "zh": zh})
    return cues


def read_ass(path: Path) -> list[dict]:
    cues = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = ASS_EVENT.match(line)
        if not match:
            continue
        fields = match.group(1).split(",", 9)
        assert len(fields) == 10, f"Malformed ASS Dialogue in {path}: {line!r}"
        text = fields[9]
        parts = re.split(r"\\N\{\\c&H00FFFFFF&\}", text, maxsplit=1)
        assert len(parts) == 2, f"Missing English/Chinese separator in {path}: {line!r}"
        en, zh = (ASS_TAG.sub("", p).replace(r"\N", "\n") for p in parts)
        start, end = (time_seconds(t, ass=True) for t in fields[1:3])
        cues.append({"start": start, "end": end, "en": en, "zh": zh})
    assert cues, f"No ASS Dialogue records in {path}"
    return cues


def read_stf(path: Path) -> tuple[list[str], list[dict]]:
    rows = list(csv.reader(path.read_text(encoding="ascii").splitlines(), delimiter="\t"))
    assert rows and rows[0][:13] == ["FRAME", "STRINGID", "X", "Y", "WIDTH", "HEIGHT", "SHAPE", "A", "R", "G", "B", "JUSTIFY_X", "JUSTIFY_Y"], path
    data = [r[:13] for r in rows[1:] if r and r[0]]
    assert data and len(data[0]) == 13 and data[0][0] == "0", path
    assert all(len(r) == 13 and r[0].isdigit() and r[1].isdigit() for r in data), path
    return rows[0][:13], data


def mp4_duration(path: Path) -> float:
    data = path.read_bytes()

    def boxes(start: int, end: int):
        pos = start
        while pos + 8 <= end:
            size = int.from_bytes(data[pos:pos + 4], "big")
            kind = data[pos + 4:pos + 8]
            header = 8
            if size == 1:
                size = int.from_bytes(data[pos + 8:pos + 16], "big")
                header = 16
            elif size == 0:
                size = end - pos
            assert size >= header and pos + size <= end, f"Malformed MP4 box in {path}"
            yield kind, pos + header, pos + size
            pos += size

    moov = next((b for b in boxes(0, len(data)) if b[0] == b"moov"), None)
    assert moov, f"Missing moov box in {path}"
    mvhd = next((b for b in boxes(moov[1], moov[2]) if b[0] == b"mvhd"), None)
    assert mvhd, f"Missing mvhd box in {path}"
    body = data[mvhd[1]:mvhd[2]]
    if body[0] == 0:
        scale = int.from_bytes(body[12:16], "big")
        duration = int.from_bytes(body[16:20], "big")
    elif body[0] == 1:
        scale = int.from_bytes(body[20:24], "big")
        duration = int.from_bytes(body[24:32], "big")
    else:
        raise AssertionError(f"Unsupported mvhd version in {path}: {body[0]}")
    assert scale and duration
    return duration / scale


def build_stf(header: list[str], template: list[str], cues: list[dict], only_first: bool = False) -> bytes:
    source = cues[:1] if only_first else cues
    rows = [header, ["0", "0", *template[2:]]]
    timeline = []
    for i, cue in enumerate(source, 1):
        start = round(cue["start"] * FPS_NUM / FPS_DEN)
        end = round(cue["end"] * FPS_NUM / FPS_DEN)
        assert end > start, f"Cue rounds to zero frames: {cue}"
        timeline.append((start, i))
        next_start = round(source[i]["start"] * FPS_NUM / FPS_DEN) if i < len(source) else None
        if next_start is None or end < next_start:
            timeline.append((end, 0))
    timeline.sort(key=lambda x: (x[0], x[1] == 0))
    assert all(a[0] < b[0] or (a[0] == b[0] and a[1] != 0 and b[1] == 0) for a, b in zip(timeline, timeline[1:])), timeline
    for frame, string_id in timeline:
        rows.append([str(frame), str(string_id), *([""] * 11)])
    return ("\r\n".join("\t".join(r) for r in rows) + "\r\n").encode("ascii")


def build(output: Path) -> dict:
    patch = output / "assets" / "USRDIR" / "video"
    qa = output / "test_one_cue" / "USRDIR" / "video"
    bilingual = output / "bilingual"
    originals = output / "original_stf"
    for directory in (patch, qa, bilingual, originals):
        directory.mkdir(parents=True, exist_ok=True)

    report = {"fps": f"{FPS_NUM}/{FPS_DEN}", "clips": [], "font_charset": "subtitle_chars.txt"}
    repertoire = set()
    for i in range(10):
        stem = f"video_{i:02}"
        srt_path, ass_path = SOURCE_TEXT / f"{stem}.srt", SOURCE_TEXT / f"{stem}.ass"
        stf_path = SOURCE_STF / f"{stem}.stf"
        assert srt_path.is_file() and ass_path.is_file() and stf_path.is_file(), stem
        srt, ass = read_srt(srt_path), read_ass(ass_path)
        assert len(srt) == len(ass), (stem, len(srt), len(ass))
        for a, s in zip(ass, srt):
            assert a["en"] == s["en"] and a["zh"] == s["zh"], (stem, a, s)
            assert abs(a["start"] - s["start"]) <= 0.011 and abs(a["end"] - s["end"]) <= 0.011, (stem, a, s)
        header, original_rows = read_stf(stf_path)
        shutil.copyfile(stf_path, originals / stf_path.name)
        duration = mp4_duration(SOURCE_TEXT / f"{stem}.mp4")
        assert srt[-1]["end"] <= duration, (stem, srt[-1]["end"], duration)
        generated = build_stf(header, original_rows[0], srt)
        loc = build_loc.build_loc_bytes([""] + [cue["zh"] for cue in srt])
        (patch / f"{stem}.stf").write_bytes(generated)
        (patch / f"{stem}English.loc").write_bytes(loc)
        (qa / f"{stem}.stf").write_bytes(build_stf(header, original_rows[0], srt, only_first=True))
        (qa / f"{stem}English.loc").write_bytes(build_loc.build_loc_bytes(["", srt[0]["zh"]]))
        shutil.copyfile(srt_path, bilingual / srt_path.name)
        shutil.copyfile(ass_path, bilingual / ass_path.name)
        repertoire.update(c for cue in srt for c in cue["zh"] if c.isprintable() and ord(c) >= 32)
        frame_error = max(
            abs(round(t * FPS_NUM / FPS_DEN) * FPS_DEN / FPS_NUM - t)
            for cue in srt for t in (cue["start"], cue["end"])
        )
        report["clips"].append({
            "video": stem,
            "cues": len(srt),
            "max_frame_quantization_error_seconds": round(frame_error, 6),
            "mp4_duration_seconds": round(duration, 3),
            "last_cue_end_seconds": srt[-1]["end"],
            "last_cue_headroom_seconds": round(duration - srt[-1]["end"], 3),
            "original_stf_rows": len(original_rows),
            "generated_stf_events": len(generated.decode("ascii").splitlines()) - 2,
            "loc_path": f"USRDIR/video/{stem}English.loc",
        })

    charset = "".join(sorted(repertoire))
    (output / "subtitle_chars.txt").write_text(charset + "\n", encoding="utf-8")
    report["subtitle_characters"] = len(charset)
    report["cue_count"] = sum(c["cues"] for c in report["clips"])
    report["runtime_status"] = "Static package generation only; PPSSPP rendering remains unverified."
    (output / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    result = build(args.output)
    print(f"Built {result['cue_count']} cues across {len(result['clips'])} clips; {result['subtitle_characters']} subtitle characters.")
