package tw.hero3.remote;

import android.annotation.TargetApi;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.Process;
import android.view.Choreographer;
import android.view.Gravity;
import android.view.PixelCopy;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.FrameLayout;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import java.util.function.Supplier;

/**
 * The live picture on a surface of its own under the page, which has a hole there.  A browser gives a picture back only after the decoder has taken four to
 * eight more, 55 to 70 ms on a Galaxy S24+; here the decoder is asked to hold nothing back, and what it has done goes to the display without a detour.
 */
final class Picture implements SurfaceHolder.Callback, Choreographer.FrameCallback {
    private static final byte[] MARK = {0, 0, 0, 1};
    private final SurfaceView view;
    private final Handler main = new Handler(Looper.getMainLooper()), work;
    private final int[] box = new int[4];               // left, top, width, height that the page has for it
    private int w = 4, h = 3;                           // the picture's shape
    private Surface surface;
    private Showing now;
    private final SharedPreferences notes;
    private List<String[]> ways;                        // decoder and how many of its extras, the quickest first
    private int way;                                    // the one in use: the first that gives pictures
    private long step = 16666667, pulse;                // of the display, nanoseconds: from one to the next, and the last one
    private final long[] steps = new long[9];
    private int stepped;

    Picture(FrameLayout frame) {
        notes = frame.getContext().getSharedPreferences("picture", Context.MODE_PRIVATE);
        view = new SurfaceView(frame.getContext());
        view.setVisibility(View.GONE);
        view.getHolder().addCallback(this);
        frame.addView(view, 0, new FrameLayout.LayoutParams(4, 3, Gravity.TOP | Gravity.START));
        HandlerThread t = new HandlerThread("picture", Process.THREAD_PRIORITY_URGENT_DISPLAY);
        t.start();
        work = new Handler(t.getLooper());
    }

    /* ---- the surface */

    @Override
    public synchronized void surfaceCreated(SurfaceHolder s) {
        surface = s.getSurface();
        notifyAll();
    }

    @Override
    public void surfaceChanged(SurfaceHolder s, int format, int w, int h) {
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder s) {
        Showing old;
        synchronized (this) {
            surface = null;
            old = now;
        }
        if (old != null) old.stop("surface gone");       // nothing may draw on it any more when this returns
    }

    private synchronized Surface surface(long patience) throws IOException {
        long end = System.currentTimeMillis() + patience;
        try {
            for (long left; surface == null && (left = end - System.currentTimeMillis()) > 0; ) wait(left);
        } catch (InterruptedException e) {
            throw new IOException("stopped");
        }
        if (surface == null) throw new IOException("phone: no surface");
        return surface;
    }

    void place(int[] b) {
        main.post(() -> {
            System.arraycopy(b, 0, box, 0, 4);
            lay();
        });
    }

    private void lay() {
        double s = Math.min(box[2] / (double) w, box[3] / (double) h);
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(Math.max(4, (int) Math.round(w * s)), Math.max(4, (int) Math.round(h * s)), Gravity.TOP | Gravity.START);
        p.leftMargin = box[0] + (box[2] - p.width) / 2;
        p.topMargin = box[1] + (box[3] - p.height) / 2;
        view.setLayoutParams(p);
    }

    /** a small copy of what is to be seen, as JPEG.  null: nothing */
    byte[] shot(int wide) {
        Showing s = now;
        if (s == null || s.shown == 0) return null;
        Bitmap b = Bitmap.createBitmap(wide, Math.max(2, wide * h / w), Bitmap.Config.ARGB_8888);
        CountDownLatch done = new CountDownLatch(1);
        int[] how = {-1};
        try {
            PixelCopy.request(view, b, r -> {
                how[0] = r;
                done.countDown();
            }, main);
            if (!done.await(1, TimeUnit.SECONDS) || how[0] != PixelCopy.SUCCESS) return null;
        } catch (IllegalArgumentException | InterruptedException e) {
            return null;
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 85, out);
        return out.toByteArray();
    }

