/* The live picture, pushed.  Runs in the camera's Linux; app/start.sh starts it, firmware/src/cc.py makes app/live of it.

The camera films, codes and packs the live picture in its main system.  It packs pieces of many pictures and then gives them to Linux as files, so the
first picture of a piece is very old before anybody can ask for it.  This program goes to the source instead: the coder of the camera keeps a list of the
pictures it has made, with their place in the memory and their length, and Linux may look into that memory.  It

 - looks into the list all the time and sends each picture as soon as it is there, over one connection that stays open,
 - never lets more than a few kB pile up on the way: the camera's Wi-Fi module passes on 330 kB a second, whatever is asked of it, and everything
   beyond that waits in line.  When a picture is there that needs no other, older ones that have not yet left are dropped,
 - goes on while the camera records.  In many modes its coder then makes two streams: the film, much too big for the Wi-Fi, and a small one of 432x240
   that was never shown to anybody.  This one is sent.  In the modes without it (2.7K, 4K, 1440p, 120 pictures a second) nothing is sent.

  live serve KEYFILE       waits on port 8554, which the camera opens to the Wi-Fi by itself while the live picture is on
  live do FILE             carries out the writel, writew and writeb lines of a script for the camera's own shell, and of those it calls
  live save FILE           writes down the five colour tables that are in use
  live ask camera/VV=%04   asks the camera as the app does, and prints its answer.  The web server of its Wi-Fi module answers in here too.  The camera's
                           own wget does not get anything out of it: it waits for what it has got already.  It ends with 0, 104: no answer, or
                           what the server said less 400
  live idle camera/sx      ends with 0 when the camera does not record, with 9 when it does

GET /KEY        the pictures, for ever: records of 24 bytes and what follows them.  "H3", kind (0 picture, 1 picture that needs no other, 2 text,
                3 nothing), how many were left out before it; and in 32 bits each: length, time in the stream (90 kHz), the camera's clock in ms when
                the picture was seen and when it was sent, pictures that waited behind it
GET /KEY/now    the camera's clock in ms, and how things are
POST /KEY/look  a colour look, used at once and kept in LOOK: its name, lines for `do`, an empty line, then its three colour tables or nothing
GET /KEY/plain  the camera's own colours, as long as somebody wants to compare.  They are in OWN, app/api.sh puts them there
GET /KEY/mine   the look again

The main system's memory is changed like this and not with the camera's own shell, because a script that begins late freezes the camera
(look.py).  What is written into its program or its tables is seen there at once; only values that it writes for every picture are not.
Everything is gone when the camera is switched off.
*/
enum { READ = 3, WRITE = 4, OPEN = 5, CLOSE = 6, IOCTL = 54, MUNMAP = 91, SELF = 20, PRIORITY = 97, POLL = 168, MMAP = 192, CLOCK = 263, SOCKET = 281, BIND = 282,
	CONNECT = 283, LISTEN = 284, ACCEPT = 285, SEND = 289, RECV = 291, SETSOCKOPT = 294, GETSOCKOPT = 295, INOTIFY = 316, WATCH = 317 };
enum { PORT = 8554, HEAD = 24, MOST = 0x40000, POOL = 0x180000, MANY = 256, LONG = 200, GUESTS = 4, ASKED = 1024, AGAIN = -11, ROOM = 0x40000, GIFT = 60000 };
/* in the main system: what it knows about the coder's list for the live picture; the five colour tables in use and the byte that says they are new */
enum { STREAM = 0xC08E5F44, CUBES = 0xC0A8C980, CUBE = 0x4480, COLOURS = 0xC07F8771, ENTRIES = 4096 };

static unsigned char pool[POOL + 512], file[ROOM], asked[4096], line[512], key[64], path[64], given[GIFT];
static unsigned looks[3 * CUBE / 4], plain[5 * CUBE / 4];      /* the look in use, and the camera's own colours */
static int place[MANY], size[MANY], first, count, gone;      /* what waits to be sent; how much of the first has left */
static int top, lost, need;      /* where the next picture goes; how many were left out; 1: the next one has to be one that needs no other */
static unsigned table, tableend, ring, ringend;      /* the coder's list and the memory for its pictures, a ring */
static unsigned *entry;
static unsigned char *bits;
static unsigned marks[ENTRIES], number_;      /* the numbers in the list when it was first looked at; the number of the last picture that is done */
static int entries, at = -1, faults, restarts, ticks, patient;      /* at: the entry of the last picture that is done.  -1: not known yet */
static unsigned ours;      /* which of the streams in the list */
static int film;      /* the camera records: its coder has ten times the memory then */
static unsigned stamp;      /* its time in the stream */
static int step = 330, seen, whole_ = 2000;      /* from picture to picture, and when the last one was seen, in tenths of a ms; looks in one tick of the clock */
static int memory = -1, client = -1, waits, moved, nudged, length;
static int guest[GUESTS], had[GUESTS], since[GUESTS];
static int giver = -1, got, due;      /* which of them is sending a look, how much of it is here, how much there is to be */
static int worn, bare, sought;      /* looks is filled; since when the camera shows its own colours for a moment; when the list was looked for */

