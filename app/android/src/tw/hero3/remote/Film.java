package tw.hero3.remote;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;

/**
 * The camera knows no time zones and writes its local time where a film should have world time.  A phone's gallery adds the
 * zone once more, and a clip from tonight stands among tomorrow's pictures.  This sets the few numbers right in the copy.
 */
final class Film {
    private static final long FROM = 3408134400L, TO = 4291747200L;     // 2012 to 2040, counted from 1904

    private Film() {
    }

    /** -> how many numbers were changed; anything that does not look as expected stays as it is */
    static int shift(FileChannel in, FileChannel out, long seconds) throws IOException {
        long end = in.size(), at = 0;
        while (seconds != 0 && at + 16 <= end) {
            ByteBuffer h = read(in, at, 16);
            long size = h.getInt(0) & 0xffffffffL;
            int type = h.getInt(4), head = 8;
            if (size == 1) {
                size = h.getLong(8);
                head = 16;
            } else if (size == 0) size = end - at;
            if (size < head || at + size > end) return 0;
            if (type == 0x6d6f6f76) {                                   // moov
                if (size > 64 << 20) return 0;
                return walk(read(in, at + head, (int) size - head), at + head, out, seconds, 0);
            }
            at += size;
        }
        return 0;
    }

    private static int walk(ByteBuffer b, long base, FileChannel out, long seconds, int depth) throws IOException {
        int done = 0;
        for (int p = b.position(); p + 8 <= b.limit(); ) {
            int size = b.getInt(p), type = b.getInt(p + 4);
            if (size < 8 || p + size > b.limit()) return done;
            if ((type == 0x7472616b || type == 0x6d646961) && depth < 3) {      // trak, mdia
                ByteBuffer c = b.duplicate();
                c.limit(p + size).position(p + 8);
                done += walk(c, base, out, seconds, depth + 1);
            } else if ((type == 0x6d766864 || type == 0x746b6864 || type == 0x6d646864) && size >= 20 && b.get(p + 8) == 0) {   // mvhd, tkhd, mdhd
                for (int k = p + 12; k <= p + 16; k += 4) {
                    long t = b.getInt(k) & 0xffffffffL;
                    if (t < FROM || t > TO) continue;
                    ByteBuffer v = ByteBuffer.allocate(4);
                    v.putInt(0, (int) (t - seconds));
                    out.write(v, base + k);
                    done++;
                }
            }
            p += size;
        }
        return done;
    }

    private static ByteBuffer read(FileChannel in, long at, int size) throws IOException {
        ByteBuffer b = ByteBuffer.allocate(size);
        while (b.hasRemaining()) if (in.read(b, at + b.position()) < 0) throw new IOException("ends early");
        b.flip();
        return b;
    }
}
