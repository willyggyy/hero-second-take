package tw.hero3.remote;

import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * The live picture as the program on the card sends it (firmware/src/live.c): one picture after the other, each with a head of 24 bytes that
 * begins with H3.  The page has the same in JavaScript for browsers: tap(), opener() and describe().
 */
final class Reel {
    /** what a decoder has to know before the first picture */
    static final class Kind {
        int w, h;
        byte[] sps, pps;
    }

    static final class Shot {
        Kind kind;                              // only where it is new
        double time;                            // milliseconds, in the stream
        boolean key, anew;                      // anew: the camera has begun again, in another mode
        byte[] data;
        List<int[]> parts;                      // from, to: the parts of the picture itself in data
    }

    private final DataInputStream in;
    private final byte[] head = new byte[24];
    private byte[] sps;
    private Integer before;
    private double time;
    private Double least;
    private double then;
    private final double[] low = {Double.MAX_VALUE, Double.MAX_VALUE, Double.MAX_VALUE};
    private volatile double alive = clock();
    int came, lost;
    long bytes;
    private double pause, skip;                 // since it was asked last: the longest that nothing came, and the longest that the camera made no picture
    String said = "";

    Reel(InputStream in) {
        this.in = new DataInputStream(in);
    }

    static double clock() {
        return System.nanoTime() / 1e6;
    }

    private static int number(byte[] b, int at) {
        return b[at] & 255 | (b[at + 1] & 255) << 8 | (b[at + 2] & 255) << 16 | b[at + 3] << 24;
    }

    /** the next picture.  Ends with an exception */
    Shot next() throws IOException {
        for (; ; ) {
            in.readFully(head);
            int size = number(head, 4);
            if (head[0] != 'H' || head[1] != '3' || size < 0 || size > 1 << 22) throw new IOException("stream out of step");
            byte[] b = new byte[size];
            in.readFully(b);
            if (head[2] == 2) synchronized (this) {
                said = new String(b, StandardCharsets.UTF_8);
            }
            if (head[2] > 1) continue;
            Shot s = new Shot();
            count(s, number(head, 8), head[3] & 255, size);
            s.data = b;
            s.parts = new ArrayList<>();
            byte[] a = null, p = null;
            for (int[] x : units(b)) {
                int what = b[x[0]] & 31;
                if (what == 7) a = cut(b, x);
                else if (what == 8) p = cut(b, x);
                else if (what == 1 || what == 5) {
                    s.parts.add(x);
                    s.key |= what == 5;
                }
            }
            if (a != null && p != null && !java.util.Arrays.equals(a, sps)) {
                sps = a;
                s.kind = describe(a);
                s.kind.pps = p;
            }
            if (sps != null && !s.parts.isEmpty()) return s;
        }
    }

    /**
     * behind: how much later than the quickest ones even the quickest pictures of the last three seconds were.  That is a jam on the way, single late
     * ones do not count.  It is reckoned by the time in the stream: the clock of the camera's Linux loses time when the camera is busy
     */
    private synchronized void count(Shot s, int t, int left, int size) {
        double now = clock();
        if (before != null) pause = Math.max(pause, now - alive);
        alive = now;
        int far = before == null ? 0 : t - before;
        before = t;
        if (far > 0 && far < 90000) {
            time += far / 90.0;
            skip = Math.max(skip, far / 90.0);
        } else {
            time += 3003 / 90.0;
            s.anew = true;
            least = null;
        }
        s.time = time;
        double off = now - time;
        least = least == null ? off : Math.min(off, least + (now - then) * 1e-4);       // two clocks never go alike
        then = now;
        low[0] = Math.min(low[0], off - least);
        came++;
        lost += left;
        bytes += size;
    }

    /** once a second -> how much behind.  Below zero: nothing has come for five seconds */
    synchronized long behind() {
        double quiet = clock() - alive;
        if (quiet > 5000) return -1;
        if (quiet > 900) low[0] = quiet;
        double b = Math.min(low[0], Math.min(low[1], low[2]));
        low[2] = low[1];
        low[1] = low[0];
        low[0] = Double.MAX_VALUE;
        return b == Double.MAX_VALUE ? 0 : Math.round(b);
    }

    synchronized double[] pauses() {
        double[] p = {Math.max(pause, clock() - alive), skip};
        pause = skip = 0;
        return p;
    }

    private static byte[] cut(byte[] b, int[] x) {
        return java.util.Arrays.copyOfRange(b, x[0], x[1]);
    }

    /** a picture -> its parts, without the marks between them */
    static List<int[]> units(byte[] d) {
        List<int[]> out = new ArrayList<>();
        for (int i = 0, from = -1; i <= d.length; i++) {
            if (i < d.length && !(d[i] == 0 && i + 2 < d.length && d[i + 1] == 0 && d[i + 2] == 1)) continue;
            if (from >= 0) {
                int end = i;
                while (end > from && d[end - 1] == 0) end--;
                if (end > from) out.add(new int[]{from, end});
            }
            from = i + 3;
            i += 2;
        }
        return out;
    }