static int now() {
	int t[2];
	sys(CLOCK, 1, (int)t, 0, 0, 0, 0);
	return (t[0] & 0xfffff) * 1000 + t[1] / 1000000;
}
static void say(char *s) { while (*s) line[length++] = *s++; }
static void number(int v) {
	unsigned char t[12];
	int i = 0;
	if (v < 0) { line[length++] = '-'; v = -v; }
	do { t[i++] = '0' + v % 10; v /= 10; } while (v);
	while (i) line[length++] = t[--i];
}
static void put(int o, unsigned v) { pool[o] = v; pool[o + 1] = v >> 8; pool[o + 2] = v >> 16; pool[o + 3] = v >> 24; }
static int starts(char *s, char *with) { while (*with) if (*s++ != *with++) return 0; return 1; }
static unsigned char *map(unsigned a, int n) {
	int p = sys(MMAP, 0, n + 4096, 3, 1, memory, a >> 12);
	return p < 0 && p > -4096 ? 0 : (unsigned char *)p + (a & 4095);
}
static unsigned peek(unsigned a) {
	unsigned char *p = map(a, 4096);
	unsigned v = p ? *(unsigned *)p : 0;
	if (p) sys(MUNMAP, (int)p & ~4095, 8192, 0, 0, 0, 0);
	return v;
}
static void poke(unsigned a, unsigned v, int bytes) {
	unsigned char *p = map(a, 4096);
	if (!p) return;
	if (bytes == 4) *(unsigned *)p = v; else { if (bytes == 2) p[1] = v >> 8; p[0] = v; }
	sys(MUNMAP, (int)p & ~4095, 8192, 0, 0, 0, 0);
}
static int load(char *name, unsigned char *to, int most) {      /* -> its length, -1: not there */
	int f = sys(OPEN, (int)name, 0, 0, 0, 0, 0), n = 0, i, k;
	if (f < 0) return -1;
	do {
		k = most - n;
		i = sys(READ, f, (int)to + n, k > 4096 ? 4096 : k, 0, 0, 0);
		if (i > 0) n += i;
	} while (i > 0 && n < most);
	sys(CLOSE, f, 0, 0, 0, 0, 0);
	return n;
}
static void save(char *name, unsigned char *from, int n) {
	int f = sys(OPEN, (int)name, 0x241, 0x1a4, 0, 0, 0);
	if (f < 0) return;
	sys(WRITE, f, (int)from, n, 0, 0, 0);
	sys(CLOSE, f, 0, 0, 0, 0, 0);
}

/* ---- the camera's own scripts, carried out from here.  They are the same files that its start script uses */
static unsigned hex(char *s, int *after) {
	unsigned v = 0;
	int c, i = 0, ten = 1;
	if (s[0] == '0' && s[1] == 'x') { i = 2; ten = 0; }
	for (;;) {
		c = s[i];
		if (c >= '0' && c <= '9') c -= '0'; else if (!ten && (c | 32) >= 'a' && (c | 32) <= 'f') c = (c | 32) - 'a' + 10; else break;
		v = ten ? v * 10 + c : v << 4 | c;
		i++;
	}
	after[0] = i;
	return v;
}
static int run(char *q, int from, int deep) {      /* the lines of q.  Files that it calls are read to file + from.  -> how many were carried out */
	int i, n, done = 0, used[1], bytes;
	unsigned a;
	char *s;
	while (*q) {
		bytes = starts(q, "writel ") ? 4 : starts(q, "writew ") ? 2 : starts(q, "writeb ") ? 1 : 0;
		if (bytes) {
			a = hex(q + 7, used);
			q += 8 + used[0];
			poke(a, hex(q, used), bytes);
			done++;
		} else if (starts(q, "d:\\h3b\\") && deep < 3) {      /* another file */
			s = "/tmp/fuse_d/h3b/";
			i = 0;
			while (*s) path[i++] = *s++;
			q += 7;
			while (*q > ' ' && i < 60) path[i++] = *q++;
			path[i] = 0;
			n = load((char *)path, file + from, ROOM - 1 - from);
			if (n > 0) { file[from + n] = 0; done += run((char *)file + from, from + n + 1, deep + 1); }
		}
		while (*q && *q != 10) q++;
		if (*q) q++;
	}
	return done;
}

