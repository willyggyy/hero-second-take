/* A stabiliser of our own for the GoPro HERO+ LCD, firmware HD3.21.02.00 only.  build.py makes the card file out of it.
   One task: waits for the next picture, measures how far the finished picture moved, guesses the shake of the picture that a command
   can still reach, and sends the camera's own move command (0x2129) with the opposite shift.
   Lengths are in 1/16 point of the 1920x1080 picture unless something else is said. */

enum {
    /* the camera's own functions (odd = 16-bit code) and words */
    F_COPY = 0xC029610C, F_WAIT = 0xC03803D9, F_SLEEP = 0xC028D129, F_GET = 0xC0298F93, F_TASK = 0xC0237749, F_SEND = 0xC03BE737,
    F_OPEN = 0xC0299659, F_WRITE = 0xC0299A57, F_CLOSE = 0xC0299809, T_WB = 0xC015674C, F_LOAD = 0xC028FEE1,
    PIC = 0xC0A18EDC,           /* what the chip said about the newest picture: [1] number, [18] address, [20] pitch, [24] films, [29] mode */
    SWITCH = 0xC0404260, ISON = 0x53544231,        /* the switch in the camera's menu: ISON, or one less = off.  The menu's program changes only the lowest bit */
    CLOCK = 0xC07EEFF8,         /* milliseconds */
    INTER = 0xC07EF598,         /* when the chip last reported a picture */
    PUBLISH = 0xC07EF5B0,       /* so many milliseconds later the waiting commands go to the chip; byte 5: they are on their way */
    BATCH = 0xC0823F64,         /* [7] leads to the commands that wait for the chip, 128 bytes each */
    FIRST = 0xC05BFA00,         /* where the first of them stands behind its head */
    CHANGE = 0xC07EF550,        /* byte 3: a change of what the chip does is asked for or under way, set in the moment when the camera sends it */
    CHIPMODE = 0xC05C0424,      /* what the chip does, as it says itself: filming, standby ... */
    DOES = 0xC05B368C,          /* the same for the kind of recording */
    CALL = 0xC02F062C,          /* the copy inside the camera's sender of 0x2129 */
    DSP0 = 0xC5E00000, DSP1 = 0xCD600000,
    JUMP = 0xC0403140,          /* two words of the loader: a jump to the address in the second one.  The changed call leads there */
    W = 1920, H = 1080, ROOMX = 92 * 16, ROOMY = 51 * 16, STEP = 6 * 16, TAPS = 24, LATEST = 6, FAR = 160, TURN = 4 * 16, CUT = 24 * 16,
    BANDS = 4, STRIPS = 8, NX = 960, NY = 540, TRIAL = 48, RECORDS = 3072,
    /* the big block of memory, in words */
    HEAD = 0, BLOCK = 64, OWN = 96, MORE = 128, RING = 160, HEADS = 192, SHIFT = 192, MOVE = 320, CX = 384, SAD = 624, VOTE = 704, ACC = 832, RAW = 1344,
    SETS = 2368, SETSIZE = BANDS * (NX + NX / 4) + STRIPS * (NY + NY / 4), ASIDE = SETS + 2 * SETSIZE, LOG = ASIDE + STRIPS * (NY + NY / 4), STACK = LOG + 4 * RECORDS, SNAP = STACK + 4096,
    THUMB = 120 * 68 / 4, SNAPS = 96 + THUMB, WORDS = SNAP + SNAPS,        /* SNAP: PIC, BLOCK, PIC goes on, and a small copy of the picture three seconds after the start of a film */
    ROWS = BANDS * NX, ROUGHX = ROWS + STRIPS * NY, ROUGHY = ROUGHX + BANDS * NX / 4,      /* a set of sums: over the width, over the height, the coarse ones of both */
    RINGS = 16,                 /* RING: pairs of an address and the one that was reported after it */
    BOOK = VOTE + 64, KNOWN30 = 3,          /* BOOK: what stands in d:\stab.set; KNOWN30: pictures late behind the reported one, the same in all films of the real camera */
    WHY = 116                                                              /* 12 counts: which condition kept a filmed picture from being corrected */
};

/* HEAD: what is known, also the first 768 bytes of the file on the card */
/* LED, LEDMS, LEDKIND, ALTERNATE: not used since version 6, they only keep the places of the others */
enum { MAGIC, STATE, LATE, GAINX, GAINY, ON, FILMS, FILMING, PERIOD, TRIES, SENT, REFUSED, BLOCKS, SEEN, MISSED, BLIND, COST, COUNT, SX, SY, TICK, SAVED,
       NEW, SEED, SET, LASTFILM, QUIET, HAVE, FAIL, LASTADR, ERRX, ERRY = ERRX + 7, MSTIME = ERRY + 7, LOOPS, ALTERNATE, FAILS, KNOWN, KNOWNGAIN = KNOWN + 2, TRUST,
       GROWN, GROWMS, STARTMS, LED, LEDMS, LEDKIND, OPEN,
       WAY, HOT, FROZE, FREEZES };
/* WAY: 0 a quick command changes the picture that the chip has already prepared, 1 the command waits for the next one (version three), 2 as 1 but the picture
   is enlarged already when the camera sets up filming, 3 nothing is sent any more.  A frozen picture leads to the next one */
enum { EARLY = MORE,            /* 1: a newer picture than the reported one is measured */
       HITS, MISSES, NOEARLY, LASTREP, GUESS, FULL, DENIED, ODD, TOOLATE, SAME, NEXT, SPENT, HOW, HELDX, HELDY, MODE, QUICKS, BADS, TURNS, WRONG, VERSION, HOLDX, HOLDY, ROUGH,
       CHOICE, BADWAY, FAILMS, DOUBT, DOUBTS };       /* CHOICE: the menu's switch as last seen; BADWAY: what WAY frozen pictures have led to; DOUBTS: how often another lateness was found while filming.  VERSION: 60 = 6, 51 = 5.1, 50 = 5, 41 = 4.1, version 4 left it 0 */
enum { NONE, QUICK, WHOLE, BLOCKED };              /* HOW: what was sent for this picture */
enum { OFF, SETTLE, TRY, RUN, STOPPED };           /* STOPPED: the lateness could not be found, the picture stays where it is */

int *m, home;                   /* home: where build.py's program stands in memory, its first words are filled in by build.py */

int fir[] = { FIR_TABLE };
int keep[] = { KEEP_TABLE };                /* the factors for the held place, sideways and up/down in one word */

