/* d:\menu1.bin, 512 bytes: gets memory, reads d:\menu2.bin into it and starts it.  The stub that autoexec.ash writes (card.py) reads this one.
   It stands in the place of functions for moving pictures that nothing in this camera calls.  SIZE, ALL, WORD1..WORD4: card.py */
enum { F_GET = 0xC0298F93, F_LOAD = 0xC028FEE1, F_CACHE = 0xC02C7950, PLACE = 0xC0377560 };

int main(int terminal, int count, int *words) {
    int p, i, *q = (int *)PLACE;
    unsigned char *how;
    if (count != 4 || *(int *)0xC03BAAA8 != WORD1 || *(int *)0xC043F7C8 != WORD2 || *(int *)0xC0414CAC != WORD3 || *(int *)0xC079F8F0 != WORD4) return 1;  /* another firmware, or already running */
    if (sys(F_GET, PLACE, PLACE + 4, ALL, 32, 1, 0) < 0) return 2;
    p = q[0];
    if (sys(F_LOAD, words[2], ALL, p, 0, 0, 0)) return 3;
    q = (int *)(p + SIZE);                      /* behind the program: which of its words are addresses */
    if (q[0] != 0x554E454D) return 4;
    for (i = 2; i < q[1]; i++) *(int *)(p + q[i]) += p;
    sys(F_CACHE, p, ALL, 0, 0, 0, 0);
    how = (unsigned char *)words[3];
    return sys(p, p, how[0], 0, 0, 0, 0);
}
