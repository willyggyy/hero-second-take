/* Pages that follow the finger, for the GoPro HERO+ LCD, firmware HD3.21.02.00 only.  card.py makes the card file out of it.
   touch() stands before the camera's own touch function, flip() before the one that brings a drawn picture to the screen, beep() before the click.
   A finger that moves up or down on a settings page: the page that is on the screen is kept (A), the camera's own menu turns the page and draws
   the new one (B) without it being shown, and until the finger has gone and everything has come to rest the screen shows A and B next to each
   other, moved by as much as the finger moved.  Going back: the camera's own menu turns the page back.
   On the main screen a finger brings in a whole page from the side it comes from: left = settings of the mode, right = mode menu, up = playback,
   down = settings of the camera.  To the right on a settings page = back, to the left on the mode menu = close.  While the finger moves, the camera is
   told nothing: what slides in is a copy from the card (covers.py).  Only when the finger lets go far enough the camera gets the same message as from a
   tap on its own button, and its own page takes the place of the copy as soon as it is there.  Nothing of this while the camera records.
   In the mode menu the fifth tile, which the camera has but does not show, has two halves: the switch of the stabiliser, and the filter, a tap goes to
   the next one, a long press back to the camera's own colours.  A small task of its own (wear) reads the colours from the card.
   The screen stands on its side in memory: 320 lines of 240 points, point 0 is the bottom edge, 256 bytes from line to line. */

enum {
    F_TOUCH = 0xC0414CAB, F_SEND = 0xC0379EA1, F_SHOW = 0xC01807CD, F_SLEEP = 0xC028D129, F_COPY = 0xC029610C, F_GET = 0xC0298F93, F_COLOURS = 0xC0370BCD, COLOURS = 0xC05C5F3A,
    F_LOAD = 0xC028FEE1, F_OFF = 0xC02960B0, F_ON = 0xC02960C0,
    PLACEWORD = 0xC04A3F30,                          /* 0x4006: the menu reads its pictures from the camera, 0x3006: from d:\\resource */
    NAME = 0xC0E09FE8, INDEX = 0xC0E0A030, PICTURES = 1380,      /* once the menu runs: name of the file, where its index is */
    CLOCK = 0xC07EEFF8,                              /* milliseconds */
    SCREEN = 0xC0A449A4,                             /* 16 bytes for each screen: address, bytes from line to line */
    AREAS = 0xC0801740, AREACOUNT = 0xC0801708,      /* what can be touched: 7 words each: number, ?, top, bottom, left, right */
    PAGE = 0xC05BD2D8,                               /* which part of the menu gets the touches */
    F_BEEP = 0xC03D210B,                             /* the click and the light at a touch */
    TOP = 0xC0877EB4, EXTRA = 0xC0877EC4, CHOSEN = 0xC0877E94, ROWS = 0xC082B2DC,    /* a list: first row on the screen, 1 = the last row is "back", chosen row, number of rows */
    OTHER1 = 0xC0878BF4, OTHER2 = 0xC082B2F4,        /* not 0: a list that the camera turns in another way */
    F_ALL = 0xC0376A35, F_REFRESH = 0xC0369E15, ELEMENTS = 0xC079F8F0,      /* everything has to be drawn again; draw */
    F_SEEN = 0xC037702D, F_HIDDEN = 0xC0377077, GROUND = 383,      /* show and hide a part of a page; the ground of the settings */
    BUSY = 0xC0E0A10C,                               /* what the menu reads at the moment: a file's index (first word not 0), a picture (second word its number, 0 after it) */
    STEADY = 0xC0404260, STEADYOFF = 0x53544230,     /* the switch that the stabiliser (../stabiliser-card) shares with this program: its lowest bit, 1 = on */
    TILE = 0xC07A2F08, SWITCHOFF = 652,              /* the fifth tile of the mode menu: pictures and places; pictures of a switch: off, off and pressed, on, on and pressed */
    PRESSED = 360, PRESSED2 = 1264, SPLIT = 110,     /* the wide tile with a finger on its left and on its right half; where the halves meet */
    F_TASK = 0xC0237749, F_OPEN = 0xC0299659, F_WRITE = 0xC0299A57, F_CLOSE = 0xC0299809, T_WB = 0xC015674C,
    F_ANEW = 0xC030B181,                             /* the camera works out all its colour and light tables again with the next picture */
    CUBESET = 0xC05C4B08,                            /* the set of colour cubes in memory: photos, films.  The camera reads its own from the ROM again only when it wants another set */
    SCENES = 0xC0A99980, EFFECTS = 0xC0A99A60,       /* which set each of 39 scenes and 24 effects wants: 0, 1, or 255 = the usual one, 0 */
    STACK = 16384, LOOKMARK = 0x4B4F4F4C,
    JUMP = 0xC0377360, CALL1 = 0xC03BAAA8, CALL2 = 0xC043F7C8, CALL3 = 0xC041599C, CALL4 = 0xC04159E0, CALL5 = 0xC04159FC,
    MAINPAGE = 0xC05C4DA4,                           /* number of the main screen, as in the upper half of the word PAGE */
    MODE = 0xC0A99E4F,                               /* 0 video, 3 photo, 4 burst, 5 time lapse */
    STATE = 0xC082B584, FLAGS = 0xC082B5E6, SWITCHING = 0xC05C58C8, DEAF = 0xC0A99E9C, SETTINGS = 0xC082F6AC,      /* what the camera itself asks before it takes a tap (0xC026E79A) and before it starts playback (0xC02A159E) */
    DEPTH = 0xC0877E98,                              /* how many pages deep the settings are */
    LEFT = 1, RIGHT, UP, DOWN, BACK, SHUT,           /* the ways of a whole page */
    MARK = 0x334E454D,                               /* first word of menu3.bin */
    PITCH = 256, LINES = 320, FRAME = PITCH * LINES,
    BAR = 42, LIST = 240 - BAR,                      /* the bar at the top stays, the list below it moves */
    START = 12, FAR = 60, AWAY = 400
};
enum { IDLE, PASS, WAIT, DRAG, DONE, SHEET };

