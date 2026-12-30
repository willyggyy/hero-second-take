"""The smoothing factors of version 4.1: learned from the real shake of all eight films of 2026-12-30 (own shifts taken out, big turns left out), some
made-up walking and the bicycle ride, separately for sideways and up/down.  New: what counts is not only how far the picture swings, but also how
suddenly it changes its speed (JERK), because version 4 made the slow swinging smaller but added small jerks.  60 pictures a second: no real film
exists, the 30 a second are drawn out in time, so that part is an estimate.     python src/design5.py [write]     (run in stabiliser-card/)"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / 'src'))
import numpy as np
from design4 import high, feats, twice, made, LIM, T
films = [(raw, ok) for raw, ok, t in np.load(R / 'src' / 'shake8.npy', allow_pickle=True).item().values()]     # made by 4.1版/eight.py
JERK, SHARE, RIDGE, NOISE, CUT = (.7, .4), .1, .003, 1., 24.          # CUT: quicker movements are a turn and count only so much (points a picture), as in stab.c
def real(fps): return films if fps == 30 else [(twice(raw), np.repeat(ok, 2)[:2 * len(raw)]) for raw, ok in films]
def known(d, fps, l, seed): m = np.clip(d + np.random.default_rng(seed).normal(0, NOISE, d.shape), -CUT, CUT); return [feats(m, l, c) for c in (0, 1)]
def two(X): return np.diff(X, n=2, axis=0, prepend=np.concatenate([X[:1], X[:1]]))
def fit(sets, l, c, fps, seed=0):
    A = np.zeros((T, T)); B = np.zeros(T); j = JERK[c] * (fps / 30) ** 2       # with twice the pictures a change of speed is half as large
    for i, ((d, ok), w) in enumerate(sets):
        X = known(d, fps, l, seed + i)[c]; Y = high(np.cumsum(d, 0), fps)[ok, c]; Z = high(X, fps)[ok]; k = w / (Y ** 2).sum(); dy = np.diff(d[:, c], prepend=d[0, c])[ok]; dz = two(X)[ok]; A += k * (Z.T @ Z + j * dz.T @ dz); B += k * (Z.T @ Y + j * dz.T @ dy)
    return np.linalg.solve(A + np.eye(T) * RIDGE * np.trace(A) / T, B)
def judge(sets, w, l, fps, seed=50):           # whole even points as the camera does it
    out = []
    for i, (d, ok) in enumerate(sets):
        X = known(d, fps, l, seed + i); S = np.round(np.clip(np.stack([X[c] @ w[c] for c in (0, 1)], 1), -LIM, LIM) / 2) * 2; P = np.cumsum(d, 0); a, b = high(P, fps)[ok], high(P - S, fps)[ok]; F = d - np.diff(S, axis=0, prepend=S[:1]); j = lambda x: (np.diff(x, axis=0, prepend=x[:1])[ok] ** 2).sum(0); out.append(np.r_[(b ** 2).sum(0), (a ** 2).sum(0), j(F), j(d), ok.sum()])
    return np.array(out)
def show(e): s = e.sum(0); return '%3.0f / %3.0f, together %3.0f %%, jerk %.1f %.1f (camera itself %.1f %.1f)' % (*(100 * np.sqrt(s[:2] / s[2:4])), 100 * np.sqrt(s[:2].sum() / s[2:4].sum()), *np.sqrt(s[4:6] / s[8]), *np.sqrt(s[6:8] / s[8]))
def weigh(rl, mk): return [(s, (1 - SHARE) / len(rl)) for s in rl] + [(s, SHARE / len(mk)) for s in mk]