/* ---- colours.  Of the five tables in the camera's memory only three are different.  Each has 4096 entries between 128 bytes and 1024 bytes that are
   the same in all looks.  If these are not what is there already, this is not the place, and nothing is written */
static int paint(unsigned *from, int all) {      /* -> 0: done */
	unsigned *there = (unsigned *)map(CUBES, 5 * CUBE), *a, *b;
	int i, k, bad = 0;
	if (!there) return 1;
	for (i = 0; i < 5; i++) {
		a = from + CUBE / 4 * (all ? i : i + 1 >> 1);
		b = there + CUBE / 4 * i;
		for (k = 0; k < 32; k++) if (a[k] != b[k]) bad = 1;
		for (k = 32 + 4096; k < CUBE / 4; k++) if (a[k] != b[k]) bad = 1;
	}
	for (i = 0; i < 5 && !bad; i++) {
		a = from + CUBE / 4 * (all ? i : i + 1 >> 1);
		b = there + CUBE / 4 * i;
		for (k = 32; k < 32 + 4096; k++) b[k] = a[k];
	}
	sys(MUNMAP, (int)there & ~4095, 5 * CUBE + 4096, 0, 0, 0, 0);
	if (!bad) poke(COLOURS, 3, 1);
	return bad;
}
static int wear(int n) {      /* what is in given: a name, lines, an empty line, and three tables or nothing.  -> 0: done */
	int i = 0, k, end;
	unsigned char *to = (unsigned char *)looks;
	while (i < n && given[i] != 10) i++;
	end = i;
	i++;
	k = i;
	while (i < n && !(given[i] == 10 && given[i - 1] == 10)) i++;
	if (i >= n || !end || end > 100) return 1;
	given[i++] = 0;
	n -= i;
	if (n) {
		if (n != 3 * CUBE) return 1;
		while (n--) to[n] = given[i + n];
		if (paint(looks, 0)) return 1;
		worn = 1;
		save("/tmp/h3b/tables", (unsigned char *)looks, 3 * CUBE);
	}
	run((char *)given + k, 0, 0);
	bare = 0;
	save("/tmp/h3b/look", given, end + 1);
	return 0;
}
static int undress(int off) {      /* 1: the camera's own colours, 0: the look again.  -> 0: done */
	unsigned *there;
	int i, k;
	if (!off) { i = !bare || !paint(looks, 0); bare = 0; return !i; }
	if (load("/tmp/h3b/own", (unsigned char *)plain, 5 * CUBE) != 5 * CUBE) return 1;
	if (!worn) {      /* they came from the card when the camera started */
		there = (unsigned *)map(CUBES, 5 * CUBE);
		if (!there) return 1;
		for (i = 0; i < 3; i++) for (k = 0; k < CUBE / 4; k++) looks[i * (CUBE / 4) + k] = there[(i ? 2 * i - 1 : 0) * (CUBE / 4) + k];
		sys(MUNMAP, (int)there & ~4095, 5 * CUBE + 4096, 0, 0, 0, 0);
		worn = 1;
	}
	if (paint(plain, 1)) return 1;
	bare = now();
	if (!bare) bare = 1;
	return 0;
}