/* cache lines, `far` bytes from each other, are read from the memory again */
int drop(int a, int lines, int far) { return sys(home + 32, a, lines, far, 0, 0, 0); }

int divide(int a, int b) {
    unsigned n = a < 0 ? -a : a, d = b < 0 ? -b : b, q = 0, r = 0;
    int i;
    if (!d) return 0;
    for (i = 0; i < 32; i++) {
        r = r << 1 | n >> 31;
        n = n << 1;
        q = q << 1;
        if (r >= d) { r = r - d; q = q | 1; }
    }
    return (a < 0) != (b < 0) ? -(int)q : (int)q;
}

int limit(int v, int top) { return v > top ? top : v < -top ? -top : v; }

/* how many of h lines are used: 0.9 of them, in 16s */
int lines(int h) { return (h * 231 >> 8) + 8 & ~15; }

/* a shift in 1/16 point of the finished picture as whole points of the size that the chip takes, always an even number */
int whole(int v, int size, int full) {
    v = v * size;
    return divide(v < 0 ? v - 16 * full : v + 16 * full, 32 * full) * 2;
}

/* 0 when the camera's own block is a film of 1920x1080 that can be shifted, else a number for the notes */
int fits() {
    int *b = &m[BLOCK], h = b[17] >> 16, k;
    if (!m[BLOCKS]) return 2;
    if ((b[17] & 0xFFFF) != W || h < H || h > 1920 || h & 3) return 3;      /* what the chip takes: the whole width, 1080 lines or more */
    k = (b[8] >> 4) * h - (H << 12);                                /* ... and makes 1080 lines of them, nothing zoomed by the user */
    return b[7] != 0x10000 || k > 4096 || k < -4096 ? 4 : 0;
}

/* makes the camera's own block o an enlarged and shifted one.  The chip's first step must not enlarge, and must not make more points
   than the second one uses, otherwise it stops for good (seen on the camera on 2026-12-28).  So the window, what the first step makes
   and what the second one takes are the same 1728 x 0.9 h points, at whole even places: the same relation as in the camera's own block */
void shape(int *o, int x, int y) {
    int w = o[17] & 0xFFFF, h = o[17] >> 16, k = w * 9 / 10, i = lines(h), l, t;
    x = whole(x, w, W);
    y = whole(y, h, H);
    l = (w - k) / 2 + x;
    t = (h - i) / 2 + y;
    o[3] = l << 16;
    o[4] = t << 16;
    o[5] = l + k << 16;
    o[6] = t + i << 16;
    o[7] = divide(o[7] * w, k);
    o[8] = divide(o[8] * h, i);
    o[9] = x << 16;
    o[10] = y << 16;
    o[15] = l | t << 16;
    o[16] = k | i << 16;
    o[17] = k | i << 16;
}

/* the menu's switch: 1 = on.  A word that is neither of the two says nothing, then the last choice stands */
int wanted() {
    int v = *(int *)SWITCH;
    return (v | 1) == ISON ? v & 1 : m[CHOICE];
}

/* stands in for the copy inside the camera's sender: keeps the camera's own block, so that ours can be made from it */
int hook(int to, int from, int n) {
    sys(F_COPY, to, from, n, 0, 0, 0);
    if (m && from != (int)&m[OWN] && !(((int *)from)[19] & 0xFFFFFF)) {      /* 0: the main picture, not one of the others */
        sys(F_COPY, (int)&m[BLOCK], from, 80, 0, 0, 0);
        m[BLOCKS]++;
        m[NEW] = 1;
        m[HOT] = 0;
        if (m[WAY] == 2 && wanted() && !fits()) {
            shape((int *)to, 0, 0);
            m[MSTIME] = *(int *)CLOCK;
            m[HOT] = 1;
        }
    }
    return to;
}

/* three small steps that the camera's processor does with one instruction each; build.py puts those instructions in their place (`FASTER`) */
unsigned four(unsigned s, unsigned w) { return s + (w & 255) + (w >> 8 & 255) + (w >> 16 & 255) + (w >> 24); }      /* s and the four bytes of w */
unsigned even(unsigned s, unsigned w) { return s + (w & 0xFF00FF); }                 /* two sums in one word: bytes 0 and 2 */
unsigned odds(unsigned s, unsigned w) { return s + (w >> 8 & 0xFF00FF); }            /* bytes 1 and 3 */
void soon(int a) { }                                                                 /* this cache line is wanted soon: the processor may fetch it already */

/* 960 sums over the width for band b of 4, 16 lines each */
void band(int adr, int pitch, int b, int *out) {
    int i, j, k, d = 15 * pitch, *acc = &m[ACC], *p, *q, *r, *s;
    unsigned w, v;
    for (k = 0; k < W / 4; k++) acc[k] = 0;
    for (i = 0; i < 4; i++) {                       /* four lines at once */
        k = adr + (22 + b * 270 + i * 60) * pitch;
        for (j = 0; j < 4; j++) drop(k + j * d, W / 32, 32);
        p = (int *)k;
        q = (int *)(k + d);
        r = (int *)(k + 2 * d);
        s = (int *)(k + 3 * d);
        for (k = 0; k < W / 4; k += 8) {
            if (k < W / 4 - 16) { soon((int)&p[k + 16]); soon((int)&q[k + 16]); soon((int)&r[k + 16]); soon((int)&s[k + 16]); }
            for (j = k; j < k + 8; j++) {
                w = p[j];
                v = odds(even(acc[j], w), w);
                w = q[j];
                v = odds(even(v, w), w);
                w = r[j];
                v = odds(even(v, w), w);
                w = s[j];
                acc[j] = odds(even(v, w), w);
            }
        }
    }
    for (k = 0; k < W / 4; k++) {
        w = acc[k];
        out[k * 2] = w & 0xFFFF;
        out[k * 2 + 1] = w >> 16;
    }
}

/* 540 sums over the height for each of 8 strips of 32 points, all of them moved sideways by a number of points that 4 divides */
void strips(int adr, int pitch, int *out, int by) {
    int b, i, k, *p;
    unsigned s;
    for (b = 0; b < STRIPS; b++) {
        k = adr + 160 + b * 224 + by;               /* whole cache lines */
        drop(k & ~31, NY, 2 * pitch);
        if (by & 31) drop((k & ~31) + 32, NY, 2 * pitch);
        for (i = 0; i < NY; i++) {
            p = (int *)(k + i * 2 * pitch);
            if (i < NY - 3) soon((int)p + 6 * pitch);
            if (by & 31 && i < NY - 3) soon((int)p + 6 * pitch + 28);
            s = four(four(four(four(0, p[0]), p[1]), p[2]), p[3]);
            out[b * NY + i] = four(four(four(four(s, p[4]), p[5]), p[6]), p[7]);
        }
    }
}

