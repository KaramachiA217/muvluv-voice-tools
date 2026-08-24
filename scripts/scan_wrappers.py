#!/usr/bin/env python3
"""Scan all Muv-Luv rio volumes for encrypted-wrapper magic 05 6e 03 01 00 00.
Outputs instance list with concatenated-space offsets + type byte histogram."""
import mmap
import os
import json
import sys
from collections import Counter

BASE_DIR = "."
VOLUMES = [
    (f"{BASE_DIR}/muvluv/muvluv16.rio",                "ML-vol1"),
    (f"{BASE_DIR}/muvluv/muvluv16.rio.002",            "ML-vol2"),
    (f"{BASE_DIR}/muvluv alternative/alternative16.rio",     "MLA-vol1"),
    (f"{BASE_DIR}/muvluv alternative/alternative16.rio.002", "MLA-vol2"),
    (f"{BASE_DIR}/muvluv alternative/alternative16.rio.003", "MLA-vol3"),
]
MAGIC = b"\x05\x6e\x03\x01\x00\x00"


def main():
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "wrapper_instances.json")
    results = []
    base = 0
    for path, label in VOLUMES:
        if not os.path.exists(path):
            print(f"skip missing: {path}")
            continue
        size = os.path.getsize(path)
        f = open(path, "rb")
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        hits = 0
        pos = mm.find(MAGIC)
        while pos >= 0:
            tval = int.from_bytes(mm[pos + 6:pos + 10], "little")
            results.append({"label": label, "vol_off": pos,
                            "abs": base + pos, "tval": tval})
            hits += 1
            pos = mm.find(MAGIC, pos + 1)
        mm.close()
        f.close()
        print(f"{label}: {hits:>7} hits  ({size:,} B)")
        base += size

    print(f"\ntotal instances: {len(results)}")
    tv = Counter(r["tval"] for r in results)
    print("type-value(u32@+6) histogram:")
    for k, v in tv.most_common(15):
        print(f"    {k}: {v}")

    by_label = Counter(r["label"] for r in results)
    print("per-volume:", dict(by_label))

    # 同卷内相邻实例间距（前50个样本）
    from itertools import groupby
    print("\n相邻间距样本(每卷前若干):")
    for label, grp in groupby(sorted(results, key=lambda r: (r["label"], r["vol_off"])),
                              key=lambda r: r["label"]):
        offs = [r["vol_off"] for r in grp]
        gaps = [b - a for a, b in zip(offs, offs[1:])]
        if gaps:
            print(f"  {label}: n={len(offs)} first={offs[0]:#x} "
                  f"gaps[min={min(gaps):#x} med={sorted(gaps)[len(gaps)//2]:#x} max={max(gaps):#x}]")

    json.dump(results, open(out_path, "w"))
    print(f"\nsaved {out_path}")


if __name__ == "__main__":
    main()