    /* ---- showing */

    /** Shows what comes in until it ends, or until quit has been called.  ear hears lines of JSON for the page.  -> why it has ended */
    String show(InputStream in, Runnable quit, Supplier<int[]> signal, Consumer<String> ear) {
        Showing s = new Showing(in, quit, signal, ear);
        synchronized (this) {
            if (now != null) now.stop("another one");
            now = s;
        }
        main.post(() -> view.setVisibility(View.VISIBLE));
        work.post(() -> {
            Choreographer.getInstance().removeFrameCallback(this);
            Choreographer.getInstance().postFrameCallback(this);
        });
        work.postDelayed(s.beat, 1000);
        String why;
        try {
            why = s.run();
        } finally {
            s.stop("over");
            synchronized (this) {
                if (now == s) {
                    now = null;
                    main.post(() -> {
                        if (now == null) view.setVisibility(View.GONE);
                    });
                }
            }
        }
        return why;
    }

    /** each step of the display, on the thread that hands out the pictures */
    @Override
    public void doFrame(long at) {
        if (now == null) return;
        Choreographer.getInstance().postFrameCallback(this);
        long far = at - pulse;
        pulse = at;
        if (far < 4000000 || far > 40000000) return;
        steps[stepped++ % steps.length] = far;
        if (stepped < steps.length) return;
        long[] all = steps.clone();
        Arrays.sort(all);
        step = all[all.length / 3];                      // one is missed now and then
    }

    /** nobody will need it any more */
    void end() {
        Showing s = now;
        if (s != null) s.stop("the window is closed");
        work.getLooper().quitSafely();
    }