    private static final class Bits {
        final byte[] d;
        int at = 32;

        Bits(byte[] d) {
            this.d = d;
        }

        boolean bit() {
            int i = at++;
            return i >> 3 < d.length && (d[i >> 3] >> 7 - (i & 7) & 1) == 1;
        }

        int bits(int n) {
            int v = 0;
            while (n-- > 0) v = v * 2 + (bit() ? 1 : 0);
            return v;
        }

        int ue() {
            int n = 0;
            while (!bit() && n < 32) n++;
            return (1 << n) - 1 + bits(n);
        }

        int se() {
            int v = ue();
            return (v & 1) == 1 ? (v + 1) / 2 : -v / 2;
        }

        boolean rates() {
            if (!bit()) return false;
            int n = ue() + 1;
            bits(8);
            while (n-- > 0 && at < d.length * 8) {
                ue();
                ue();
                bit();
            }
            bits(20);
            return true;
        }
    }

    private static String golomb(int n) {
        String b = Integer.toBinaryString(n + 1);
        StringBuilder s = new StringBuilder();
        for (int i = 1; i < b.length(); i++) s.append('0');
        return s.append(b).toString();
    }

    /**
     * The stream's description of itself -> width, height, and the same description with one promise more: that no picture has to wait for a later one.
     * The camera never makes such pictures but does not say so, and a decoder then keeps some back to be sure
     */
    static Kind describe(byte[] sps) throws IOException {
        byte[] d = new byte[sps.length];
        int n = 0;
        for (int i = 0; i < sps.length; i++) if (!(i > 1 && sps[i] == 3 && sps[i - 1] == 0 && sps[i - 2] == 0)) d[n++] = sps[i];
        if (n < 4) throw new EOFException("description");
        Bits b = new Bits(java.util.Arrays.copyOf(d, n));
        int profile = d[1] & 255, chroma = 1;
        b.ue();
        if (profile == 100 || profile == 110 || profile == 122 || profile == 244 || profile == 44 || profile == 83 || profile == 86 || profile == 118 || profile == 128) {
            chroma = b.ue();
            if (chroma == 3) b.bit();
            b.ue();
            b.ue();
            b.bit();
            if (b.bit()) for (int i = 0; i < (chroma == 3 ? 12 : 8); i++) {
                if (b.bit()) for (int k = 0, last = 8, next = 8; k < (i < 6 ? 16 : 64); k++) {
                    if (next != 0) next = (last + b.se() + 256) % 256;
                    last = next != 0 ? next : last;
                }
            }
        }
        b.ue();
        int order = b.ue();
        if (order == 0) b.ue();
        else if (order == 1) {
            b.bit();
            b.se();
            b.se();
            for (int i = b.ue(); i-- > 0 && b.at < n * 8; ) b.se();
        }
        int refs = b.ue();
        b.bit();
        Kind k = new Kind();
        k.sps = sps;
        k.w = (b.ue() + 1) * 16;
        k.h = b.ue() + 1;
        int y = b.bit() ? 1 : 2;
        if (y == 2) b.bit();
        b.bit();
        k.h *= 16 * y;
        if (b.bit()) {
            k.w -= 2 * (b.ue() + b.ue());
            k.h -= 2 * y * (b.ue() + b.ue());
        }
        if (!b.bit()) return k;
        if (b.bit() && b.bits(8) == 255) b.bits(32);
        if (b.bit()) b.bit();
        if (b.bit()) {
            b.bits(4);
            if (b.bit()) b.bits(24);
        }
        if (b.bit()) {
            b.ue();
            b.ue();
        }
        if (b.bit()) {
            b.bits(32);
            b.bits(33);
        }
        if (b.rates() | b.rates()) b.bit();
        b.bit();
        boolean told = b.bit();
        if (told) {
            b.bit();
            for (int i = 0; i < 4; i++) b.ue();
        }
        if (b.at > n * 8) return k;
        StringBuilder text = new StringBuilder();
        for (int i = 0, end = told ? b.at : b.at - 1; i < end; i++) text.append(d[i >> 3] >> 7 - (i & 7) & 1);
        if (!told) text.append("11").append(golomb(2)).append(golomb(1)).append(golomb(16)).append(golomb(16));
        text.append(golomb(0)).append(golomb(refs)).append('1');
        while (text.length() % 8 != 0) text.append('0');
        String all = text.toString();
        byte[] safe = new byte[all.length() / 4];
        int m = 0;
        for (int i = 0; i < all.length(); i += 8) {
            int x = Integer.parseInt(all.substring(i, i + 8), 2);
            if (x < 4 && m > 1 && safe[m - 1] == 0 && safe[m - 2] == 0) safe[m++] = 3;
            safe[m++] = (byte) x;
        }
        k.sps = java.util.Arrays.copyOf(safe, m);
        return k;
    }
}