int home;                       /* where this program stands in memory */
int want;                       /* 0: only the new look, 1: a swipe turns the page, 2: the page follows the finger */
int state, x0, y0, tdown;          /* the finger */
int ya, ta, yb, tb;             /* where it was a moment ago */
int frames, memory, slot;       /* our own pictures: number, address, the one shown last */
int hold;                       /* the camera's own pictures are not shown at the moment */
int last, screen, flips, tflip; /* the camera's newest picture, on which screen, how many there were, when */
int first, way, more, off;      /* flips at the start, 4 = down, 5 = up, there is such a page, by how much the page is moved */
int turned, silent, tturn;      /* pages that a swipe has turned, for how many of them the click was left out, when the last one was */
int ttap, xtap, ytap;           /* the last tap: when and where.  A second one close to it goes to the camera at once: two taps have a meaning on the main screen */
int zone, dir;                  /* where the finger came down (see scene), which way a whole page goes, 0 = pages of a list */
int covers, cover;              /* menu3.bin in memory; the page from it that is shown, -1: nothing but the camera's live picture */
int fresh;                      /* the camera's own new page, 0 as long as it is not there */
int stage, sent, before, seen;  /* 1: the mode menu has to come first, 2: the camera was told; when, what its page was then, when that changed */
unsigned char shade[8] = { SHADE };
int tile;                       /* the finger is on the wide tile: 1 stabiliser, 2 filter */
int look, worn, kept, wearing;  /* the filter: wanted, in the camera's memory, in the file on the card; the task for it is there */
int lookfile[4] = { 0x6C5C3A64, 0x306B6F6F, 0x6E69622E, 0 };        /* d:\look0.bin */
int lookset[3] = { 0x6C5C3A64, 0x2E6B6F6F, 0x00746573 };             /* d:\look.set */
int note[2], tworn;

int now(void) { return *(int *)CLOCK; }
void clean(int a, int n) { sys(home + 32, a & ~31, (n + 31) >> 5, 0, 0, 0, 0); }
int original(int kind, int x, int y) { return sys(F_TOUCH, 0, kind, 0, x, y, 0); }
void show(int a) { sys(F_SHOW, 0, a, screen, 0, 0, 0); }