/* ---- pictures */
static int slot(int i) { return first + i & MANY - 1; }
static int room(int from, int bytes) {      /* is there space for so many? */
	int i, a;
	if (from + bytes > POOL) return 0;
	for (i = 0; i < count; i++) {
		a = place[slot(i)];
		if (a < from + bytes && a + size[slot(i)] > from) return 0;
	}
	return 1;
}
static void drop() {      /* what has not begun to leave */
	int keep = gone ? 1 : 0, p;
	while (count > keep) {
		p = place[slot(--count)];
		if (p < POOL) lost += 1 + pool[p + 3];
	}
}
static void line_up(int from, int bytes) {
	place[slot(count)] = from;
	size[slot(count++)] = bytes;
}
/* An entry begins with 1100, in some modes with 1200.  While the camera records there are both: 1100 is the film and 1200 the small stream */
static int filled(unsigned *x) { return (x[0] & ~0xf00) == 0x1000; }
static int fine(unsigned *x) {      /* an entry of the list that can be true */
	unsigned a = x[4] | 0xC0000000;
	return filled(x) && a >= ring && a <= ringend && !(a & 63);
}
/* How long is it?  The coder writes that into the list, but the main system wipes it out as soon as it has packed the picture, often before we
   look.  Then: pictures begin at multiples of 64, what is left before the next one is filled up with zeros, and the last byte of a picture never is
   zero.  With the next entry in the list the end is certain.  Without it, three zeros in a row show it, which never stand inside a picture;
   only when fewer were filled in, one time in twenty, there is no telling.  -> 0 */
static unsigned bytes(unsigned *x, unsigned *next) {
	unsigned a = (x[4] | 0xC0000000) - ring, n = x[5] >> 8, end = ringend + 1 - ring, i, v;
	unsigned *w;
	if (n && n < MOST) return n;
	if (next) {
		n = (next[4] | 0xC0000000) - ring;
		n = n > a ? n - a : n + end - a;
		if (n > MOST) return 0;
	} else {
		i = a + 64;      /* behind the marks at its beginning */
		for (n = 64; n < MOST; n += 4) {
			if (i >= end) i = 0;
			w = (unsigned *)(bits + i);
			v = w[0];
			i += 4;
			if (!v || !(v >> 8) && !(n + 4 & 63)) break;      /* four zeros, or three at the end of a line of 64 */
		}
		n = n + 67 & ~63;
	}
	i = a + n;
	for (v = 0; v < 64 && n; v++) {      /* back over the zeros */
		i = i ? i - 1 : end - 1;
		if (i >= end) i -= end;
		if (bits[i]) return n;
		n--;
	}
	return 0;
}
static int take(unsigned *x, unsigned *next) {      /* -> 0: not all of it is there yet */
	unsigned a = (x[4] | 0xC0000000) - ring, n = bytes(x, next), end = ringend + 1 - ring, i, k;
	int whole = (x[5] & 7) == 1;
	unsigned *from, *to;
	unsigned char *p;
	if (!n) return 0;
	i = a + n - 1;
	if (i >= end) i -= end;
	p = bits + a;
	if (p[0] || p[1] || p[2] || p[3] != 1 || !bits[i]) return 0;      /* a picture begins like this, and its last byte is never 0 */
	if (whole) { if (count > 6) drop(); need = 0; }      /* a few that wait are sent along: nothing is to jump */
	if (count > LONG) { drop(); need = 1; }
	if (need) { lost++; return 1; }
	k = HEAD + n + 67 & ~63;
	if (!room(top, k)) top = 0;
	if (!room(top, k)) { drop(); lost++; need = 1; return 1; }
	from = (unsigned *)p;
	to = (unsigned *)(pool + top + HEAD);
	k = n + 3 >> 2;
	i = end - a >> 2;
	if (i > k) i = k;
	k -= i;
	while (i--) *to++ = *from++;
	from = (unsigned *)bits;
	while (k--) *to++ = *from++;
	pool[top] = 'H'; pool[top + 1] = '3'; pool[top + 2] = whole; pool[top + 3] = lost > 255 ? 255 : lost;
	put(top + 4, n); put(top + 8, x[2]); put(top + 12, now());
	lost = 0;
	i = (int)(x[2] - stamp) / 9;
	if (i > 50 && i < 1500) step = i;
	stamp = x[2];
	line_up(top, HEAD + n);
	top = top + HEAD + n + 63 & ~63;
	return 1;
}