    /** the decoders of this phone for such pictures, the quickest first */
    private static List<String[]> decoders() {
        List<String> quick = new ArrayList<>(), usual = new ArrayList<>(), slow = new ArrayList<>();
        for (MediaCodecInfo c : new MediaCodecList(MediaCodecList.ALL_CODECS).getCodecInfos()) {
            String n = c.getName(), low = n.toLowerCase(Locale.ROOT);
            if (c.isEncoder() || low.endsWith(".secure") || !Arrays.asList(c.getSupportedTypes()).contains(MediaFormat.MIMETYPE_VIDEO_AVC)) continue;
            boolean soft = Build.VERSION.SDK_INT >= 29 ? !c.isHardwareAccelerated() : low.startsWith("omx.google.") || low.startsWith("c2.android.");
            boolean told = Build.VERSION.SDK_INT >= 30 && c.getCapabilitiesForType(MediaFormat.MIMETYPE_VIDEO_AVC).isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_LowLatency);
            (soft ? slow : told || low.contains("low_latency") ? quick : usual).add(n);
        }
        quick.addAll(usual);
        quick.addAll(slow);
        List<String[]> out = new ArrayList<>();
        for (String n : quick) for (String frills : new String[]{"2", "1", "0"}) out.add(new String[]{n, frills});
        return out;
    }

    private static MediaFormat format(Reel.Kind k, String name, int frills) {
        MediaFormat f = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, k.w, k.h);
        f.setByteBuffer("csd-0", marked(k.sps));
        f.setByteBuffer("csd-1", marked(k.pps));
        f.setInteger(MediaFormat.KEY_PRIORITY, 0);
        if (frills < 1) return f;
        if (Build.VERSION.SDK_INT >= 30) f.setInteger(MediaFormat.KEY_LOW_LATENCY, 1);
        if (frills < 2) return f;
        String n = name.toLowerCase(Locale.ROOT);         // what the makers of the phones' chips call it
        if (n.contains("qti") || n.contains("qcom")) {
            f.setInteger("vendor.qti-ext-dec-picture-order.enable", 1);
            f.setInteger("vendor.qti-ext-dec-low-latency.enable", 1);
            f.setInteger(MediaFormat.KEY_OPERATING_RATE, Short.MAX_VALUE);
        } else if (n.contains("exynos")) f.setInteger("vendor.rtc-ext-dec-low-latency.enable", 1);
        else if (n.contains("mtk") || n.contains("mediatek")) f.setInteger("vdec-lowlatency", 1);
        else if (n.contains("hisi")) {
            f.setInteger("vendor.hisi-ext-low-latency-video-dec.video-scene-for-low-latency-req", 1);
            f.setInteger("vendor.hisi-ext-low-latency-video-dec.video-scene-for-low-latency-rdy", -1);
        }
        return f;
    }

    private static ByteBuffer marked(byte[] b) {
        ByteBuffer x = ByteBuffer.allocate(b.length + 4);
        x.put(MARK).put(b).flip();
        return x;
    }

    /** one connection to the camera */
    private final class Showing {
        final Reel reel;
        final Runnable quit;
        final Supplier<int[]> signal;
        final Consumer<String> ear;
        private Decoder decoder;
        private volatile String over;
        private double pace = 16.7;                     // between two pictures, milliseconds
        volatile int shown;
        int done, late, holes;                          // holes: times that a picture stood still for more than 50 ms
        double ms, longest;
        long last;                                      // when a picture came on the display

        /* when a picture is due: the time it has in the stream plus base, see screen() in the page */
        private Double base;
        private double lowest = Double.MAX_VALUE;
        private final ArrayDeque<double[]> seen = new ArrayDeque<>();
        private long taken;                             // the last step of the display that has a picture already

        Showing(InputStream in, Runnable quit, Supplier<int[]> signal, Consumer<String> ear) {
            this.quit = quit;
            this.signal = signal;
            this.ear = ear;
            reel = new Reel(in);
        }

        String run() {
            double before = 0;
            boolean going = false;
            Reel.Kind kind = null;
            try {
                while (over == null) {
                    Reel.Shot s = reel.next();
                    if (s.kind != null) kind = s.kind;
                    if (s.kind != null || decoder != null && decoder.mute()) {
                        Decoder old = decoder;
                        decoder = null;
                        if (old != null) old.close();
                        if (s.kind == null) way++;
                        Decoder d = new Decoder(kind, surface(3000));
                        synchronized (this) {
                            if (over != null) d.close();
                            else decoder = d;
                        }
                        going = false;
                    }
                    if (s.anew) work.post(this::afresh);
                    else pace += (Math.min(100, s.time - before) - pace) * .05;
                    before = s.time;
                    Decoder d = decoder;
                    if (d == null || !going && !s.key) continue;
                    going = true;
                    d.take(s);
                }
            } catch (IOException | RuntimeException e) {
                synchronized (this) {
                    if (over == null) over = e instanceof java.io.EOFException ? "closed" : e instanceof IOException && e.getMessage() != null ? e.getMessage() : e.toString();
                }
            }
            return over;
        }

        void stop(String why) {
            Decoder d;
            synchronized (this) {
                if (over == null) over = why;
                d = decoder;
                decoder = null;
            }
            work.removeCallbacks(beat);
            if (d != null) d.close();
            quit.run();
        }

        final Runnable beat = new Runnable() {
            @Override
            public void run() {
                if (over != null) return;
                work.postDelayed(this, 1000);
                long behind = reel.behind();
                if (behind < 0) {
                    stop("quiet, " + (reel.said.isEmpty() ? "nothing said" : reel.said));
                    return;
                }
                if (last != 0 && System.nanoTime() - last > longest * 1e6) longest = (System.nanoTime() - last) / 1e6;
                int[] w = signal.get();
                double[] p = reel.pauses();
                ear.accept(String.format(Locale.ROOT, "{\"facts\":{\"came\":%d,\"lost\":%d,\"bytes\":%d,\"behind\":%d,\"said\":%s,\"shown\":%d,\"late\":%d,\"done\":%d,\"ms\":%.1f,\"step\":%.2f,\"tick\":%.2f,\"holes\":%d,\"longest\":%.0f,\"wait\":%.1f,\"pause\":%.0f,\"skip\":%.0f,\"signal\":%s}}",
                        reel.came, reel.lost, reel.bytes, behind, Server.quote(reel.said), shown, late, done, ms, pace, step / 1e6, holes, longest, base == null ? 0 : base - lowest, p[0], p[1], Arrays.toString(w)));
                longest = 0;
            }
        };

        private void afresh() {
            base = null;
            seen.clear();
            lowest = Double.MAX_VALUE;
        }

        /** the decoder has done a picture.  -> when it is to come on, or 0: another one has its place */
        private long due(double time) {
            double at = Reel.clock(), off = at - time;
            if (base == null) base = off;
            if (off < lowest - 5) seen.clear();         // the way has become shorter
            seen.add(new double[]{at, off});
            while (seen.peek()[0] < at - 3000) seen.poll();
            double[] all = new double[seen.size()];
            int n = 0;
            for (double[] x : seen) all[n++] = x[1];
            Arrays.sort(all);
            double goal = all[Math.min(n - 1, (int) (n * (step > 14000000 ? .96 : .98)))];
            lowest = all[0];
            base = goal < base - 80 ? goal : base + (goal > base ? Math.min(20, (goal - base) * .3) : Math.max(-.6, goal - base));
            long due = Math.round((base + time) * 1e6), now = Math.round(at * 1e6);
            long from = pulse, one = step;
            if (now - from > 100000000) return Math.max(due, now);
            /* A display has steps of its own.  The pictures come on in even steps as long as that is right to within most of a step, so none stays twice as long as the next */
            double right = (due - from) / (double) one;
            long had = Math.round((taken - from) / (double) one), even = had + Math.max(1, Math.round(pace * 1e6 / one)), k = Math.max(Math.abs(right - even) < .8 ? even : Math.round(right), (now - from) / one + 1);
            if (k <= had) {
                if (had + 1 - right > 1.6) return 0;
                k = had + 1;
            }
            taken = from + k * one;
            return taken - one * 4 / 5;
        }

        /** One decoder for one kind of pictures */
        private final class Decoder extends MediaCodec.Callback {
            private MediaCodec codec;
            private final ArrayBlockingQueue<Integer> free = new ArrayBlockingQueue<>(64);
            private final ConcurrentHashMap<Long, Long> given = new ConcurrentHashMap<>();
            private final Set<Long> whole = ConcurrentHashMap.newKeySet();
            private boolean closed;
            private volatile boolean gave;
            private int took;
            private double since;

            Decoder(Reel.Kind k, Surface to) throws IOException {
                String why = "none is left";
                if (ways == null) {
                    ways = decoders();
                    String kept = notes.getString(Build.FINGERPRINT, "");
                    for (int i = 0; i < ways.size(); i++) if (String.join(" ", ways.get(i)).equals(kept)) way = i;
                }
                for (; way < ways.size() && codec == null; way++) {
                    String name = ways.get(way)[0];
                    int frills = Integer.parseInt(ways.get(way)[1]);
                    MediaCodec c = null;
                    try {
                        c = MediaCodec.createByCodecName(name);
                        c.setCallback(this, work);
                        c.configure(format(k, name, frills), to, null, 0);
                        c.setOnFrameRenderedListener(this::seen, work);
                        codec = c;
                        c.start();
                        ear.accept("{\"note\":" + Server.quote("decoder " + name + " " + k.w + "x" + k.h + ", extras " + frills) + "}");
                        break;
                    } catch (IOException | RuntimeException e) {
                        why = name + ": " + e;
                        codec = null;
                        free.clear();
                        if (c != null) c.release();
                    }
                }
                if (codec == null) {
                    way = 0;
                    throw new IOException("decoder: " + why);
                }
                if (Build.VERSION.SDK_INT >= 30) rate(to);
            }

            @TargetApi(30)
            private void rate(Surface to) {
                try {
                    to.setFrameRate(120, Surface.FRAME_RATE_COMPATIBILITY_FIXED_SOURCE);     // more steps of the display: a picture waits less for the next one
                } catch (RuntimeException e) {
                    // the display does what it likes
                }
            }

            void take(Reel.Shot s) throws IOException {
                Integer i;
                try {
                    i = free.poll(1500, TimeUnit.MILLISECONDS);
                } catch (InterruptedException e) {
                    throw new IOException("stopped");
                }
                if (over != null) return;
                if (i == null) throw new IOException("decoder: gives nothing");
                long time = Math.round(s.time * 1000);
                synchronized (this) {
                    if (closed) return;
                    try {
                        ByteBuffer b = codec.getInputBuffer(i);
                        b.clear();
                        for (int[] p : s.parts) b.put(MARK).put(s.data, p[0], p[1] - p[0]);
                        given.put(time, System.nanoTime());
                        if (s.key) whole.add(time);
                        if (took++ == 0) since = Reel.clock();
                        codec.queueInputBuffer(i, 0, b.position(), time, s.key ? MediaCodec.BUFFER_FLAG_KEY_FRAME : 0);
                    } catch (RuntimeException e) {
                        throw new IOException("decoder: " + e);
                    }
                }
            }

            /** it takes the pictures but gives none back */
            boolean mute() {
                return !gave && took > 9 && Reel.clock() - since > 700;
            }

            @Override
            public void onInputBufferAvailable(MediaCodec c, int i) {
                free.offer(i);
            }

            @Override
            public synchronized void onOutputBufferAvailable(MediaCodec c, int i, MediaCodec.BufferInfo b) {
                if (closed) return;
                if (!gave) {
                    gave = true;
                    notes.edit().putString(Build.FINGERPRINT, String.join(" ", ways.get(way))).apply();
                }
                Long from = given.remove(b.presentationTimeUs);
                if (given.size() > 200) given.clear();
                done++;
                if (from != null) ms += (System.nanoTime() - from) / 1e6;
                long due = b.size == 0 && b.flags != 0 ? 0 : due(b.presentationTimeUs / 1000.0);
                /* A picture that needs no other is kept so small that it is coarse; the one after it is fine again.  Nobody misses it while the others come */
                boolean coarse = whole.remove(b.presentationTimeUs) && pace < 25 && System.nanoTime() - last < 60000000;
                try {
                    if (due == 0 || coarse) {
                        if (!coarse) late++;
                        c.releaseOutputBuffer(i, false);
                    } else c.releaseOutputBuffer(i, due);
                } catch (IllegalStateException e) {
                    stop("decoder: " + e);
                }
            }

            private void seen(MediaCodec c, long time, long at) {
                if (last != 0 && at > last) {
                    double far = (at - last) / 1e6;
                    if (far > longest) longest = far;
                    if (far > 50) holes++;
                }
                last = at;
                shown++;
            }

            @Override
            public void onError(MediaCodec c, MediaCodec.CodecException e) {
                stop("decoder: " + e.getDiagnosticInfo());
            }

            @Override
            public void onOutputFormatChanged(MediaCodec c, MediaFormat f) {
                int w = f.getInteger(MediaFormat.KEY_WIDTH), h = f.getInteger(MediaFormat.KEY_HEIGHT);
                if (f.containsKey("crop-right") && f.containsKey("crop-left")) w = f.getInteger("crop-right") + 1 - f.getInteger("crop-left");
                if (f.containsKey("crop-bottom") && f.containsKey("crop-top")) h = f.getInteger("crop-bottom") + 1 - f.getInteger("crop-top");
                int x = w, y = h;
                main.post(() -> {
                    Picture.this.w = x;
                    Picture.this.h = y;
                    lay();
                });
                ear.accept("{\"size\":[" + w + "," + h + "]}");
            }

            void close() {
                synchronized (this) {
                    if (closed) return;
                    closed = true;
                }
                try {
                    codec.release();
                } catch (RuntimeException e) {
                    // it had come to an end already
                }
            }
        }
    }
}