/* stands before the camera's function that tells the chip which picture to show */
int flip(int a, int picture, int which) {
    int r = 0;
    if ((*(int *)(SCREEN + 16 * which + 4) & 0xFFFF) == PITCH) { last = picture; screen = which; tflip = now(); flips++; }
    if (!hold || which != screen) r = sys(F_SHOW, a, picture, which, 0, 0, 0);
    return r;
}

int byte(int a) { return *(unsigned char *)a; }

int area(int number) {
    int i, *p = (int *)AREAS;
    for (i = 0; i < *(int *)AREACOUNT && i < 42; i++) if (p[7 * i] == number) return (int)&p[7 * i];
    return 0;
}

/* only a settings page has the leave button in this corner */
int list(void) {
    int *p = (int *)area(6);
    return p && p[2] <= 0 && p[3] > 36 && p[3] < 48 && p[4] <= 0 && p[5] > 120 && p[5] < 140;
}

/* the camera clicks at every page it turns: not for a swipe */
int beep(int a, int b, int c, int d) {
    if (silent != turned && now() - tturn < 1500) { silent++; return 0; }
    silent = turned;                                 /* a message that came too late to turn a page did not click */
    return sys(F_BEEP, a, b, c, d, 0, 0);
}

/* the camera goes from the last page to the first one and back (0xC02AB78A, 0xC02AB7F4): here a list has two ends.
   A list of three rows has row 0 at the top of both its pages; on the first one, below the title, only row 0 or 1 can be the chosen one */
int end(int which) {
    int n = *(int *)ROWS - (*(int *)EXTRA == 1), top = *(int *)TOP, chosen = *(int *)CHOSEN;
    if (*(int *)OTHER1 || *(int *)OTHER2) return 0;
    if (which == 5) return top == 0 && chosen < 2;
    return chosen == n - 1 || (top ? top + 3 : 2) >= n;
}

void turn(int which) {
    int p = *(int *)PAGE;
    first = flips;
    turned++; tturn = now();
    sys(F_SEND, 0xD8800000 | which, p, 322 << 16 | 242, 0, 0, 0);
    sys(F_SEND, 0xD8800300 | which, p, 322 << 16 | 242, 0, 0, 0);
}

/* the stabiliser's switch: 1 on, 0 off, also if there is no stabiliser.  The tile gets the pictures for it and
   the name of the filter, the camera draws them */
int steady(void) {
    int v = *(int *)STEADY, *t = (int *)TILE;
    v = (v & ~1) == STEADYOFF ? v & 1 : 0;
    t[4] = SWITCHOFF + 2 * v; t[5] = SWITCHOFF + 1 + 2 * v;
    t[7] = LOOK0 + 2 * look; t[8] = LOOK0 + 1 + 2 * look;
    return v;
}

/* until the camera has drawn and nothing new has come for a moment, half a second at the most */
void settle(void) {
    int t = now();
    while (now() - t < 500 && (flips == first || now() - tflip < 40)) sys(F_SLEEP, 10, 0, 0, 0, 0, 0);
}

/* 1 the main screen, 2 its mode menu, 3 a page of the settings, 0 anything else: also while the camera records, because then nothing can be touched */
int scene(void) {
    int n = *(int *)AREACOUNT;
    if (*(int *)PAGE >> 16 == *(int *)MAINPAGE) return n == 2 && area(1) ? 1 : n == 8 && area(7) ? 2 : 0;
    return list() ? 3 : 0;
}

/* does the main screen take touches now (0xC026E79A), may playback start (0xC02A159E): asked in the same way as the camera does it */
int ready(void) { return byte(*(int *)SETTINGS + 178) && !byte(DEAF); }
int playable(void) {
    int s = byte(STATE + 2);
    return !(byte(FLAGS) & 3) && !(byte(SWITCHING) & 64) && (s == 0 && *(int *)(STATE + 76) || s == 1 && byte(STATE) == 1);
}

/* changes with every page that the camera goes to */
int mark(void) { return (*(int *)PAGE ^ *(int *)DEPTH << 8) * 64 + *(int *)AREACOUNT; }

void send(int m) { sys(F_SEND, m, *(int *)PAGE, 322 << 16 | 242, 0, 0, 0); }