void sums(int adr, int pitch, int *out) {
    int b;
    for (b = 0; b < BANDS; b++) band(adr, pitch, b, out + b * NX);
    strips(adr, pitch, out + ROWS, 0);
}

/* takes slow changes of brightness out of n sums and makes n/4 coarse ones behind them */
void sharpen(int *f, int *coarse, int n) {
    int i, a, b, c;
    a = f[0] + f[1] + f[2] + f[3];
    b = f[4] + f[5] + f[6] + f[7];
    for (i = 1; i < n / 4 - 1; i++) {
        c = f[4 * i + 4] + f[4 * i + 5] + f[4 * i + 6] + f[4 * i + 7];
        coarse[i] = c - a >> 2;
        a = b;
        b = c;
    }
    a = f[0];
    b = f[1];
    for (i = 2; i < n - 2; i++) {
        c = f[i];
        f[i] = f[i + 2] - a;
        a = b;
        b = c;
    }
    f[0] = f[1] = f[n - 2] = f[n - 1] = 0;
    coarse[0] = coarse[n / 4 - 1] = 0;
}

int apart(int a, int b) { a -= b; return a < 0 ? -a : a; }

/* sum of the differences of n places, a number that 6 divides: all of them, or every second one */
int all1(int *a, int *b, int n) {
    int s = 0;
    for (; n > 0; n -= 6, a += 6, b += 6) s += apart(a[0], b[0]) + apart(a[1], b[1]) + apart(a[2], b[2]) + apart(a[3], b[3]) + apart(a[4], b[4]) + apart(a[5], b[5]);
    return s;
}
int all2(int *a, int *b, int n) {
    int s = 0;
    for (; n > 0; n -= 6, a += 12, b += 12) s += apart(a[0], b[0]) + apart(a[2], b[2]) + apart(a[4], b[4]) + apart(a[6], b[6]) + apart(a[8], b[8]) + apart(a[10], b[10]);
    return s;
}

/* how far a is moved against b, seen at the places i0..i1: tries from..to, returns the best one
   m[SAD + ...] keeps the differences, m[VOTE + 63] a sum of all of them */
int search(int *a, int *b, int i0, int i1, int from, int to, int step) {
    int s, sum, best = 0, least = 0x7FFFFFFF, all = 0;
    for (s = from; s <= to; s++) {
        sum = step == 1 ? all1(a + i0 + s, b + i0, i1 - i0) : all2(a + i0 + s, b + i0, i1 - i0 >> 1);
        m[SAD + s - from] = sum;
        all += sum >> 4;
        if (sum < least) { least = sum; best = s; }
    }
    m[VOTE + 63] = all;
    return best;
}

/* movement in one direction in 1/16 point, 0x7FFF when it cannot be seen.  Each band is looked at in four parts, each strip in three, and the
   middle one of the up to 16 or 24 answers counts: somebody who walks through the picture spoils only a few of them.
   up/down: a strip on a plain wall sees only the shade that the lens makes, which never moves, so answers with little contrast are left out
   (tried with the films of 2026-12-30) */
int moved(int *now, int *before, int *nowc, int *beforec, int n) {
    int b, g, i, k, c, s, x, y, z, good = 0, side = n == NX, part = side ? 54 : 36, *v = &m[VOTE], *w = v + 24;       /* a part in coarse places */
    for (b = 0; b < (side ? BANDS : STRIPS); b++) for (g = 0; g < (side ? 4 : 3); g++) {
        i = 12 + g * part;
        c = search(nowc + b * (n / 4), beforec + b * (n / 4), i, i + part, -9, 9, 1);
        x = m[SAD + c + 9] >> 4;
        z = m[VOTE + 63];
        if (c == -9 || c == 9 || x * 19 * 5 > z * 4 || z < part * 16) continue;
        w[good] = z;
        i = i * 4;
        s = search(now + b * n, before + b * n, i, i + part * 4, 4 * c - 5, 4 * c + 5, 2);
        k = s - 4 * c + 5;
        if (k == 0 || k == 10) continue;
        x = m[SAD + k - 1];
        y = m[SAD + k];
        z = m[SAD + k + 1];
        k = x > z ? divide((x - z) << 4, x - y) : divide((x - z) << 4, z - y);
        v[good] = s * 32 + k;                   /* a sum stands for 2 points = 32 */
        good++;
    }
    if (!side && good > 3) {
        x = y = z = 0;                          /* the three with the most contrast */
        for (i = 0; i < good; i++) {
            k = w[i];
            if (k > x) { z = y; y = x; x = k; }
            else if (k > y) { z = y; y = k; }
            else if (k > z) z = k;
        }
        x = divide(x + y + z, 20);              /* 0.15 of their mean */
        for (i = k = 0; i < good; i++) if (w[i] >= x) v[k++] = v[i];
        good = k;
    }
    for (k = 1; k < good; k++) {
        s = v[k];
        for (i = k; i > 0 && v[i - 1] > s; i--) v[i] = v[i - 1];
        v[i] = s;
    }
    m[QUIET] = m[QUIET] << 4 | (good > 15 ? 15 : good);
    if (good < 3) return 0x7FFF;
    return (v[(good - 1) >> 1] + v[good >> 1]) >> 1;
}

/* does the camera hand its commands to the chip at a known time? */
int timed() { return *(int *)PUBLISH >= 4 && *(int *)PUBLISH <= 45; }

/* is the quick command in use? */
int fast() { return !m[WAY] && m[PERIOD] >= 24 * 16 && timed(); }

/* what the chip does and whether that is about to change */
int marks() { return (*(int *)CHANGE >> 24 & 255) | (*(int *)CHIPMODE & 255) << 8 | (*(int *)DOES & 255) << 16; }

/* 1 when the chip is about to do something else, or when that cannot be told.  A quick command makes the chip stop for good when it has no
   picture prepared, and it has none after such a change (command 0x1008).  So also none behind a waiting command that is not part of plain filming */
int odd() {
    int p = ((int *)BATCH)[7], n, i, c;
    if (marks() != m[MODE]) { m[ODD] = marks() | 1 << 28; return 1; }
    if (p < 0xC0000000 || p >= 0xD0000000 || p & 3) { m[ODD] = 2; return 1; }
    p = *(int *)(p + 0xF80 + 20);
    if (p < 0xC0000000 || p >= 0xD0000000 || p & 3) { m[ODD] = 3; return 1; }
    n = *(int *)(p + 4) & 255;
    p = p + *(int *)FIRST;
    for (i = 0; i < n; i++) {
        c = *(int *)(p + i * 128) & 0xFFFFFF;
        if (c != 0x2129 && c >> 12 != 7 && c < 0x90000) { m[ODD] = c; return 1; }
    }
    return 0;
}

