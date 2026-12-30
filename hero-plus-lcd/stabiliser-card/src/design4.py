"""The smoothing factors of version 4: learned from the real shake of the four films of 2026-12-30 (own shifts taken out, big turns left out)
together with some made-up walking and the bicycle ride, separately for sideways and up/down.  60 pictures a second: no real film exists, the
30 a second are drawn out in time, so that part is an estimate.   python src/design4.py [write]     (run in stabiliser-card/)"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / 'src'))
import numpy as np
from design import walk, ride
data = [v for k, v in sorted(np.load(R / 'src' / 'shake.npy', allow_pickle=True).item().items())]     # movement of each picture in points and which ones count, from 第三次實拍/分析/pot.py
T, LIM = 24, np.array([92., 51.])
def high(P, fps):
    m = fps // 2; w = np.ones(2 * m + 1) / (2 * m + 1); q = np.pad(P, ((m, m), (0, 0)), 'edge'); return P - np.stack([np.convolve(q[:, c], w, 'valid') for c in range(P.shape[1])], 1)
def twice(d):
    P = np.vstack([[0, 0], np.cumsum(d, 0)]); t = np.arange(len(P)); u = np.arange(0, len(P) - 1, .5); return np.diff(np.stack([np.interp(np.r_[u, u[-1] + .5], t, P[:, c]) for c in (0, 1)], 1), axis=0)
def real(fps):          # -> [(movements, which of them count)]
    out = []
    for raw, ok in data: out.append((raw, ok) if fps == 30 else (twice(raw), np.repeat(ok, 2)[:2 * len(raw)]))
    return out
def made(fps, seed):
    s = [walk(30 * fps, seed + i, fps, f=1.55 + .13 * i, amp=.5 + .2 * i, jit=.6 + .3 * i) for i in range(6)] + [ride if fps == 30 else twice(ride)]
    return [(d, np.r_[np.zeros(fps, bool), np.ones(len(d) - fps, bool)]) for d in s]
def feats(d, l, c):     # picture t: the movements known when its command is made
    X = np.zeros((len(d), T))
    for i in range(T): X[l + i:, i] = d[:len(d) - l - i, c]
    return X
def fit(sets, l, c, fps, lam, noise=.4):
    A = np.zeros((T, T)); B = np.zeros(T)
    for (d, ok), w in sets:
        Y = high(np.cumsum(d, 0), fps)[ok, c]; Z = high(feats(d, l, c), fps)[ok]; k = w / (Y ** 2).sum(); A += k * Z.T @ Z + np.eye(T) * w * noise ** 2 * len(Y) / (Y ** 2).sum(); B += k * Z.T @ Y
    return np.linalg.solve(A + np.eye(T) * lam * np.trace(A) / T, B)
def left(sets, w, l, fps, noise=.4, seed=0):       # shake left in %, sideways and up/down; whole even points as the camera does it
    r = np.random.default_rng(seed); out = []
    for d, ok in sets:
        m = d + r.normal(0, noise, d.shape); S = np.stack([feats(m, l, c) @ w[c] for c in (0, 1)], 1); S = np.round(np.clip(S, -LIM, LIM) / 2) * 2
        P = np.cumsum(d, 0); a, b = high(P, fps)[ok], high(P - S, fps)[ok]; out.append(np.r_[(b ** 2).sum(0), (a ** 2).sum(0)])
    return np.array(out)
pc = lambda e: 100 * np.sqrt(e[:, :2].sum(0) / e[:, 2:].sum(0)); each = lambda e: 100 * np.sqrt((e[:, :2].sum(1) / e[:, 2:].sum(1)).mean())
def weigh(rl, mk, share): return [(s, (1 - share) / len(rl)) for s in rl] + [(s, share / len(mk)) for s in mk]