void tell(int m) {
    before = mark(); seen = 0; first = flips; sent = now(); stage = 2;
    send(m);
}

/* is the camera's own new page on the screen that nobody sees: other places to touch, and drawn since then */
int arrived(void) {
    if (stage == 1) {                                /* the button for the camera's settings is in the mode menu */
        if (scene() == 2) tell(0xD8800306);
        return 0;
    }
    if (mark() == before || !*(int *)AREACOUNT) return 0;
    if (!seen) { seen = now(); first = flips; }
    return flips != first ? now() - tflip >= 40 : now() - seen > 400;
}

/* the finger has let go: the camera hears what it hears at a tap on its own button.  0: it is not in the state for it any more */
int act(void) {
    int w = dir;
    if (scene() != zone || zone < 3 && !ready() || w == UP && !playable()) return 0;
    if (w == BACK) { turned++; tturn = now(); send(0xD8800006); }
    tell(w == LEFT ? 0xD8800301 : w == RIGHT || w == DOWN ? 0xD8800300 : w == UP ? 0xD880022A : w == SHUT ? 0xD8800304 : 0xD8800306);
    if (w == DOWN) stage = 1;
    return 1;
}

void line(int to, int from, int n) { if (n > 0) sys(F_COPY, to, from, n, 0, 0, 0); }

void fill(int to, int n) {
    unsigned char *p = (unsigned char *)to, c = *(unsigned char *)(memory + LIST);      /* the ground between bar and first row */
    while (n-- > 0) *p++ = c;
}

/* old page and new page, moved by off: more than 0 = upwards */
void frame(void) {
    int l, d, a = memory, b = more && flips != first ? last : 0, t;
    slot = slot + 1 < frames ? slot + 1 : 1;
    t = memory + slot * FRAME;
    d = off < 0 ? -off : off;
    if (b) clean(b, FRAME);
    for (l = 0; l < LINES; l++) {
        if (off >= 0) {
            line(t + d, a, LIST - d);
            if (b) line(t, b + LIST - d, d); else fill(t, d);
        } else {
            line(t, a + d, LIST - d);
            if (b) line(t + LIST - d, b, d); else fill(t + LIST - d, d);
        }
        line(t + LIST, a + LIST, 240 - LIST);
        t += PITCH; a += PITCH;
        if (b) b += PITCH;
    }
    t = memory + slot * FRAME;
    clean(t, FRAME);
    show(t);
}

void colour(int to, int n, int c) {
    unsigned char *p = (unsigned char *)to;
    while (n-- > 0) *p++ = c;
}

/* n points of line l of the new page: the camera's own if it is there, else the copy from the card */
void part(int to, int l, int from, int n) {
    unsigned char *p, *t = (unsigned char *)to;
    int k, c;
    if (fresh) { line(to, fresh + l * PITCH + from, n); return; }
    if (cover < 0 || !covers) { colour(to, n, cover < 0 ? 0 : BLACK); return; }
    p = (unsigned char *)(covers + 16 + 2 * (LINES * cover + l));
    p = (unsigned char *)(covers + ((int *)covers)[2] + 2 * (p[0] | p[1] << 8));
    while (n > 0) {
        k = *p++ + 1; c = *p++;
        if (from >= k) { from -= k; continue; }
        k -= from; from = 0;
        if (k > n) k = n;
        n -= k;
        while (k-- > 0) *t++ = c;
    }
}

/* the shadow of the upper page: only where the live picture is to be seen */
void dark(int to, int n, int c) {
    unsigned char *p = (unsigned char *)to;
    for (; n-- > 0; p++) if (!*p) *p = c;
}