/* back to the way of version three, which shows a picture later */
void slower() {
    m[WAY] = 1;
    if (m[KNOWN]) m[KNOWN]++;
    m[NEW] = 1;                                 /* begin anew */
}

/* the camera's own block with our window, sent the camera's own way */
int send(int x, int y) {
    int i, *o = &m[OWN], quick = fast() && !m[FULL];
    if (m[NEW]) return NONE;                    /* the camera is setting up something else right now */
    if (quick && odd()) {
        m[DENIED]++;
        m[FULL] = 12;                           /* whole ones for a while, they do no harm */
        m[BADS] += 40;                          /* each picture takes one off again */
        if (m[BADS] > 170) slower();
        return BLOCKED;
    }
    for (i = 0; i < 20; i++) o[i] = m[BLOCK + i];
    shape(o, x, y);
    if (quick) {                                /* no sizes: only then the chip changes the picture that it has prepared, whose sizes stay */
        o[16] = 0;
        o[17] = 0;
        m[QUICKS]++;
    } else if (m[FULL] && !--m[FULL]) m[MODE] = marks();
    if (sys(F_SEND, (int)o, 0, 0, 0, 0, 0) < 0) m[REFUSED]++;
    m[SENT]++;
    m[HOT] = 1;
    return quick ? QUICK : WHOLE;
}

/* can a command still go with this picture?  With short pictures there is not enough time, so there it always goes with the next one */
int intime() {
    int top = *(int *)PUBLISH, e = *(int *)CLOCK - *(int *)INTER;
    m[SPENT] = e;
    if (!timed()) return 1;
    if (m[PERIOD] < 24 * 16) {
        if (e >= 0 && e <= top + 1) sys(F_SLEEP, top + 2 - e, 0, 0, 0, 0, 0);
        e = 0;
    }
    if (((int *)PIC)[1] == m[TICK] && e < top - 1) return 1;
    m[TOOLATE]++;
    return 0;
}

/* the address that is reported after a, 0 = not seen yet */
int after(int a) {
    int i;
    for (i = 0; i < RINGS; i++) if (m[RING + i * 2] == a) return a ? m[RING + i * 2 + 1] : 0;
    return 0;
}

/* the chip uses its picture memories in turn and reports each one a picture later than it is filled.  Remembers the turn */
void ring(int adr, int gap) {
    int i, g = after(m[LASTREP]);
    if (gap == 1 && m[LASTREP]) {
        if (g == adr) m[HITS]++;
        else {
            m[HITS] = 0;
            if (g) m[MISSES]++;
            for (i = 0; i < RINGS && m[RING + i * 2] && m[RING + i * 2] != m[LASTREP]; i++) ;
            if (i == RINGS) for (; i > 0; i--) m[RING + i * 2 - 2] = 0;
            m[RING + i * 2] = m[LASTREP];
            m[RING + i * 2 + 1] = adr;
        }
    }
    m[LASTREP] = adr;
}

/* was the picture that was measured last time, before it was reported, the right one? */
int guessed(int adr, int gap) {
    int g = m[GUESS];
    if (gap < 1 || gap > 3) return 0;
    for (; gap > 1; gap--) g = after(g);
    return g == adr;
}

/* which of the last pictures shows the shifts that were asked for?  -> pictures late and how much the picture moves per asked point */
int learn() {
    int l, i, k, e, sx, sy, dx, dy, ax, ay, bx, by, gx = 0, gy = 0, best = 0, least = 0x7FFFFFFF, second = 0x7FFFFFFF, n = m[TICK], good = 0;
    for (i = 0; i < TRIAL - LATEST - 2; i++) if (m[CX + (n - i & 63) * 2] != 0x7FFF) good++;
    if (good < (TRIAL - LATEST - 2) / 2) return 0;          /* a wall or darkness: nothing to learn from */
    for (l = 1; l <= LATEST; l++) {
        ax = ay = bx = by = 0;
        for (i = 0; i < TRIAL - LATEST - 2; i++) {
            k = n - i;
            if (m[CX + (k & 63) * 2] == 0x7FFF) continue;
            sx = m[SHIFT + (k - l & 63) * 2] - m[SHIFT + (k - l - 1 & 63) * 2];
            sy = m[SHIFT + (k - l & 63) * 2 + 1] - m[SHIFT + (k - l - 1 & 63) * 2 + 1];
            ax += sx * m[CX + (k & 63) * 2];
            ay += sy * m[CX + (k & 63) * 2 + 1];
            bx += sx * sx;
            by += sy * sy;
        }
        ax = divide(ax, bx >> 8);
        ay = divide(ay, by >> 8);
        e = 0;
        for (i = 0; i < TRIAL - LATEST - 2; i++) {
            k = n - i;
            if (m[CX + (k & 63) * 2] == 0x7FFF) continue;
            sx = m[SHIFT + (k - l & 63) * 2] - m[SHIFT + (k - l - 1 & 63) * 2];
            sy = m[SHIFT + (k - l & 63) * 2 + 1] - m[SHIFT + (k - l - 1 & 63) * 2 + 1];
            dx = m[CX + (k & 63) * 2] - (ax * sx >> 8);
            dy = m[CX + (k & 63) * 2 + 1] - (ay * sy >> 8);
            e += dx * dx + dy * dy >> 4;
        }
        m[ERRX + l] = e;
        m[ERRY + l] = (ax & 0xFFFF) | ay << 16;
        if (e < least) { second = least; least = e; best = l; gx = ax; gy = ay; }
        else if (e < second) second = e;
    }
    /* the enlargement makes it 1.11 = 284 in both directions; it is enough when one of them shows that clearly */
    e = gx < 0 ? -gx : gx;
    k = gy < 0 ? -gy : gy;
    if (e < 213 || e > 355) { e = k; gx = gy; }
    m[GAINX] = m[GAINY] = gx < 0 ? -284 : 284;
    if (e < 213 || e > 355 || least > second - (second >> 4)) return 0;
    return best;
}

