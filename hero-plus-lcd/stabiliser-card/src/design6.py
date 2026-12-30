"""The factors of version 5.  The program now remembers where it was looking (`hold`: the sum of all movements, which slowly forgets, quicker near the
edge) and keeps the picture there; 24 factors for the newest movements guess the pictures that nobody has seen yet.  Learned from the real shake of the
eight films of 2026-12-30 and a little made-up walking.  What counts is weighed by speed: fast (within .33 s), middle (.33 - 1 s), slow (1 - 3 s) shake,
how fast the picture still moves, and how suddenly it changes its speed.  60 pictures a second: no real film exists, the 30 a second are drawn out in time, an estimate.
python src/design6.py [write]     (run in stabiliser-card/)"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / 'src'))
import numpy as np
from design4 import made, twice, T
films = [(raw, ok) for raw, ok, t in np.load(R / 'src' / 'shake8.npy', allow_pickle=True).item().values()]     # made by 4.1版/eight.py
LIM = np.array([92., 51.]); FORGET, EDGE, CUT, NOISE, SHARE, RIDGE, LOST = .008, .03, 24 / 1.11, 1., .1, .02, .08; WEIGHT = ((3., 1., .4, 10., 1.5), (.3, 1., .15, 0., .5))         # sideways, up/down: steps make the up/down part quicker and harder to guess
def low(P, m): w = np.ones(2 * m + 1) / (2 * m + 1); q = np.pad(P, ((m, m), (0, 0)), 'edge'); return np.stack([np.convolve(q[:, c], w, 'valid') for c in range(P.shape[1])], 1)
def parts(P, fps): f = fps // 30; a, b, c = low(P, 5 * f), low(P, 15 * f), low(P, 45 * f); return P - a, a - b, b - c, np.diff(low(P, 2 * f), axis=0, prepend=P[:1]) * f, np.diff(P, n=2, axis=0, prepend=np.r_[P[:1], P[:1]]) * f
def real(fps): return films if fps == 30 else [(twice(raw), np.repeat(ok, 2)[:2 * len(raw)]) for raw, ok in films]
def hold(m, fps):
    C = np.zeros_like(m); c = np.zeros(2); f = 30 / fps
    for t in range(len(m)): c = c + m[t]; c = np.clip(c * (1 - f * (FORGET + EDGE * np.minimum(1, (c / LIM) ** 2))), -1.3 * LIM, 1.3 * LIM); C[t] = c
    return C
def known(d, fps, l, seed):            # what the program has when it sends the command that shows in picture t
    m = d + np.random.default_rng(seed).normal(0, NOISE, d.shape); m[np.abs(d[:, 0]) > 78] = 0; m = np.clip(m, -CUT, CUT); C = hold(m, fps); late = lambda x, n: np.r_[np.zeros(n), x[:len(x) - n]]
    return [np.stack([late(C[:, c], l)] + [late(m[:, c], l + i) for i in range(T)], 1) for c in (0, 1)]
def sums(s, fps, l, seed):
    d, ok = s; P = np.cumsum(d, 0); X = known(d, fps, l, seed); o = []
    for c in (0, 1):
        A = B = 0; Y = parts(P[:, c:c + 1], fps); Z = parts(X[c], fps); k = 1 / (Y[1][ok] ** 2).sum()
        for y, z, w in zip(Y, Z, WEIGHT[c]): A = A + w * k * z[ok].T @ z[ok]; B = B + w * k * z[ok].T @ y[ok, 0]
        o.append((A, B))
    return o
def solve(N, share):                   # -> [2][1 + T]
    out = []
    for c in (0, 1): A = sum(w * n[c][0] for n, w in zip(N, share)); B = sum(w * n[c][1] for n, w in zip(N, share)); D = np.eye(T + 1) * np.trace(A[1:, 1:]) / T * RIDGE; D[0, 0] = 0; out.append(np.linalg.solve(A + D, B))
    return np.array(out)
def judge(s, w, l, fps, seed=50):       # whole even points and some commands too late, as on the camera
    d, ok = s; X = known(d, fps, l, seed); S = np.round(np.clip(np.stack([X[c] @ w[c] for c in (0, 1)], 1), -LIM, LIM) / 2) * 2; r = np.random.default_rng(seed).random(len(S)) < LOST
    for t in range(1, len(S)):
        if r[t]: S[t] = S[t - 1]
    P = np.cumsum(d, 0); turn = ~ok; turn[:60 * fps // 30] = False; turn[-20:] = False; F = d - np.diff(S, axis=0, prepend=S[:1]); j = lambda x, q: (np.diff(x, axis=0, prepend=x[:1])[q] ** 2).sum(0)
    return np.concatenate([(b[ok] ** 2).sum(0) for q in (P, P - S) for b in parts(q, fps)[:4]] + [j(d, ok), j(F, ok), j(d, turn), j(F, turn), [ok.sum(), turn.sum()]])
def text(E):
    s = np.sum(E, 0); r = np.sqrt(s[:16].reshape(2, 4, 2).sum(2) / s[-2]); J = np.sqrt(s[16:24].reshape(4, 2) / s[[-2, -2, -1, -1], None])
    return ' '.join('%s %3.0f %%' % (n, 100 * r[1, i] / r[0, i]) for i, n in enumerate(('fast', 'middle', 'slow', 'speed'))) + ' | jerk %.1f %.1f (%.1f %.1f) turning %.1f %.1f (%.1f %.1f)' % (*J[1], *J[0], *J[3], *J[2])
def share(n, k): return [(1 - SHARE) / n] * n + [SHARE / k] * k