/* a whole page over another one.  off: how far, 0 = not yet, LINES or 240 = all the way.  The lower page goes a quarter of the way */
void sheet(void) {
    int l, e, k, d = off, a = memory, s, t;
    slot = slot + 1 < frames ? slot + 1 : 1;
    t = memory + slot * FRAME;
    for (l = 0; l < LINES; l++) {
        if (dir == UP) {
            part(t, l, 240 - d, d);
            line(t + d, a + d - (d >> 2), 240 - d);
            for (k = 0; d && k < 8 && d + k < 240; k++) dark(t + d + k, 1, shade[k]);
        } else if (dir == DOWN) {
            part(t + 240 - d, l, 0, d);
            line(t, a + (d >> 2), 240 - d);
            for (k = 0; d && k < 8 && d + k < 240; k++) dark(t + 239 - d - k, 1, shade[k]);
        } else {
            e = dir == LEFT || dir == SHUT ? l - LINES + d : d - 1 - l;          /* 0 and more: inside what has come in or what has become free, counted from the edge */
            s = dir == RIGHT || dir == BACK ? -1 : 1;
            if (dir == LEFT || dir == RIGHT) {
                if (e >= 0) part(t, dir == LEFT ? e : LINES - 1 - e, 0, 240);
                else { line(t, a + s * (d >> 2) * PITCH, 240); if (d && e >= -8) dark(t, 240, shade[-1 - e]); }
            } else {
                if (e < 0) line(t, a + s * d * PITCH, 240);
                else { part(t, l - s * (LINES - d >> 2), 0, 240); if (d < LINES && e < 8) dark(t, 240, shade[e]); }
            }
        }
        t += PITCH; a += PITCH;
    }
    t = memory + slot * FRAME;
    clean(t, FRAME);
    show(t);
}

/* the camera's own pictures again */
void release(void) {
    int a;
    hold = 0;
    do { a = last; show(a); } while (a != last);
}

void glide(int to) {
    int d;
    while (off != to) {
        d = to - off;
        off += d > 3 ? d * 3 >> 3 : d < -3 ? -(-d * 3 >> 3) : d;
        if (dir && stage && arrived()) { fresh = last; clean(fresh, FRAME); }
        if (dir) sheet(); else frame();
        sys(F_SLEEP, 16, 0, 0, 0, 0, 0);
    }
}

void begin(int y) {
    way = y < y0 ? 4 : 5;
    more = area(way) && !end(way);
    y0 = y; ya = yb = y; ta = tb = now(); off = 0;
    if (want < 2 || frames < 2 || !last) {           /* no memory for pictures: just turn the page */
        if (more) turn(way);
        state = DONE;
        return;
    }
    clean(last, FRAME);                              /* what the chip itself has drawn must not be read from the cache */
    sys(F_COPY, memory, last, FRAME, 0, 0, 0);
    slot = 0;
    frame();
    hold = 1;
    if (more) turn(way);
    state = DRAG;
}

void follow(int y) {
    int d = y0 - y;
    if (now() - tb > 40) { ya = yb; ta = tb; yb = y; tb = now(); }
    if (way == 4 && d < 0 || way == 5 && d > 0) d = 0;
    if (!more) d = d * 5 >> 4;                       /* the last page gives way a little and comes back */
    off = d > LIST ? LIST : d < -LIST ? -LIST : d;
    frame();
}

void finish(int y) {
    int d = way == 4 ? off : -off, v = way == 4 ? ya - y : y - ya;
    if (more && (d > FAR && v > -4 || d > START && v * 4 > now() - ta)) {      /* far enough, or fast enough: a quarter of a point in a millisecond */
        glide(way == 4 ? LIST : -LIST);
        settle();
    } else {
        glide(0);
        if (more) { settle(); turn(9 - way); settle(); }
    }
    release();
}

/* a whole page begins to move */
void slide(int w, int x, int y) {
    int m = byte(MODE);
    m = m == 3 ? 1 : m == 4 ? 2 : m == 5 ? 3 : 0;
    dir = w; x0 = x; y0 = y; ya = yb = 0; ta = tb = now(); off = fresh = stage = 0;
    cover = w == LEFT ? m : w == DOWN ? 4 : w == RIGHT ? 5 + m + 4 * steady() : w == UP ? 13 : w == BACK && *(int *)DEPTH > 1 ? 14 : -1;
    if (want < 2 || frames < 2 || !last) {           /* no memory for pictures: just go there */
        if (act()) while (stage == 1 && now() - sent < 800) { arrived(); sys(F_SLEEP, 5, 0, 0, 0, 0, 0); }
        dir = stage = 0; state = DONE;
        return;
    }
    clean(last, FRAME);
    sys(F_COPY, memory, last, FRAME, 0, 0, 0);
    slot = 0;
    sheet();
    hold = 1;
    state = SHEET;
}

