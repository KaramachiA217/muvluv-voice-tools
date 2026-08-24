#!/usr/bin/env python3
"""Validate runs CSV and expand to per-file attribution.

Usage:
  python3 expand_runs.py <game>            # game = muvluv | mla
  python3 expand_runs.py <game> --check    # validation only, no output files

Checks: overlap detection, gap report, roster cross-reference.
Output: data/attribution_<game>.json + .csv
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

# 每游戏文件总数（从特征提取统计得来）
FILE_COUNTS = {"muvluv": 22502, "mla": 22426}


def load_roster():
    names = set()
    for fn in ("characters.json", "characters_mla.json"):
        for base in (os.path.dirname(HERE),
                     os.path.join(os.path.dirname(HERE), "wav"),
                     HERE):
            p = os.path.join(base, fn)
            if os.path.exists(p):
                for c in json.load(open(p))["characters"]:
                    names.add(c["name"])
                    for ch in c["name"]:
                        if ord(ch) > 0x3000:
                            names.add(ch)
                break
    return names


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else "muvluv"
    check_only = "--check" in sys.argv
    max_file = FILE_COUNTS.get(game, 0)

    csv_path = os.path.join(DATA, f"{game}_runs.csv")
    rows = []
    errors = []
    warnings = []

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader, start=2):  # line 1 = header
            try:
                start = int(row["start"].strip())
                end = int(row["end"].strip())
            except (ValueError, KeyError):
                errors.append(f"line {i}: bad start/end: {row}")
                continue
            char = row.get("character", "").strip()
            notes = row.get("notes", "").strip()
            if end < start:
                errors.append(f"line {i}: end({end}) < start({start})")
                continue
            if start < 0 or end > max_file:
                errors.append(f"line {i}: range [{start},{end}] out of bounds [0,{max_file}]")
                continue
            if not char:
                errors.append(f"line {i}: empty character")
                continue
            rows.append({"start": start, "end": end,
                         "character": char, "notes": notes})

    # 重叠检测
    srt = sorted(rows, key=lambda r: r["start"])
    for a, b in zip(srt, srt[1:]):
        if b["start"] <= a["end"]:
            errors.append(
                f"overlap: [{a['start']}-{a['end']}] {a['character']} "
                f"vs [{b['start']}-{b['end']}] {b['character']}")

    # 空隙报告
    covered = sum(r["end"] - r["start"] + 1 for r in srt)
    gap = max_file - covered
    if gap > 0:
        warnings.append(f"未覆盖编号数: {gap} ({gap*100//max_file}% of {max_file})")

    # 角色名与 roster 对照
    roster = load_roster()
    unknown_chars = set(r["character"] for r in rows
                        if r["character"] not in ("BGM/SFX", "音效")
                        and r["character"] not in roster
                        and not any(r["character"] in c or c in r["character"]
                                    for c in roster))

    if errors:
        print("ERRORS:")
        for e in errors:
            print(f"  ✗ {e}")
    if unknown_chars:
        print(f"⚠ 未匹配角色名的条目: {unknown_chars}（可能为简体写法或新角色，请确认）")
    for w in warnings:
        print(f"⚠ {w}")

    if errors or check_only:
        sys.exit(1 if errors else 0)

    # 展开为逐文件归属
    attribution = {}
    for r in srt:
        for n in range(r["start"], r["end"] + 1):
            attribution[f"{game}_file_{n:05d}"] = {
                "character": r["character"],
                "notes": r["notes"],
            }

    json_path = os.path.join(DATA, f"attribution_{game}.json")
    json.dump(attribution, open(json_path, "w"), ensure_ascii=False, indent=1)
    csv_out = os.path.join(DATA, f"attribution_{game}.csv")
    with open(csv_out, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["file_number", "character"])
        for n in sorted(attribution,
                        key=lambda x: int(x.split("_")[-1])):
            writer.writerow([n.split("_")[-1], attribution[n]["character"]])

    from collections import Counter
    chars = Counter(v["character"] for v in attribution.values())
    print(f"\n=== 展开完成 ===")
    print(f"总文件归属: {len(attribution)} / {max_file}")
    print(f"角色分布:")
    for k, v in chars.most_common(30):
        print(f"  {k}: {v}")
    print(f"\nsaved {json_path}")


if __name__ == "__main__":
    main()
