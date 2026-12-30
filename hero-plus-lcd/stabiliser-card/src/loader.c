/* d:\stab1.bin: gets memory, reads d:\stab2.bin into it and starts it.  The stub that autoexec.ash writes (build.py) reads this one.
   It stands in the place of the gyroscope's program, which this camera (no gyroscope) never runs.  SIZE, ALL, WORD1, WORD2: build.py */
enum { F_GET = 0xC0298F93, F_LOAD = 0xC028FEE1, F_CACHE = 0xC02C7950, CALL = 0xC02F062C, PLACE = 0xC04041F0 };

int main(int terminal, int count, int *words) {
    int p, i, *q = (int *)PLACE;
    if (count != 3 || *(int *)CALL != WORD1 || *(int *)0xC029610C != WORD2) return 1;       /* another firmware, or already running */
    if (sys(F_GET, PLACE, PLACE + 4, ALL, 32, 1, 0) < 0) return 2;
    p = q[0];
    if (sys(F_LOAD, words[2], ALL, p, 0, 0, 0)) return 3;
    q = (int *)(p + SIZE);                      /* behind the program: which of its words are addresses */
    if (q[0] != 0x42415453) return 4;
    for (i = 2; i < q[1]; i++) *(int *)(p + q[i]) += p;
    sys(F_CACHE, p, ALL, 0, 0, 0, 0);
    return sys(p, p, 0, 0, 0, 0, 0);
}