int along(int x, int y) { return dir == LEFT || dir == SHUT ? x0 - x : dir == RIGHT || dir == BACK ? x - x0 : dir == UP ? y0 - y : y - y0; }

void carry(int x, int y) {
    int d = along(x, y), n = dir == UP || dir == DOWN ? 240 : LINES;
    if (now() - tb > 40) { ya = yb; ta = tb; yb = d; tb = now(); }
    off = d < 0 ? 0 : d > n ? n : d;
    sheet();
}

void drop(int x, int y) {
    int d = along(x, y), n = dir == UP || dir == DOWN ? 240 : LINES, v = d - ya;
    if ((d > n >> 2 && v > -4 || d > START && v * 4 > now() - ta) && act()) {
        glide(n);
        while (!arrived() && now() - sent < (mark() == before ? 800 : 2500)) sys(F_SLEEP, 10, 0, 0, 0, 0, 0);
        if (mark() == before) { fresh = 0; glide(0); }       /* the camera stays where it is: no card, for example */
    } else glide(0);
    dir = stage = 0;
    release();
}

int inside(int x, int y) {
    int *p = (int *)area(4);
    return p && y >= p[2] && y <= p[3] && x >= p[4] && x <= p[5];
}

int half(int x, int y) { return !inside(x, y) ? 0 : x < SPLIT ? 1 : 2; }

/* the camera hears of the finger.  Its fifth tile would close the mode menu when the finger goes up: here it turns the stabiliser on or off or takes
   the next filter, and the camera hears that the finger went up beside all tiles; it draws the menu again then */
int pass(int kind, int x, int y) {
    int *t = (int *)TILE;
    if (kind == 1) {
        steady();
        tile = scene() == 2 ? half(x, y) : 0;
        t[2] = tile == 2 ? PRESSED2 : PRESSED;       /* only the half under the finger lights up */
        if (tile == 1) t[8] = t[7];
        if (tile == 2) t[5] = t[4];
    }
    if (kind != 4 || !tile) return original(kind, x, y);
    if (half(x, y) == tile) {
        if (tile == 1) { if ((*(int *)STEADY & ~1) == STEADYOFF) *(int *)STEADY ^= 1; }
        else if (wearing) look = now() - tdown > 700 || look + 1 >= LOOKS ? 0 : look + 1;
    }
    tile = 0;
    steady();
    return original(4, AWAY, AWAY);
}

/* a filter goes into the camera's memory: ten colour cubes in one file, for films and for photos.  Without the file nothing is changed */
int dress(int n) {
    int i, r, *p = (int *)SCENES, *q = (int *)EFFECTS, *s = (int *)CUBESET;
    lookfile[1] = 0x006B6F6F | n + 48 << 24;
    r = sys(F_LOAD, (int)lookfile, CUBEBYTES, CUBES, 0, 0, 0);
    if (r) return r;
    for (i = 0; i < 39; i++) if (p[i] == 1) p[i] = 0;                /* from now on the camera never wants its other set, which would take the place of the filter */
    for (i = 0; i < 24; i++) if (q[i] == 1) q[i] = 0;
    s[0] = s[1] = 0;
    sys(F_ANEW, 0, 0, 0, 0, 0, 0);
    return 0;
}

/* the filter of the last time */
void remember(void) {
    if (!sys(F_LOAD, (int)lookset, 8, (int)note, 0, 0, 0) && note[0] == LOOKMARK && note[1] > 0 && note[1] < LOOKS) look = kept = note[1];
}

/* puts on what the menu wants, and keeps it on the card for the next start when nobody has tapped for a moment */
void change(void) {
    int f, n = look;
    if (n != worn || worn && (*(int *)CUBESET || *(int *)(CUBESET + 4))) {
        if (!dress(n)) worn = n;
        else {                                       /* no such file, or no card */
            if (look == n) look = worn;
            if (n == worn || dress(worn)) sys(F_SLEEP, 2000, 0, 0, 0, 0, 0);           /* a file that ends too early has left something behind */
        }
        tworn = now();
    } else if (worn != kept && now() - tworn > 1500) {
        kept = worn;
        note[0] = LOOKMARK; note[1] = worn;
        f = sys(F_OPEN, (int)lookset, T_WB, 0, 0, 0, 0);
        if (f) { sys(F_WRITE, (int)note, 4, 2, f, 0, 0); sys(F_CLOSE, f, 0, 0, 0, 0, 0); }
    }
}