/* ---- where they come from */
static int option(int s, int level, int name, int v) {
	int o[1];
	o[0] = v;
	return sys(SETSOCKOPT, s, level, name, (int)o, 4, 0);
}
static void forget() {
	if (entry) sys(MUNMAP, (int)entry & ~4095, tableend - table + 8192 & ~4095, 0, 0, 0, 0);
	if (bits) sys(MUNMAP, (int)bits & ~4095, ringend - ring + 8192 & ~4095, 0, 0, 0, 0);
	entry = 0; bits = 0; table = ring = 0; at = -1; entries = 0;
}
static void source() {      /* where the list is.  It moves when the camera goes into another mode */
	unsigned char *p = map(STREAM, 4096);
	unsigned *o = (unsigned *)p, l, le, r, re, id, kind;
	int i;
	if (!p) return;
	id = o[0]; r = o[2]; re = o[3]; l = o[9]; le = o[10]; kind = o[17] & 255;
	sys(MUNMAP, (int)p & ~4095, 8192, 0, 0, 0, 0);
	if (l == table && le == tableend && r == ring && re == ringend) return;
	forget();
	if (id != 4 || kind != 1 || l < 0xC0A00000 || le < l || le - l > ENTRIES * 64 || (le + 1 - l & 63) || r < 0xC0A00000 || re < r || re - r > 0x2000000 || (r & 63)) return;
	entry = (unsigned *)map(l, le - l + 1);
	bits = map(r, re - r + 1);
	table = l; tableend = le; ring = r; ringend = re;
	film = re - r > 0x800000;
	option(client, 1, 7, film ? 40000 : 10000);      /* what may be on its way: little, or old pictures wait there.  But while it records an answer takes 100 ms */
	if (!entry || !bits) return forget();
	entries = le + 1 - l >> 6;
	for (i = 0; i < entries; i++) marks[i] = entry[16 * i + 1];
}
static int before(int i) { return i ? i - 1 : entries - 1; }
static int after(int i) { return i + 1 == entries ? 0 : i + 1; }
static void find() {      /* The first entry that changes is the newest one.  From there back to the last picture that needs no other */
	int i, k, new = -1;
	unsigned *x, n = 0;
	for (i = 0; i < entries; i++) if (entry[16 * i + 1] != marks[i] && filled(entry + 16 * i) && entry[16 * i + 1] > n) { n = entry[16 * i + 1]; new = i; }
	if (new < 0) return;
	ours = 0;
	for (k = 0, i = new; k < 8 && entry[16 * i + 1] == n - k && filled(entry + 16 * i); k++, i = before(i)) if (entry[16 * i] > ours) ours = entry[16 * i];
	if (film && ours != 0x1200) return;
	restarts++;
	need = 1; patient = 0;
	at = before(new); number_ = n - 1;
	for (k = 0, i = new; k < LONG && k < entries - 8; k++, i = before(i)) {
		x = entry + 16 * i;
		if (x[1] != n - k || !fine(x)) break;
		if (x[0] == ours && (x[5] & 7) == 1) { at = before(i); number_ = n - k - 1; break; }
	}
}
static int look() {      /* takes what is new */
	int any = 0, i, k;
	unsigned *x;
	if (!entry) return 0;
	if (at < 0) find();
	if (at < 0) return 0;
	for (k = 0; k < LONG; k++) {
		i = after(at);
		x = entry + 16 * i;
		if (x[1] != number_ + 1 || !filled(x)) break;
		if (x[0] != ours) { at = i; number_++; continue; }
		for (any += 256; any & 0xf00; any += 256) if (entry[0] == 0x7fffffff) break;      /* the coder writes an entry in one go; let it */
		any &= 1;
		i = after(i);
		if (!fine(x) || !take(x, entry[16 * i + 1] == number_ + 2 ? entry + 16 * i : 0)) {
			if (!patient) patient = now();
			if (now() - patient < 30) break;
			faults++; lost++; need = 1;
		}
		patient = 0;
		at = after(at); number_++; any = 1;
	}
	return any;
}
/* The camera's clock ticks every 10 ms, and a sleep ends with a tick.  Pictures come at any time.  So: sleep as long as the next one cannot be there,
   and from the last tick before it look all the time.  -> 1: it is there, 0: sleep */
static int watch() {
	int t = now(), t0 = t, turns = 0, n, i;
	volatile unsigned *next = entry + 16 * after(at);
	if (t * 10 + 100 <= seen + step - 15 || t * 10 > seen + step + 200) return 0;
	for (;;) {
		if (next[1] == number_ + 1) {
			if (next[0] >= ours) break;
			at = after(at); number_++;      /* of the film */
			next = entry + 16 * after(at);
		}
		n = now();
		if (n == t) { turns++; continue; }
		if (t > t0 && turns > 100) whole_ = turns;      /* this was a full tick */
		t = n; turns = 0;
		if (t * 10 > seen + step + 200) return 0;
	}
	n = whole_ >> 4;
	for (i = 0; i < 15 && turns > n; i++) turns -= n;
	seen = t * 10 + i * 6;
	return 1;
}