/* the film itself shows whether the lateness is right: with another one than the real one our own shifts stay in the movement and make it rough.
   Looks once a second.  Clearly smoother with another one, the same one four times in a row (twice when it is very clear): that one is taken.
   When it is not always the same one, or when it is smoother not to take our shifts out at all, no lateness fits: it is learned anew with a small shake.
   With the right one the films of the real camera never came near (0.81 at the least where 0.8 is the limit, 0.97 where 0.67 is) */
void doubt() {
    int l, i, k, s, x, y, e, best = 0, least = 0x7FFFFFFF, ours = 0, raw, n = m[TICK];
    if (m[TRIES] < 64 || m[TRIES] & 31) return;
    for (l = 0; l <= LATEST; l++) {             /* 0: without taking our shifts out */
        e = 0;
        for (i = 0; i < 52; i++) {
            k = CX + (n - i & 63) * 2;
            s = CX + (n - i - 1 & 63) * 2;
            if (m[k] == 0x7FFF || m[s] == 0x7FFF) continue;
            x = m[k] - m[s];
            y = m[k + 1] - m[s + 1];
            if (!l) { x = limit(x, 500); y = limit(y, 500); e += x * x + y * y >> 4; continue; }
            k = SHIFT + (n - i - l & 63) * 2;
            s = SHIFT + (n - i - l - 1 & 63) * 2;
            x -= m[GAINX] * (m[k] - 2 * m[s]) >> 8;
            y -= m[GAINY] * (m[k + 1] - 2 * m[s + 1]) >> 8;
            k = SHIFT + (n - i - l - 2 & 63) * 2;
            x = limit(x - (m[GAINX] * m[k] >> 8), 500);
            y = limit(y - (m[GAINY] * m[k + 1] >> 8), 500);
            e += x * x + y * y >> 4;
        }
        m[ERRX + l] = e;
        if (l == m[LATE]) ours = e;
        if (l && e < least) { least = e; best = l; }
    }
    raw = m[ERRX];
    i = best != m[LATE] && least + (least >> 2) < ours && least + (least >> 3) < raw;
    if (!i && raw + (raw >> 1) > ours) { m[DOUBT] = 0; return; }
    if (!i) best = 0;
    k = m[DOUBT];                               /* how often, 16 * which one, 256: not always the same one */
    if (!k) k = best << 4;
    else if ((k >> 4 & 15) != best) k |= 256;
    k += best && least * 2 < ours ? 2 : 1;
    m[DOUBT] = k;
    if ((k & 15) < 4) return;
    m[DOUBT] = 0;
    m[DOUBTS]++;
    m[TRIES] = 0;
    i = KNOWN + (m[PERIOD] < 24 * 16);
    if (!best || k > 255) { m[i] = 0; m[NEW] = 1; return; }
    m[LATE] = best;
    m[i] = best + m[EARLY];
    for (k = 0; k < 64; k++) m[MOVE + k] = 0;
}

void save(int n) {
    int f, *name = &m[VOTE];
    name[0] = 0x735C3A64;                       /* d:\stab0.log */
    name[1] = 0x30626174 + (n << 24);
    name[2] = 0x676F6C2E;
    name[3] = 0;
    f = sys(F_OPEN, (int)name, T_WB, 0, 0, 0, 0);
    if (!f) { m[FAIL]++; return; }
    sys(F_WRITE, (int)m, 4, HEADS, f, 0, 0);
    sys(F_WRITE, (int)&m[SNAP], 4, SNAPS, f, 0, 0);
    sys(F_WRITE, (int)&m[LOG], 16, m[COUNT] ? m[COUNT] : 1, f, 0, 0);
    sys(F_CLOSE, f, 0, 0, 0, 0, 0);
    m[SAVED]++;
}

/* what the file d:\stab.set holds: the choice of the menu, and what was found out about the camera.  KNOWN is one more in the slower ways */
void page(int *b) {
    b[0] = ISON - 1 + m[CHOICE];
    b[1] = m[BADWAY];
    b[2] = m[KNOWN] - (m[WAY] && m[KNOWN]);
    b[3] = m[KNOWN + 1];
    b[4] = b[5] = b[6] = 0;
    b[7] = b[0] + b[1] + b[2] + b[3];
}

void setname(int *name) {
    name[0] = 0x735C3A64;                       /* d:\stab.set */
    name[1] = 0x2E626174;
    name[2] = 0x00746573;
}

/* between films: looks at the menu's switch, and writes the file when something in it is new */
void choice() {
    int k, f, now = wanted(), *b = &m[VOTE + 8];
    if (m[FILMING]) return;
    if (now && !m[CHOICE] && (m[BADWAY] || m[KNOWN + 1] < 0)) {        /* switched on again after frozen pictures: everything from the beginning */
        m[WAY] = m[BADWAY] = m[FREEZES] = 0;
        m[KNOWN] = KNOWN30;
        m[KNOWN + 1] = 0;
    }
    m[CHOICE] = now;
    page(b);
    for (k = 0; k < 8 && b[k] == m[BOOK + k]; k++) ;
    if (k == 8 || (m[FAIL] && (m[FAIL] > 9 || *(int *)CLOCK - m[FAILMS] < 5000))) return;
    setname(&m[VOTE]);
    f = sys(F_OPEN, (int)&m[VOTE], T_WB, 0, 0, 0, 0);
    if (f) {
        for (k = 0; k < 8; k++) m[BOOK + k] = b[k];
        k = sys(F_WRITE, (int)&m[BOOK], 4, 8, f, 0, 0);
        sys(F_CLOSE, f, 0, 0, 0, 0, 0);
        if (k > 0) { m[FAIL] = 0; return; }
        m[BOOK] = 0;                            /* nothing was written: once more */
    }
    m[FAIL]++;
    m[FAILMS] = *(int *)CLOCK;
}

void note(int dx, int dy, int start) {
    int *r, k;
    if (m[COUNT] >= RECORDS) return;
    r = &m[LOG + 4 * m[COUNT]];
    m[COUNT]++;
    r[0] = (m[TICK] & 0xFFFF) | start << 16;
    r[1] = (dx & 0xFFFF) | dy << 16;
    r[2] = (m[SX] & 0xFFFF) | m[SY] << 16;
    k = m[SPENT];
    r[3] = m[STATE] | m[EARLY] << 3 | m[ON] << 4 | m[FILMING] << 5 | m[LATE] << 6 | (m[QUIET] & 255) << 9 | (*(int *)CLOCK - start & 127) << 17 | m[HOW] << 24 | (k < 0 || k > 63 ? 63 : k) << 26;
}