/* the task */
void wear(void) {
    remember();
    while (1) { change(); sys(F_SLEEP, 50, 0, 0, 0, 0, 0); }
}

void wardrobe(int task) {
    int i, p, t[6];
    if (sys(F_GET, (int)&i, (int)&p, STACK, 32, 1, 0) < 0) return;
    t[0] = 2; t[1] = 0; t[2] = task; t[3] = 100; t[4] = STACK - 4; t[5] = p;
    wearing = sys(F_TASK, (int)t, 0, 0, 0, 0, 0) > 0;
}

int touch(int finger, int kind, int zero, int x, int y) {
    int d, e;
    if (finger) return sys(F_TOUCH, finger, kind, zero, x, y, 0);
    if (state == IDLE) {
        if (kind == 4) return pass(kind, x, y);
        state = PASS; tdown = now();
        zone = scene();
        if (zone == 3 ? y >= BAR : zone && ready() && !(now() - ttap < 250 && (x - xtap) * (x - xtap) + (y - ytap) * (y - ytap) < 3600)) { state = WAIT; x0 = x; y0 = y; return 0; }
    }
    if (state == PASS) {
        if (kind == 4) state = IDLE;
        return pass(kind, x, y);
    }
    if (state == WAIT) {
        d = y - y0; e = x - x0;
        if (d > START || d < -START || e > START || e < -START) {
            if ((e < 0 ? -e : e) > (d < 0 ? -d : d)) {
                if (zone == 1) slide(e < 0 ? LEFT : RIGHT, x, y);
                else if (zone == 2 && e < 0) slide(SHUT, x, y);
                else if (zone == 3 && e > 0) slide(BACK, x, y);
                else state = DONE;
            } else if (zone == 1 && (d > 0 || playable())) slide(d < 0 ? UP : DOWN, x, y);
            else if (zone == 3) begin(y);
            else state = DONE;
        } else if (kind == 4 || now() - tdown > 300) {    /* a tap: the camera's menu hears of it only now */
            pass(1, x0, y0);
            state = PASS;
            if (kind == 4) { sys(F_SLEEP, 40, 0, 0, 0, 0, 0); state = IDLE; pass(4, x0, y0); ttap = now(); xtap = x0; ytap = y0; }
        }
    } else if (state == DRAG && kind != 4) follow(y);
    else if (state == SHEET && kind != 4) carry(x, y);
    if (kind == 4) {
        if (state == DRAG) finish(y);
        else if (state == SHEET) drop(x, y);
        state = IDLE;
    }
    return 0;
}

/* a call in the camera's 16-bit code, which stands across two words, gets another target */
void call(int at, int first_, int second) {
    int *p = (int *)at;
    p[0] = p[0] & 0xFFFF | first_ << 16;
    p[1] = p[1] & 0xFFFF0000 | second;
    clean(at, 8);
    sys(home + 64, at, 0, 0, 0, 0, 0);
    sys(home + 64, at + 4, 0, 0, 0, 0, 0);
}

/* the menu takes its pictures from the card from now on, whether it has started already or not.  Without the right file nothing is changed.
   The menu keeps every picture that it has read once (mark in the third word): those have to be read again */