/* ---- to whom they go */
static void leave() { if (client >= 0) sys(CLOSE, client, 0, 0, 0, 0, 0); client = -1; }
static void push() {      /* as much as the way takes */
	int n, p;
	waits = 0;
	while (count && client >= 0) {
		p = place[first];
		if (!gone) { put(p + 16, now()); put(p + 20, 0); if (count > 1) put(p + 20, count - 1); }
		n = sys(SEND, client, (int)pool + p + gone, size[first] - gone, 0x4040, 0, 0);
		if (n == AGAIN) { waits = 1; return; }
		if (n <= 0) return leave();
		gone += n;
		moved = now(); nudged = 0;
		if (gone == size[first]) { gone = 0; first = first + 1 & MANY - 1; count--; }
	}
}
static void special(int kind) {      /* a record that is no picture; only when nothing else waits */
	int i;
	if (count) return;
	pool[POOL] = 'H'; pool[POOL + 1] = '3'; pool[POOL + 2] = kind; pool[POOL + 3] = 0;
	put(POOL + 4, length); put(POOL + 8, 0); put(POOL + 12, now());
	for (i = 0; i < length; i++) pool[POOL + HEAD + i] = line[i];
	line_up(POOL, HEAD + length);
	length = 0;
	push();
}
static int info[32];
static void state() {
	int l[1];
	l[0] = 104;
	sys(GETSOCKOPT, client, 6, 11, (int)info, (int)l, 0);
	say("picture "); number(number_); say(" waiting "); number(count); say(" faults "); number(faults); say(" starts "); number(restarts);
	say(" rtt "); number(info[17] / 1000); say(" window "); number(info[20]); say(" again "); number(info[25]); say(" looks "); number(ticks); say(" step "); number(step); say(" turns "); number(whole_); say(" film "); number(film);
}
static void answer(int s, char *what) { length = 0; say(what); say("\r\nContent-Type: application/octet-stream\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"); sys(SEND, s, (int)line, length, 0x4000, 0, 0); length = 0; }
static void begin(int s) {      /* somebody wants to see it.  Whoever came last gets it */
	leave();
	client = s;
	option(s, 6, 1, 1);      /* at once */
	option(s, 6, 16, 1); option(s, 6, 17, 1);      /* a stream with little on its way: do not wait long for what was lost */
	first = count = gone = 0; top = 0; need = 1; lost = 0; faults = restarts = 0;
	forget();
	source();
	moved = now();
	seen = moved * 10;
	answer(s, "HTTP/1.1 200 OK");
}
static void bye(int i) {
	if (guest[i] >= 0) sys(CLOSE, guest[i], 0, 0, 0, 0, 0);
	guest[i] = -1;
	if (giver == i) giver = -1;
}
static void say_so(int i, int bad) { answer(guest[i], bad ? "HTTP/1.1 409 Conflict" : "HTTP/1.1 200 OK"); bye(i); }
static void hear(int i) {
	unsigned char *a = asked + i * ASKED, *p;
	int n, k, s = guest[i], post;
	if (giver == i) {
		n = sys(RECV, s, (int)given + got, due - got, 0x40, 0, 0);
		if (n == AGAIN) return;
		if (n <= 0) return bye(i);
		got += n;
		if (got >= due) say_so(i, wear(got));
		return;
	}
	n = sys(RECV, s, (int)a + had[i], ASKED - 1 - had[i], 0x40, 0, 0);
	if (n == AGAIN) return;
	if (n <= 0) return bye(i);
	had[i] += n;
	a[had[i]] = 0;
	for (n = 3; n < had[i]; n++) if (a[n - 3] == 13 && a[n - 2] == 10 && a[n - 1] == 13 && a[n] == 10) break;
	if (n >= had[i]) { if (had[i] >= ASKED - 1) bye(i); return; }
	post = a[0] == 'P';
	p = a + (post ? 6 : 5);
	for (k = 0; key[k]; k++) if (p[k] != key[k]) break;
	if (key[k] || !k) { answer(s, "HTTP/1.1 403 Forbidden"); return bye(i); }
	p += k;
	if (post) {
		due = 0;
		for (k = 0; k < n; k++) if (starts((char *)a + k, "\nContent-Length: ") || starts((char *)a + k, "\ncontent-length: ")) { k += 17; while (a[k] >= '0' && a[k] <= '9' && due < GIFT) due = due * 10 + a[k++] - '0'; break; }
		if (due < 1 || due >= GIFT || !starts((char *)p, "/look ")) { answer(s, "HTTP/1.1 400 Bad Request"); return bye(i); }
		if (giver >= 0) return say_so(i, 1);      /* one at a time */
		giver = i;
		got = 0;
		for (k = n + 1; k < had[i] && got < due; k++) given[got++] = a[k];
		if (got >= due) say_so(i, wear(got));
		return;
	}
	if (starts((char *)p, "/plain ") || starts((char *)p, "/mine ")) return say_so(i, undress(p[1] == 'p'));
	if (starts((char *)p, "/now")) {
		answer(s, "HTTP/1.1 200 OK");
		number(now()); say(" ");
		if (client >= 0) state();
		sys(SEND, s, (int)line, length, 0x4000, 0, 0);
		length = 0;
		return bye(i);
	}
	guest[i] = -1;
	begin(s);
}
static int serve(char *keyfile) {
	int l = sys(SOCKET, 2, 1, 0, 0, 0, 0), i, n, t, saw, told = 0, checked = 0, set[14];
	unsigned char a[16];
	i = sys(OPEN, (int)keyfile, 0, 0, 0, 0, 0);
	n = sys(READ, i, (int)key, 60, 0, 0, 0);
	sys(CLOSE, i, 0, 0, 0, 0, 0);
	while (n > 0 && key[n - 1] <= ' ') n--;
	if (n < 1) return 2;
	key[n] = 0;
	for (i = 0; i < 16; i++) a[i] = 0;
	a[0] = 2; a[2] = PORT >> 8; a[3] = PORT & 255;
	option(l, 1, 2, 1);
	for (i = 0; sys(BIND, l, (int)a, 16, 0, 0, 0) < 0; i++) { if (i > 20) return 3; sys(POLL, 0, 0, 100, 0, 0, 0); }
	sys(LISTEN, l, 4, 0, 0, 0, 0);
	number(sys(SELF, 0, 0, 0, 0, 0, 0)); say("\n");
	save("/tmp/h3b/pid", line, length);      /* app/api.sh looks there */
	length = 0;
	sys(PRIORITY, 0, 0, -10, 0, 0, 0);
	i = sys(OPEN, (int)"/proc/sys/net/ipv4/tcp_slow_start_after_idle", 1, 0, 0, 0, 0);
	sys(WRITE, i, (int)"0\n", 2, 0, 0, 0);
	sys(CLOSE, i, 0, 0, 0, 0, 0);
	for (i = 0; i < GUESTS; i++) guest[i] = -1;
	for (;;) {
		set[0] = l; set[1] = 1;
		set[2] = client; set[3] = waits ? 5 : 1;
		n = 0;
		for (i = 0; i < GUESTS; i++) { set[4 + 2 * i] = guest[i]; set[5 + 2 * i] = 1; if (guest[i] >= 0) n = 1; }
		saw = client >= 0 && at >= 0 && !count && !patient ? watch() : 0;
		sys(POLL, (int)set, 2 + GUESTS, saw ? 0 : client >= 0 ? 1 : n || bare ? 500 : -1, 0, 0, 0);
		t = now();
		ticks++;
		if (set[1] >> 16) {
			n = sys(ACCEPT, l, 0, 0, 0, 0, 0);
			for (i = 0; i < GUESTS && guest[i] >= 0; i++);
			if (i == GUESTS) sys(CLOSE, n, 0, 0, 0, 0, 0); else { guest[i] = n; had[i] = 0; since[i] = t; }
		}
		for (i = 0; i < GUESTS; i++) if (guest[i] >= 0) { if (set[4 + 2 * i] == guest[i] && set[5 + 2 * i] >> 16) hear(i); else if (t - since[i] > 6000) bye(i); }
		if (bare && t - bare > 8000) undress(0);      /* whoever wanted to compare is gone */
		if (client < 0) continue;
		if (set[2] == client && set[3] >> 16 & 25) { n = sys(RECV, client, (int)line, 512, 0x40, 0, 0); if (n != AGAIN && n <= 0) { leave(); continue; } }
		if (t - checked > 1000 || t < checked || t * 10 - seen > 1000) { checked = t; source(); }
		if (at >= 0 && t * 10 - seen > 7000 && t - sought > 700) { sought = t; forget(); source(); }      /* begun anew in the same place, or nothing is filmed just now */
		if (look() && !saw) seen = t * 10;
		push();
		if (client < 0) continue;
		if (count && t - moved > 8000) { leave(); continue; }
		if (t - told > 2000 || t < told) { told = t; length = 0; state(); special(2); }
		else if (!count && nudged < 3 && t - moved > 25 * (nudged + 1)) {
			sys(IOCTL, client, 0x5411, (int)info, 0, 0, 0);
			if (info[0]) { n = nudged + 1; length = 0; special(3); nudged = n; }
		}
	}
	return 0;
}