/* where the camera looks now, seen from the place where the picture is held, after the movement v; in 1/256 of 1/16 point.  The place follows slowly,
   by 2 % a picture and up to 3 % more near the edge, half of that with 60 pictures a second */
int follow(int place, int v, int room) {
    int a, r;
    room = room * 284 >> 8;                     /* in points of the finished picture */
    place = place + (v << 8);
    a = place < 0 ? -place >> 8 : place >> 8;
    if (a > room) a = room;
    r = 1311 + (divide(a * a, room * room >> 10) * 1966 >> 10);                  /* in 1/65536 */
    if (m[PERIOD] < 24 * 16) r = r >> 1;
    return limit(place - ((place >> 8) * r >> 8), room * 333);                  /* 1.3 times the room */
}

/* the shift for the picture that a command sent now can still reach, with the factors number k: first those for 30 pictures a second, 1 to 6 late, then
   those for 60, then those that guess from one picture less what the first ones will say.  Two factors in one word of fir, first those for sideways, then up/down */
void rule(int k) {
    int i, x, y, *f;
    f = &fir[k * TAPS];
    x = (keep[k] << 16 >> 16) * (m[HOLDX] >> 8);
    y = (keep[k] >> 16) * (m[HOLDY] >> 8);
    for (i = 0; i < TAPS; i++) {
        k = MOVE + (m[SEEN] - i & 31) * 2;
        x += (i & 1 ? f[i >> 1] >> 16 : f[i >> 1] << 16 >> 16) * m[k];
        y += (i & 1 ? f[TAPS / 2 + (i >> 1)] >> 16 : f[TAPS / 2 + (i >> 1)] << 16 >> 16) * m[k + 1];
    }
    m[SX] = limit(-divide(x, m[GAINX]), ROOMX) * m[TRUST] / 16;         /* a wall or darkness: back to the middle */
    m[SY] = limit(-divide(y, m[GAINY]), ROOMY) * m[TRUST] / 16;
}

/* what the chip really does: whole even points.  A shift that is hardly another one than that of the picture before stays the same */
void round() {
    int h = m[BLOCK + 17] >> 16, l = SHIFT + (m[TICK] - 1 & 63) * 2;
    if (m[STATE] == RUN) {
        if (apart(m[SX], m[l]) < 21) m[SX] = m[l];
        if (apart(m[SY], m[l + 1]) < divide(21 * H, h)) m[SY] = m[l + 1];
    }
    m[SX] = whole(m[SX], W, W) * 16;
    m[SY] = divide(whole(m[SY], h, H) * 16 * H, h);
}

/* a rough shift at once, guessed from one picture less.  When the measuring takes too long this one is shown and not the old one, which looked like a
   jerk.  Of two quick commands for the same picture the chip keeps the later one.  1 = sent */
int rough(int gap) {
    int e = *(int *)CLOCK - *(int *)INTER;
    if (m[STATE] != RUN || gap != 1 || m[NEW] || m[FULL] || !fast() || e >= *(int *)PUBLISH - 1) return 0;
    rule(2 * LATEST + m[LATE] - 1);
    round();
    if (send(m[SX], m[SY]) != QUICK) return 0;
    m[HELDX] = m[SX];
    m[HELDY] = m[SY];
    m[ROUGH]++;
    return 1;
}

/* 0 when this picture can be corrected, else the number of the first condition that is not met */
int why(int adr, int pitch) {
    int k = fits();
    if (!m[FILMING]) return 1;
    if (!m[ON]) return 10;                      /* switched off */
    if (m[WAY] > 2) return 9;
    if (k) return k;
    if (adr < DSP0 || adr > DSP1 - H * 2048) return 5;
    if (pitch < W || pitch > 2048) return 6;
    if (adr & 31 || pitch & 31) return 7;
    if (m[PERIOD] < 14 * 16 || m[PERIOD] > 45 * 16) return 8;
    if (m[PERIOD] < 24 * 16 && m[KNOWN + 1] < 0) return 11;                 /* froze with so many pictures a second */
    return 0;
}

/* for the file on the card: what the camera says while it films, and every 16th point of the picture */
void look(int *p, int adr, int pitch, int k) {
    int i, j, a, v, *o = &m[SNAP];
    for (i = 0; i < 32; i++) o[i] = p[i];
    for (i = 0; i < 20; i++) o[32 + i] = m[BLOCK + i];
    for (i = 0; i < 32; i++) o[64 + i] = p[32 + i];
    o[62] = k;
    o[63] = 1;
    if (k && k < 8) return;                     /* the address may be wrong */
    for (i = 0; i < 68; i++) {
        a = adr + (i * 16 > H - 1 ? H - 1 : i * 16) * pitch;
        drop(a, W / 32, 32);
        for (j = 0; j < 30; j++) {
            v = *(int *)(a + j * 64) & 255;
            v = v | (*(int *)(a + j * 64 + 16) & 255) << 8;
            v = v | (*(int *)(a + j * 64 + 32) & 255) << 16;
            o[96 + i * 30 + j] = v | *(int *)(a + j * 64 + 48) << 24;
        }
    }
}

/* two seconds after the end: notes on the card */
void end() {
    m[FILMING] = 0;
    m[GROWN] = 0;
    m[SX] = m[SY] = m[HELDX] = m[HELDY] = 0;
    if (m[ON]) save(1 + (m[FILMS] - 1) % 6);
    m[COUNT] = 0;
    m[LASTADR] = 0;
}

/* our last command has stopped the chip: file on the card, and the next film is tried in the next way.  It does not count as a film.
   With short pictures (48 to 60 a second) there is no other way: they are left alone from now on.  After the last way the menu's switch goes off */
void froze() {
    m[FREEZES]++;
    save(6 + (m[FREEZES] > 3 ? 3 : m[FREEZES]));
    if (m[FILMING]) m[FILMS]--;
    m[FILMING] = 0;
    m[GROWN] = 0;
    m[COUNT] = 0;
    m[SX] = m[SY] = 0;
    m[LASTADR] = 0;
    m[HOT] = 0;
    m[FROZE] = 1;
    m[STATE] = OFF;
    if (m[PERIOD] < 24 * 16) { m[KNOWN + 1] = -1; return; }
    if (!m[WAY]) slower();
    else m[WAY]++;
    m[BADWAY] = m[WAY];
    if (m[WAY] > 2) { *(int *)SWITCH = ISON - 1; m[CHOICE] = 0; }
}

/* how different are two bands? */
int differ(int *a, int *b) {
    int i, d, s = 0;
    for (i = 0; i < NX; i++) { d = a[i] - b[i]; s += d < 0 ? -d : d; }
    return s >> 6;
}