int pictures(int last_) {
    unsigned char *to = (unsigned char *)NAME, *name = "D:\\resource\\bitmaps.bin";
    int i, t, q, *n, *o;
    if (sys(F_GET, (int)&q, (int)&t, 32 + 16 * PICTURES, 32, 1, 0) < 0) return 0;
    if (sys(F_LOAD, (int)name, 32 + 16 * PICTURES, t, 0, 0, 0)) return 0;
    n = (int *)(t + 32);
    if (n[4 * PICTURES - 4] != last_) return 0;
    *(int *)PLACEWORD = 0x3006;
    if (to[0] == 'Z') {
        o = *(int **)*(int *)INDEX;
        for (i = 0; i < 60; i++) {
            sys(F_OFF, 0, 0, 0, 0, 0, 0);
            if (!*(int *)BUSY && *(unsigned *)(BUSY + 4) - 1 >= PICTURES - 1) break;      /* an old address may stand in the second word after the start */
            sys(F_ON, 0, 0, 0, 0, 0, 0);
            sys(F_SLEEP, 5, 0, 0, 0, 0, 0);
        }
        sys(F_OFF, 0, 0, 0, 0, 0, 0);
        for (i = 0; i < 24; i++) to[i] = name[i];
        for (i = 0; i < 4 * PICTURES; i += 4) { o[i] = n[i]; o[i + 1] = n[i + 1]; o[i + 2] &= 0xFFFF0000; }
        sys(F_ON, 0, 0, 0, 0, 0, 0);
    }
    return 1;
}

/* a menu that is on the screen already is drawn again with the new pictures, places and colours */
void redraw(void) {
    if (*(unsigned char *)NAME != 'D') return;
    sys(F_ALL, 2, *(int *)(*(int *)ELEMENTS + 4), 0, 0, 0, 0);          /* the value that is there already */
    sys(F_REFRESH, 0, 0, 0, 0, 0, 0);
}

void hooks(int *h) {
    int i, *j = (int *)JUMP;
    char *name = "D:\\menu3.bin";
    if (want > 1) {
        for (frames = 3; frames > 1; frames--) if (sys(F_GET, (int)&i, (int)&memory, frames * FRAME, 32, 1, 0) >= 0) break;
        if (frames < 2) frames = 0;
        if (!frames || sys(F_GET, (int)&i, (int)&covers, h[27], 32, 1, 0) < 0) covers = 0;
        else if (sys(F_LOAD, (int)name, h[27], covers, 0, 0, 0) || *(int *)covers != MARK || ((int *)covers)[3] != h[27]) covers = 0;       /* black pages then */
    }
    j[0] = 0xE51FF004; j[1] = h[1];
    j[2] = 0xE51FF004; j[3] = h[2];
    j[4] = 0xE51FF004; j[5] = h[24];
    clean(JUMP, 32);
    sys(home + 64, JUMP, 0, 0, 0, 0, 0);
    call(CALL1, h[6] & 0xFFFF, h[6] >> 16 & 0xFFFF);
    call(CALL2, h[7] & 0xFFFF, h[7] >> 16 & 0xFFFF);
    call(CALL3, h[25] & 0xFFFF, h[25] >> 16 & 0xFFFF);
    call(CALL4, h[26] & 0xFFFF, h[26] >> 16 & 0xFFFF);
    *(int *)CALL5 = h[28];                           /* this one stands in one word */
    clean(CALL5, 4);
    sys(home + 64, CALL5, 0, 0, 0, 0, 0);
}

/* the loader has put the program into memory: h[0..] see card.py.  how: '0', '1', '2' */
int main(int base, int how) {
    int i, *h = (int *)base, *p = (int *)(base + h[4]), open;
    home = base;
    want = how - 48;
    if (*(int *)CALL3 != WORD5 || *(int *)CALL4 != WORD6 || *(int *)CALL5 != WORD7) return 6;
    if (!pictures(h[3])) return 5;
    open = *(int *)(*(int *)(ELEMENTS + 4 * GROUND) + 24);           /* a settings page is open: its ground moves to another layer, so off with it first */
    if (open) { sys(F_HIDDEN, 2, GROUND, 0, 0, 0, 0); sys(F_SLEEP, 100, 0, 0, 0, 0, 0); }
    for (i = 0; i < h[5]; i++) *(int *)p[2 * i] = p[2 * i + 1];      /* places, areas, colours */
    if (open) sys(F_SEEN, 2, GROUND, 0, 0, 0, 0);
    sys(F_COLOURS, 3, COLOURS, COLOURS + 768, 0, 0, 0);              /* if the menu has started already it has given the old ones to the chip */
    if (want > 0 && h[6]) { hooks(h); wardrobe(h[29]); }
    redraw();
    return 0;
}
