"""Audit bilingual subtitle pairs and export Chinese SRT files."""
import argparse
import json
import re
from pathlib import Path

CORRECTIONS = {
    ("undercover", "video_12", 1): "喂，警官，我是尼克尔。我要现在就再比一场。",
    ("undercover", "video_06", 3): "敢越界，我们就拿你去领赏。明白我的意思吧？",
    ("undercover", "video_15", 2): "可惜她这会儿有点脱不开身。让我把话给你说清楚。",
    ("prostreet", "video_05", 1): "芝加哥机场。顾名思义，这里有一段直道，长到足够让飞机加速起飞。",
}
TIME = re.compile(r"(\d\d:\d\d:\d\d),(\d{3}) --> (\d\d:\d\d:\d\d),(\d{3})")
TAG = re.compile(r"\{[^}]*\}")
HAN = re.compile(r"[\u3400-\u9fff]")

def ms(t):
    h, m, s = map(int, t[:8].split(":"))
    return ((h * 60 + m) * 60 + s) * 1000 + int(t[9:])

def run(source, output):
    report = []
    chars = set()
    for srt in sorted(source.glob("*/video/mp4/*.srt")):
        game = "prostreet" if "ProStreet" in str(srt) else "undercover"
        blocks = re.split(r"\n\s*\n", srt.read_text(encoding="utf-8-sig").strip())
        ass = srt.with_suffix(".ass").read_text(encoding="utf-8-sig")
        events = []
        for line in ass.splitlines():
            if line.startswith("Dialogue:"):
                fields = line.split(",", 9)
                events.append(fields[9])
        issues = []
        result = []
        previous = 0
        for i, block in enumerate(blocks):
            lines = block.splitlines()
            assert len(lines) >= 4 and lines[0].isdigit(), (srt, block)
            match = TIME.fullmatch(lines[1])
            assert match, (srt, lines[1])
            a, b, c, d = match.groups()
            start, end = ms(a + "," + b), ms(c + "," + d)
            assert end > start >= previous, (srt, i)
            previous = end
            en, zh = lines[2], "\n".join(lines[3:])
            assert HAN.search(zh), (srt, i, zh)
            if i >= len(events):
                issues.append(f"Missing ASS event {i+1}")
            else:
                plain = TAG.sub("", events[i]).replace(r"\N", "\n")
                if plain != en + "\n" + zh:
                    issues.append(f"ASS text differs at {i+1}: {plain!r}")
                fields = [line.split(",", 9) for line in ass.splitlines() if line.startswith("Dialogue:")][i]
                def ass_ms(t):
                    h, m, sec = t.split(":")
                    return int(h)*3600000 + int(m)*60000 + int(float(sec)*1000+0.5)
                if abs(ass_ms(fields[1])-start)>10 or abs(ass_ms(fields[2])-end)>10:
                    issues.append(f"ASS timing differs at {i+1}")
            zh = CORRECTIONS.get((game, srt.stem, i + 1), zh)
            result.append("\n".join([str(i+1), lines[1], zh]))
            chars.update(c for c in zh if c.isprintable())
        if len(events) != len(blocks):
            issues.append(f"ASS/SRT count {len(events)}/{len(blocks)}")
        dest = output / game / srt.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n\n".join(result) + "\n", encoding="utf-8")
        report.append({"game": game, "file": srt.name, "cues": len(blocks), "issues": issues})
    assert len(report) == 31, len(report)
    (output / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "subtitle_chars.txt").write_text("".join(sorted(chars)), encoding="utf-8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.source, args.output)

def build_prostreet(iso, source, output):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_psp_iso import collect_iso_files
    from build_loc import build_loc_bytes, read_loc_bytes
    with iso.open("rb") as stream:
        _, files = collect_iso_files(stream)
        for game in ("prostreet", "undercover"):
          for srt in sorted((source / game).glob("*.srt")):
            stem = srt.stem
            key = f"psp_game/usrdir/video/{stem}.stf"
            record = files.get(key, files["psp_game/usrdir/video/video_00.stf"])[0]
            stream.seek(record["lba"] * 2048)
            original = stream.read(record["size"]).decode("ascii")
            rows = [line.split("\t") for line in original.splitlines() if line.strip()]
            assert rows[0][:2] == ["FRAME", "STRINGID"]
            geometry = rows[1][2:13]
            assert len(geometry) == 11
            cues = []
            for block in re.split(r"\n\s*\n", srt.read_text(encoding="utf-8").strip()):
                lines = block.splitlines()
                match = TIME.fullmatch(lines[1])
                assert match
                a, b, c, d = match.groups()
                cues.append((ms(a + "," + b), ms(c + "," + d), "\n".join(lines[2:])))
            strings = [""] + [cue[2] for cue in cues]
            schedule = {0: 0}
            for index, (start, end, _) in enumerate(cues, 1):
                first = round(start * 30000 / 1001000)
                last = round(end * 30000 / 1001000)
                assert last > first
                schedule[first] = index
                schedule[last] = 0
            header = "\t".join(rows[0][:13])
            lines = [header]
            for n, (frame, string_id) in enumerate(sorted(schedule.items())):
                fields = [str(frame), str(string_id)] + (geometry if n == 0 else [""] * 11)
                lines.append("\t".join(fields))
            dest = output / game / "video"
            dest.mkdir(parents=True, exist_ok=True)
            stf = ("\r\n".join(lines) + "\r\n").encode("ascii")
            loc = build_loc_bytes(strings)
            assert read_loc_bytes(loc) == strings
            (dest / f"{stem}.stf").write_bytes(stf)
            suffix = "english"
            (dest / f"{stem}{suffix}.loc").write_bytes(loc)


def audit_audio(source, output):
    import difflib
    import wave
    result = []
    for srt in sorted(source.glob("*/video/mp4/*.srt")):
        blocks = re.split(r"\n\s*\n", srt.read_text(encoding="utf-8-sig").strip())
        tokens = []
        ranges = []
        for block in blocks:
            lines = block.splitlines()
            match = TIME.fullmatch(lines[1])
            a, b, c, d = match.groups()
            words = re.findall(r"[a-z0-9]+", lines[2].lower())
            ranges.append((len(tokens), len(tokens)+len(words), ms(a+","+b)/1000, ms(c+","+d)/1000))
            tokens.extend(words)
        data = json.loads((srt.parent / "_asr" / (srt.stem + ".json")).read_text(encoding="utf-8-sig"))
        speech = []
        for segment in data["passes"][0]:
            for word in segment.get("words", []):
                for token in re.findall(r"[a-z0-9]+", word["w"].lower()):
                    speech.append((token, word["s"], word["e"]))
        matcher = difflib.SequenceMatcher(None, tokens, [w[0] for w in speech], autojunk=False)
        mapping = {}
        for a, b, size in matcher.get_matching_blocks():
            for i in range(size):
                mapping[a+i] = b+i
        offsets = []
        for i, (a, b, start, end) in enumerate(ranges):
            matched = [mapping[t] for t in range(a, b) if t in mapping]
            if matched:
                offsets.append({"cue": i+1, "coverage": round(len(matched)/max(1,b-a), 2),
                    "start_delta": round(start-speech[matched[0]][1], 3),
                    "end_delta": round(end-speech[matched[-1]][2], 3)})
        with wave.open(str(srt.parent / "_asr" / (srt.stem + ".wav")), "rb") as wav:
            duration = wav.getnframes()/wav.getframerate()
        result.append({"game": srt.parent.parent.parent.name, "file": srt.name,
                       "wav_seconds": round(duration, 3), "cues": offsets})
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