/* the picture that was measured last time before it was reported: is its last band still the same now that it is? */
void check(int adr, int pitch, int *old) {
    int *f = &m[ASIDE];
    band(adr, pitch, 3, f);
    sharpen(f, f + NX, NX);
    m[SAME] += differ(f, old + 3 * NX);
}

void picture() {
    int *p = (int *)PIC, adr = p[18], pitch = p[20], start = *(int *)CLOCK, gap = p[1] - m[TICK], dx = 0x7FFF, dy = 0x7FFF, *now, *old, *f, *c, k, l, sent;
    m[TICK] = p[1];
    m[HOT] = m[FROZE] = 0;
    k = start - m[MSTIME];
    m[MSTIME] = start;
    if (gap == 1 && k < 100) m[PERIOD] += m[FILMING] ? k - (m[PERIOD] >> 4) : 2 * k - (m[PERIOD] >> 3);
    if (gap != 1) m[MISSED]++;
    if (p[24] != m[LASTFILM]) {                 /* the number of filmed pictures grows while filming; one jump alone is only the camera setting up */
        m[LASTFILM] = p[24];
        if (start - m[GROWMS] > 500) m[GROWN] = 0;
        m[GROWMS] = start;
        m[GROWN]++;
        if (!m[FILMING] && m[GROWN] >= 10) {
            m[FILMING] = 1;
            m[ON] = wanted();                   /* what the menu says now counts for the whole film */
            m[FILMS] += m[ON];
            m[STARTMS] = start;
            m[OPEN] = 0;
            for (k = 0; k < 12; k++) m[WHY + k] = 0;
            for (k = 0; k < SNAPS; k++) m[SNAP + k] = 0;
        }
    }
    if (!m[FILMING] && m[COUNT] >= 1500) m[COUNT] = 0;
    k = why(adr, pitch);
    if (m[FILMING]) {
        if (m[ON] && !m[SNAP + 63] && start - m[STARTMS] > 3000) look(p, adr, pitch, k);
        if (k) m[WHY + k]++;
        else m[OPEN]++;
    }
    if (k) {
        m[STATE] = OFF;
        m[LASTADR] = 0;
        m[TRIES] = 0;
        return;
    }
    if (m[NEW] || m[STATE] == OFF) {            /* the camera has set up filming anew */
        m[NEW] = 0;
        m[STATE] = SETTLE;
        m[TRIES] = 0;
        m[LASTADR] = 0;
        m[SX] = m[SY] = 0;
        m[LATE] = 0;
        m[FAILS] = 0;
        m[HELDX] = m[HELDY] = 0;
        m[FULL] = 12;
        m[BADS] = m[HITS] = m[EARLY] = m[GUESS] = m[LASTREP] = m[WRONG] = 0;
        for (k = 0; k < RINGS * 2; k++) m[RING + k] = 0;
    }
    if (gap > 3 || gap < 1) m[LASTADR] = 0;
    for (k = gap > 63 || gap < 1 ? 63 : gap - 1; k > 0; k--) {      /* pictures that were missed had the shift of the one before */
        m[SHIFT + (m[TICK] - k & 63) * 2] = m[HELDX];
        m[SHIFT + (m[TICK] - k & 63) * 2 + 1] = m[HELDY];
        m[CX + (m[TICK] - k & 63) * 2] = 0x7FFF;
    }
    sent = rough(gap);
    if (m[GUESS] && !guessed(adr, gap)) {       /* what was measured last time was another picture */
        m[LASTADR] = 0;
        m[MOVE + (m[SEEN] & 31) * 2] = m[MOVE + (m[SEEN] & 31) * 2 + 1] = 0;
        if (++m[WRONG] > 8) {                   /* that happens too often: from now on the reported one, which is a picture older */
            m[EARLY] = 0;
            if (m[LATE] && m[LATE] < LATEST) m[LATE]++;
        }
    }
    ring(adr, gap);
    k = adr;
    adr = m[EARLY] ? after(adr) : adr;
    m[GUESS] = m[EARLY] ? adr : 0;
    m[SET] = !m[SET];
    now = &m[SETS + m[SET] * SETSIZE];
    old = &m[SETS + !m[SET] * SETSIZE];
    if (m[EARLY] && m[STATE] == TRY && m[LASTADR] == k) check(k, pitch, old);
    if (adr) {
        sums(adr, pitch, now);
        for (k = 0; k < BANDS; k++) sharpen(now + k * NX, now + ROUGHX + k * (NX / 4), NX);
        for (k = 0; k < STRIPS; k++) sharpen(now + ROWS + k * NY, now + ROUGHY + k * (NY / 4), NY);
    }
    if (adr && m[LASTADR] && m[LASTADR] != adr) {
        dx = moved(now, old, now + ROUGHX, old + ROUGHX, NX);
        f = now + ROWS;
        c = now + ROUGHY;
        if (dx != 0x7FFF && (dx >= TURN || dx <= -TURN)) {       /* the camera turns: look for the same things as last time further to the side */
            f = &m[ASIDE];
            c = f + STRIPS * NY;
            strips(adr, pitch, f, limit((dx + 32 >> 6) * 4, FAR));
            for (k = 0; k < STRIPS; k++) sharpen(f + k * NY, c + k * (NY / 4), NY);
            m[TURNS]++;
        }
        dy = moved(f, old + ROWS, c, old + ROUGHY, NY);
        if (m[EARLY] && m[STATE] == TRY) m[NEXT] += differ(now + 3 * NX, old + 3 * NX);
    }
    m[LASTADR] = adr;
    if (dx == 0x7FFF || dy == 0x7FFF) { dx = dy = 0x7FFF; m[BLIND]++; }
    k = m[TICK] & 63;
    m[CX + k * 2] = gap == 1 ? dx : 0x7FFF;
    m[CX + k * 2 + 1] = dy;
    m[SEEN]++;
    m[TRIES]++;
    if (m[BADS]) m[BADS]--;
    if (m[STATE] == SETTLE) {
        if (m[TRIES] > 30) {
            m[STATE] = TRY;
            m[TRIES] = 0;
            m[SAME] = m[NEXT] = 0;
            m[EARLY] = m[HITS] >= 16 && !m[NOEARLY];
            m[LASTADR] = 0;
        }
    } else if (m[STATE] == TRY) {
        l = m[KNOWN + (m[PERIOD] < 24 * 16)] - m[EARLY];                    /* the lateness, when it is known: then no shaking is needed */
        if (l > LATEST) l = 0;
        if (m[TRIES] > (l > 0 ? 12 : TRIAL) && m[EARLY] && m[SAME] > m[NEXT] >> 1) {      /* the newer picture was not finished yet, or an old one: again without it */
            m[EARLY] = 0;
            m[NOEARLY] = 1;
            m[LASTADR] = 0;
            m[TRIES] = 0;
        } else if (m[TRIES] > (l > 0 ? 12 : TRIAL)) {
            if (l > 0) { m[LATE] = l; m[GAINX] = m[GAINY] = m[KNOWNGAIN]; }
            else {
                m[LATE] = learn();
                if (m[LATE]) { m[KNOWN + (m[PERIOD] < 24 * 16)] = m[LATE] + m[EARLY]; m[KNOWNGAIN] = m[GAINX]; }
                else m[FAILS]++;
            }
            m[SX] = m[SY] = 0;
            m[TRIES] = m[DOUBT] = 0;
            m[STATE] = m[LATE] ? RUN : m[FAILS] >= 3 ? STOPPED : SETTLE;
            for (k = 0; k < 64; k++) m[MOVE + k] = 0;
            m[HOLDX] = m[HOLDY] = 0;
            m[TRUST] = 16;
        } else if (l < 1) {                     /* a small known shake, 6 points to and fro */
            m[SEED] = m[SEED] * 1103515245 + 12345;
            m[SX] = m[SEED] >> 20 & 1 ? STEP : -STEP;
            m[SY] = m[SEED] >> 24 & 1 ? STEP : -STEP;
        }
    } else if (m[STATE] == RUN) {
        doubt();
        l = m[TICK] - m[LATE];
        k = MOVE + (m[SEEN] & 31) * 2;
        m[k] = m[k + 1] = 0;
        m[TRUST] = dx == 0x7FFF ? (m[TRUST] < 2 ? 0 : m[TRUST] - 2) : m[TRUST] > 15 ? 16 : m[TRUST] + 1;
        if (dx != 0x7FFF) {                     /* without our own shift: what the camera itself did */
            m[k] = limit(dx - (m[GAINX] * (m[SHIFT + (l & 63) * 2] - m[SHIFT + (l - gap & 63) * 2]) >> 8), CUT);          /* what is quicker is a turn */
            m[k + 1] = limit(dy - (m[GAINY] * (m[SHIFT + (l & 63) * 2 + 1] - m[SHIFT + (l - gap & 63) * 2 + 1]) >> 8), CUT);
        }
        m[HOLDX] = follow(m[HOLDX], m[k], ROOMX);
        m[HOLDY] = follow(m[HOLDY], m[k + 1], ROOMY);
        rule((m[PERIOD] < 24 * 16 ? LATEST : 0) + m[LATE] - 1);
    }
    round();
    k = m[SX];
    l = m[SY];
    if (sent && k == m[HELDX] && l == m[HELDY]) m[HOW] = QUICK;              /* the rough one was right */
    else m[HOW] = intime() ? send(k, l) : NONE;
    if (m[HOW] != QUICK && (m[HOW] != WHOLE || fast())) { m[SX] = m[HELDX]; m[SY] = m[HELDY]; }      /* nothing new for the picture that a quick one reaches */
    if (m[HOW] == QUICK || m[HOW] == WHOLE) { m[HELDX] = k; m[HELDY] = l; }
    k = m[TICK] & 63;
    m[SHIFT + k * 2] = m[SX];
    m[SHIFT + k * 2 + 1] = m[SY];
    note(dx, dy, start);
}

