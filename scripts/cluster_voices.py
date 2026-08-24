#!/usr/bin/env python3
"""Greedy leader-clustering over spectral voiceprints with threshold sweep."""
import sys
import os
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "pylibs"))
import numpy as np


def load(game):
    z = np.load(f"{HERE}/features_{game}.npz", allow_pickle=False)
    F = z["features"].astype(np.float32)
    names = list(z["names"])
    durs = z["durs"].astype(np.float32)
    F /= (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
    return F, names, durs


def greedy_cluster(F, durs, thresh, min_seed_dur=0.5):
    """long clips seed clusters first; short clips assigned after"""
    N = len(F)
    order = np.argsort(-durs)
    assign = np.full(N, -1, dtype=np.int32)
    cents = []
    cnts = []
    for i in order:
        v = F[i]
        if durs[i] < min_seed_dur or not cents:
            pass
        if cents:
            sims = cents @ v
            k = int(np.argmax(sims))
            if sims[k] >= thresh and durs[i] >= min_seed_dur * 0.0:
                assign[i] = k
                cnts[k] += 1
                cents[k] += v                      # running sum
                cents[k] /= np.linalg.norm(cents[k])
                continue
        # new cluster (also for short clips when nothing matches)
        if durs[i] >= min_seed_dur or not cents:
            assign[i] = len(cents)
            cents.append(v.copy())
            cnts.append(1)
        else:
            assign[i] = int(np.argmax(cents @ v))
            cnts[assign[i]] += 1
            cents[assign[i]] += v
            cents[assign[i]] /= np.linalg.norm(cents[assign[i]])
    return assign, np.array(cents), cnts


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else "muvluv"
    F, names, durs = load(game)

    print(f"=== {game}: 阈值扫描 ===")
    sweep_summary = []
    assigns = {}
    for th in (0.88, 0.90, 0.92, 0.94, 0.955, 0.97):
        a, c, cnts = greedy_cluster(F, durs, th)
        sizes = sorted(cnts, reverse=True)
        big = sum(1 for s in sizes if s >= 20)
        top5 = sizes[:5]
        assigns[th] = (a, c, cnts)
        sweep_summary.append((th, len(c), big, top5))
        print(f"  th={th}: 簇数={len(c):4d}  ≥20条簇={big:3d}  top5={top5}")

    # 选默认工作阈值：簇数增长进入缓台的点（取 0.94）
    TH = float(sys.argv[2]) if len(sys.argv) > 2 else 0.94
    a, c, cnts = assigns.get(
        TH,
        (lambda r: (r[0], r[1], r[2]))(greedy_cluster(F, durs, TH)),
    )
    out = {
        "game": game,
        "threshold": TH,
        "n_clusters": len(c),
        "clusters": [],
        "assignments": {nm: int(a[i]) for i, nm in enumerate(names)},
    }
    for cid in range(len(c)):
        members = [nm for i, nm in enumerate(names) if a[i] == cid]
        tot = float(sum(durs[i] for i, nm in enumerate(names) if a[i] == cid))
        out["clusters"].append({
            "id": cid, "size": len(members), "total_dur_s": round(tot, 1),
            "samples": members[:8],
        })
    path = f"{HERE}/clusters_{game}.json"
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {path}  (threshold={TH}, clusters={len(c)})")


if __name__ == "__main__":
    main()
