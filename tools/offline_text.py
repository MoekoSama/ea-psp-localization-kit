"""Validate authoritative TSV translations and write independent build inputs."""
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\text")
OUT = ROOT / "work" / "translated"
CONTROL = re.compile(r"\r\n|\r|\n|\t|#[A-Za-z0-9_]|\^[0-9A-Za-z]|%\d+%%|%%|%(?:\d+\$)?[-+#0]*\d*(?:\.\d+)?[hlL]*[diuoxXfFeEgGcspDUO]|%\d+|\{[^{}]+\}|<[0-9]+>|<[A-Za-z][A-Za-z0-9 _-]*>")
ESC = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}


def decode(value, warnings=None):
    """Decode only the four escapes emitted by the extractor."""
    result = []
    i = 0
    while i < len(value):
        if value[i] == "\\":
            i += 1
            if i == len(value) or value[i] not in ESC:
                if warnings is None:
                    raise ValueError(f"Invalid escape in {value!r}")
                warnings.append("literal_backslash")
                result.append(chr(92))
                continue
            result.append(ESC[value[i]])
        else:
            result.append(value[i])
        i += 1
    return "".join(result)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    issues = []
    outputs = {}
    for path in sorted((ROOT / "deliver/text").glob("*_text.json")):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        slug = data["slug"]
        for table in data["tables"]:
            name = table["name"]
            tsv = SOURCE / f"{slug}_{name}.tsv"
            with tsv.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f, delimiter="\t", strict=True)
                header = next(reader)
                expected = ["stable_id", "index", "hash", *table["languages"], "zh", "controls"]
                if header != expected:
                    raise ValueError(f"{tsv}: unexpected header {header}")
                rows = list(reader)
            if len(rows) != len(table["strings"]):
                raise ValueError(f"{tsv}: row count mismatch")
            seen = set()
            for fields, record in zip(rows, table["strings"], strict=True):
                if len(fields) != len(header):
                    raise ValueError(f"{tsv}: invalid column count {fields[:3]}")
                row = dict(zip(header, fields, strict=True))
                key = row["stable_id"]
                if key in seen:
                    raise ValueError(f"Duplicate {key}")
                seen.add(key)
                en_key = "en" if "en" in table["languages"] else "en_us"
                if (key != record["stable_id"] or row["index"] != str(record["index"])
                    or row["hash"] != record.get("hash", "")
                    or decode(row[en_key]) != record[en_key]):
                    raise ValueError(f"Identity/source mismatch {key}")
                for language in table["languages"]:
                    if decode(row[language]) != record.get(language, ""):
                        raise ValueError(f"Language source mismatch {key}: {language}")
                def escape(value):
                    return value.replace(chr(92), chr(92)*2).replace(chr(13), chr(92)+"r").replace(chr(10), chr(92)+"n").replace(chr(9), chr(92)+"t")
                if row["controls"] != " ".join(escape(c) for c in record["controls"]):
                    raise ValueError(f"Control metadata mismatch {key}")
                source = record[en_key]
                if hashlib.sha256(source.encode()).hexdigest() != record["source_sha256"]:
                    raise ValueError(f"Source hash mismatch {key}")
                warnings = []
                zh = decode(row["zh"], warnings)
                if warnings:
                    issues.append({"id": key, "issue": "invalid_escape_preserved", "count": len(warnings)})
                if not zh.strip():
                    if source.strip():
                        issues.append({"id": key, "issue": "empty_translation"})
                else:
                    src = Counter(CONTROL.findall(source))
                    dst = Counter(CONTROL.findall(zh))
                    if src != dst:
                        issues.append({"id": key, "issue": "control_mismatch",
                                       "missing": list((src-dst).elements()),
                                       "extra": list((dst-src).elements()),
                                       "source": source, "translation": zh})
                record["zh"] = zh
        outputs[path.name] = data
    for name, data in outputs.items():
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "issues.json").write_text(json.dumps(issues, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(outputs)} inputs; {len(issues)} issues")


if __name__ == "__main__":
    main()