/* what the task does each time it wakes up */
void turn() {
    int k, *p = (int *)PIC;
    choice();
    if (p[1] != m[TICK]) picture();
    k = *(int *)CLOCK - m[MSTIME];
    if (m[HOT] && k > 3000) froze();            /* no picture since our last command, and nothing new from the camera itself */
    else if (m[FILMING] && *(int *)CLOCK - m[GROWMS] > 1500 && !(m[HOT] && k > 500)) end();
}

/* the task */
void task() {
    while (1) {
        if (sys(F_WAIT, 1, 60, 0, 0, 0, 0)) sys(F_SLEEP, 20, 0, 0, 0, 0, 0);
        m[LOOPS]++;
        turn();
    }
}

/* the file of an earlier time: the menu's choice and what was found out then.  Without it, or when something in it is wrong: on, and what the real camera showed */
void remember() {
    int k, *b = &m[BOOK];
    m[CHOICE] = 1;
    m[KNOWN] = KNOWN30;
    m[KNOWNGAIN] = -284;
    setname(&m[VOTE]);
    k = sys(F_LOAD, (int)&m[VOTE], 32, (int)b, 0, 0, 0);
    if (!k && (b[0] | 1) == ISON && b[7] == b[0] + b[1] + b[2] + b[3] && b[1] >= 0 && b[1] < 4 && b[2] >= 0 && b[2] <= LATEST + 1 && b[3] >= -1 && b[3] <= LATEST + 1) {
        m[CHOICE] = b[0] & 1;
        m[WAY] = m[BADWAY] = m[FREEZES] = b[1];
        m[KNOWN] = b[2] + (b[2] && b[1]);
        m[KNOWN + 1] = b[3];
    }
    page(b);
}

/* called once by the loader on the card, base = where it put this program.  0 = running */
int main(int base) {
    int k, t, *h = (int *)base, *code = (int *)CALL;
    t = (int)&h[4];
    if (sys(F_GET, t, t + 4, WORDS * 4, 32, 1, 0) < 0) return 2;
    ((int *)JUMP)[1] = h[2];
    home = base;
    h = (int *)h[4];
    for (k = 0; k < WORDS; k++) h[k] = 0;
    h[MAGIC] = 0x42415453;
    h[VERSION] = 60;
    h[SEED] = 20261228;
    h[PERIOD] = 33 * 16;
    m = h;
    remember();
    t = (int)&h[VOTE];                          /* what the camera wants to know about a task */
    h[VOTE] = 2;
    h[VOTE + 1] = 0;
    h[VOTE + 2] = ((int *)base)[1];
    h[VOTE + 3] = 100;
    h[VOTE + 4] = 4096 * 4 - 4;
    h[VOTE + 5] = (int)&h[STACK];
    if (sys(F_TASK, t, 0, 0, 0, 0, 0) <= 0) return 3;
    code[0] = ((int *)base)[3];
    sys(base + 64, CALL, 0, 0, 0, 0, 0);
    *(int *)SWITCH = h[BOOK];                   /* from now on the menu shows the switch */
    return 0;
}
