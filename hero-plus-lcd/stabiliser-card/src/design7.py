"""The factors of version 5.1: the same training as design6.py, softer.  The user found version 5 too tight and jerky.  Three things changed: a jerk counts
much more, the held place lets go quicker (2 % a picture), and hardly any command comes too late any more (the program sends a rough one first).
python src/design7.py [write]     (run in stabiliser-card/)"""
import sys
from design6 import *
import design6 as D
D.FORGET, D.LOST, D.WEIGHT = .02, .015, ((3., 1., .4, 5., 12.), (1., 1., .4, 0., 3.))
def rough(w, l, seed=70):               # factors that say from one picture less what the factors w will say a moment later: only then nothing jumps when the measuring takes too long
    A = B = 0
    for i, (d, ok) in enumerate(real(30)):
        X, Y = known(d, 30, l + 1, seed + i), known(d, 30, l, seed + i); ok = np.convolve(ok, np.ones(31), 'same') > 0; k = 1 / ok.sum(); A = A + k * np.array([X[c][ok].T @ X[c][ok] for c in (0, 1)]); B = B + k * np.array([X[c][ok].T @ (Y[c][ok] @ w[c]) for c in (0, 1)])
    return np.array([np.linalg.solve(A[c] + np.diag([0.] + [np.trace(A[c][1:, 1:]) / T * .003] * T), B[c]) for c in (0, 1)])
if __name__ == '__main__':
    W = {}
    for fps in (30, 60):
        rl, mk, te = real(fps), made(fps, 100), made(fps, 300)
        for l in range(1, 7):
            N, M = [sums(s, fps, l, i) for i, s in enumerate(rl)], [sums(s, fps, l, 20 + i) for i, s in enumerate(mk)]; w = solve(N + M, share(8, len(M))); q = np.round(w * 256).astype(int); W[fps, T, l] = q
            if fps == 30: W['rough', T, l] = np.round(rough(w, l) * 256).astype(int)
            assert abs(q).max() < 32768
            E = [judge(rl[k], solve(N[:k] + N[k + 1:] + M, share(7, len(M))), l, fps, 90 + k) for k in range(8)]; print('%d a second, %d late | unseen film:' % (fps, l), text(E), '| ride', text([judge(te[6], q / 256, l, fps)])[:50], '| hold %d %d, largest %d' % (*q[:, 0], abs(q).max()), flush=True)
    if 'write' in sys.argv: np.save(R / 'src' / 'fir.npy', W, allow_pickle=True)