/* ---- questions to the camera */
static int inside() {      /* sends what is in line.  -> 200: file + got has the answer, due bytes; or what else the server said, 0: nothing */
	int s = sys(SOCKET, 2, 1, 0, 0, 0, 0), n = 0, k, wait[2];
	unsigned char to[16];
	for (k = 0; k < 16; k++) to[k] = 0;
	to[0] = 2; to[3] = 80; to[4] = 10; to[5] = to[6] = to[7] = 9;
	wait[0] = 5; wait[1] = 0;
	sys(SETSOCKOPT, s, 1, 20, (int)wait, 8, 0);
	sys(SETSOCKOPT, s, 1, 21, (int)wait, 8, 0);
	got = due = 0;
	if (sys(CONNECT, s, (int)to, 16, 0, 0, 0) >= 0 && sys(SEND, s, (int)line, length, 0x4000, 0, 0) == length) while (n < ROOM) {
		k = sys(RECV, s, (int)file + n, ROOM - n, 0, 0, 0);
		if (k <= 0) break;
		n += k;
		if (!got) {
			for (k = 3; k < n; k++) if (file[k - 3] == 13 && file[k - 2] == 10 && file[k - 1] == 13 && file[k] == 10) { got = k + 1; break; }
			for (k = 0; k < got; k++) if (starts((char *)file + k, "\nContent-Length: ")) for (k += 17; file[k] >= '0' && file[k] <= '9'; k++) due = due * 10 + file[k] - '0';
		}
		if (got && n >= got + due) break;
	}
	sys(CLOSE, s, 0, 0, 0, 0, 0);
	length = 0;
	if (!got || n < got + due) return 0;
	return (file[9] - '0') * 100 + (file[10] - '0') * 10 + file[11] - '0';
}
static int ask(char *what) {      /* camera/sx or camera/VV=%04 */
	int i, n, c;
	char *hexes = "0123456789ABCDEF";
	say("GET /bacpac/sd HTTP/1.0\r\n\r\n");
	i = inside();
	if (i != 200 || due < 2) return i;
	n = file[got + 1];
	say("GET /");
	while (*what && *what != '=' && length < 40) line[length++] = *what++;
	say("?t=");
	for (i = 0; i < n && i < 64; i++) {
		c = file[got + 2 + i];
		if (c >= '0' && c <= '9' || (c | 32) >= 'a' && (c | 32) <= 'z') line[length++] = c;
		else { line[length++] = '%'; line[length++] = hexes[c >> 4]; line[length++] = hexes[c & 15]; }
	}
	if (*what) { say("&p="); what++; while (*what && length < 480) line[length++] = *what++; }
	say(" HTTP/1.0\r\n\r\n");
	return inside();
}

