#!/usr/bin/env python3
"""Voice-print features v2: log-mel statistics (mean+std), robust to scene drift."""
import sys
import os
import glob
import wave
import time
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "pylibs"))
import numpy as np

SR_MIN, SR_MAX = 60.0, 8000.0   # 分析频带（人声主能量区）
NMEL = 40


def mel_filterbank(rate, nfft, nmel=NMEL, fmin=SR_MIN, fmax=SR_MAX):
    freqs = np.fft.rfftfreq(nfft, 1 / rate)
    def hz2mel(f):
        return 2595 * np.log10(1 + f / 700)
    def mel2hz(m):
        return 700 * (10 ** (m / 2595) - 1)
    mpts = np.linspace(hz2mel(fmin), hz2mel(min(fmax, rate / 2)), nmel + 2)
    bins = np.floor((nfft + 1) * mel2hz(mpts) / rate).astype(int)
    fb = np.zeros((nmel, len(freqs)))
    for j in range(nmel):
        a, b, c = bins[j], bins[j + 1], bins[j + 2]
        if b == a:
            b = a + 1
        if c == b:
            c = b + 1
        fb[j, a:b] = np.linspace(0, 1, b - a)
        fb[j, b:c] = np.linspace(1, 0, c - b)
    return fb


def dct_matrix(n, keep):
    """DCT-II 矩阵取前 keep 个系数"""
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    D = np.cos(np.pi / n * (i + 0.5) * k)
    return D[:keep]


def extract_file(path, fb, D):
    w = wave.open(path, "rb")
    ch, rate, sw, nf = w.getnchannels(), w.getframerate(), w.getsampwidth(), w.getnframes()
    raw = w.readframes(nf)
    w.close()
    if sw != 2:
        raise ValueError("non-pcm16")
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if len(x) < 2048:
        raise ValueError("short")
    win, hop = 1024, 512
    nfr = (len(x) - win) // hop + 1
    if nfr > 400:
        sel = np.linspace(0, nfr - 1, 400).astype(int)
    else:
        sel = np.arange(nfr)
    idx = np.arange(win)[None, :] + hop * sel[:, None]
    frames = x[idx] * np.hanning(win)
    spec = np.abs(np.fft.rfft(frames, axis=1))
    mel = (spec @ fb.T) + 1e-10
    logmel = np.log(mel)                    # 帧×40
    feats = np.concatenate([logmel.mean(axis=0), logmel.std(axis=0)])  # 80维
    mfcc = (logmel - logmel.mean(axis=1, keepdims=True)) @ D.T   # 帧×keep
    mf = np.concatenate([mfcc.mean(axis=0)[1:], mfcc.std(axis=0)[1:]])
    dur = len(x) / rate
    return feats, mf, dur


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else "muvluv"
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    src = os.path.join("wav", game)
    files = sorted(glob.glob(os.path.join(src, "*.wav")))
    if limit:
        files = files[:limit]

    # 用第一个文件确定 rate/nfft 并构建滤波器
    w0 = wave.open(files[0], "rb")
    rate0 = w0.getframerate()
    w0.close()
    NFFT = 1024 if rate0 <= 48000 else 2048
    fb = mel_filterbank(rate0, NFFT, NMEL)
    D = dct_matrix(NMEL, 24)
    print(f"rate={rate0} nfft={NFFT} fb={fb.shape}")

    F80, FM, names, durs = [], [], [], []
    failed = []
    t0 = time.time()
    for i, fp in enumerate(files):
        try:
            f80, fm, dur = extract_file(fp, fb, D)
            F80.append(f80)
            FM.append(fm)
            names.append(os.path.basename(fp))
            durs.append(dur)
        except Exception as e:
            failed.append((os.path.basename(fp), str(e)))
        if (i + 1) % 4000 == 0:
            print(f"  {i+1}/{len(files)} ({time.time()-t0:.0f}s)", flush=True)

    F80 = np.array(F80, dtype=np.float32)
    FM = np.array(FM, dtype=np.float32)
    print(f"features: F80={F80.shape} MF={FM.shape}, failed={len(failed)}, {time.time()-t0:.0f}s")

    # 归一化
    def norm(X):
        X = X - X.mean(axis=1, keepdims=True)
        return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    F80n, FMn = norm(F80), norm(FM)
    FALL = norm(np.concatenate([F80, FM], axis=1))

    out = f"{HERE}/features2_{game}.npz"
    np.savez_compressed(out, f80=F80n, mfcc=FMn, all=FALL,
                        names=np.array(names), durs=np.array(durs, dtype=np.float32))
    print(f"saved {out}")
    if failed:
        json.dump(failed, open(f"{HERE}/feature_failures_{game}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