int main(int argc, char **argv) {
	int n;
	if (argc < 3) return 1;
	if (starts(argv[1], "ask") || starts(argv[1], "idle")) {
		n = ask(argv[2]);
		if (n != 200) return n > 400 && n < 600 ? n - 400 : 104;
		if (argv[1][0] == 'i') return due > 29 ? file[got + 29] == 1 ? 9 : 0 : 104;
		sys(WRITE, 1, (int)file + got, due, 0, 0, 0);
		return 0;
	}
	memory = sys(OPEN, (int)"/dev/mem", 0x101002, 0, 0, 0, 0);
	if (memory < 0) return 1;
	if (starts(argv[1], "serve")) return serve(argv[2]);
	if (starts(argv[1], "save")) {
		unsigned *there = (unsigned *)map(CUBES, 5 * CUBE);
		if (!there) return 1;
		for (n = 0; n < 5 * CUBE / 4; n++) plain[n] = there[n];
		save(argv[2], (unsigned char *)plain, 5 * CUBE);
		return 0;
	}
	n = load(argv[2], file, ROOM - 1);
	if (n < 0) return 1;
	file[n] = 0;
	number(run((char *)file, n + 1, 0)); say("\n");
	sys(WRITE, 1, (int)line, length, 0, 0, 0);
	return 0;
}
