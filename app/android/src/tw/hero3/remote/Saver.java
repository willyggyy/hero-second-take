package tw.hero3.remote;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.util.ArrayList;
import java.util.List;

/** Copies files from the camera's card into the phone's gallery, one after the other, and goes on where it stopped when the connection breaks. */
final class Saver {
    /** the phone could not write: its memory is full, or it does not allow it */
    private static final class Full extends IOException {
        private static final long serialVersionUID = 1;

        Full(IOException why) {
            super(why);
        }
    }

    private final Phone phone;
    private final Camera camera;
    private final Diary diary;
    private final List<String> todo = new ArrayList<>();
    private Thread thread;
    private boolean stop, waiting, full, usual, lapse;
    private int done, bad, of;
    private long have, whole, rate;
    private String file = "";
    private Runnable again = () -> { };

    Saver(Phone phone, Camera camera, Diary diary) {
        this.phone = phone;
        this.camera = camera;
        this.diary = diary;
    }

    /** what to do when the camera is gone in the middle of a file */
    void whenLost(Runnable what) {
        again = what;
    }

    /** 100GOPRO/GOPR0001.MP4, or lapse:100GOPRO/G0010002.JPG */
    synchronized void add(List<String> files) {
        if (thread == null) {
            done = bad = of = 0;
            stop = full = usual = lapse = false;
            todo.clear();
        }
        for (String f : files) {
            if (f.matches("(lapse:)?[A-Za-z0-9]+/[A-Za-z0-9_]+\\.[A-Za-z0-9]+") && !todo.contains(f)) {
                todo.add(f);
                of++;
                if (f.startsWith("lapse:")) lapse = true;
                else usual = true;
            }
        }
        if (thread != null || todo.isEmpty()) return;
        thread = new Thread(this::run, "saver");
        thread.start();
        phone.saving(true);
    }

    synchronized void stop() {
        stop = true;
        if (thread != null) thread.interrupt();
    }

    synchronized boolean busy() {
        return thread != null;
    }

    /** the person has read how it ended */
    synchronized void forget() {
        if (thread == null) of = 0;
    }

    synchronized String text() {
        return "存到手機 " + Math.min(done + bad + 1, of) + "／" + of + (whole > 0 ? "　" + have * 100 / whole + "%" : "");
    }

    synchronized int percent() {
        return of == 0 ? 0 : (int) ((done + bad + (whole > 0 ? (double) have / whole : 0)) * 100 / of);
    }

    /** null: nothing was ever asked for */
    synchronized String json() {
        if (of == 0) return "null";
        boolean busy = thread != null;
        return "{\"busy\":" + busy + ",\"now\":" + Math.min(done + bad + (busy ? 1 : 0), of) + ",\"of\":" + of + ",\"bad\":" + (busy ? bad : of - done) + ",\"waiting\":" + waiting + ",\"full\":" + full
                + ",\"where\":\"" + (lapse ? usual ? Phone.USUAL + "」和「" + Phone.LAPSE : Phone.LAPSE : Phone.USUAL) + "\",\"rate\":" + (busy ? rate : 0) + ",\"part\":" + (whole > 0 ? String.format(java.util.Locale.ROOT, "%.3f", (double) have / whole) : "0") + "}";
    }

    private void run() {
        long began = System.nanoTime();
        for (; ; ) {
            synchronized (this) {
                if (stop || full || todo.isEmpty()) break;
                file = todo.remove(0);
                have = whole = rate = 0;
            }
            boolean ok = false;
            try {
                ok = copy(file);
            } catch (Full e) {
                full = true;
                diary.add("the phone does not take " + file, e);
            } catch (RuntimeException e) {
                diary.add("saving " + file, e);
            }
            synchronized (this) {
                if (ok) done++;
                else bad++;
                have = whole = 0;
            }
        }
        diary.add("saved " + done + " of " + of + " in " + (System.nanoTime() - began) / 1000000000 + " s" + (stop ? ", stopped" : ""));
        synchronized (this) {
            thread = null;
            waiting = false;
        }
        phone.saving(false);
    }

    private boolean copy(String what) throws Full {
        String file = what.substring(what.indexOf(':') + 1), folder = file.equals(what) ? Phone.USUAL : Phone.LAPSE;
        Phone.Slot slot = null;
        OutputStream out = null;
        int tries = 0;
        long at = 0, all = -1;
        try {
            while (!stop) {
                HttpURLConnection c = null;
                try {
                    c = camera.open("GET", "/videos/DCIM/" + file, at > 0 ? "bytes=" + at + "-" : null);
                    int code = c.getResponseCode();
                    if (code == 404) return false;
                    if (code != 200 && code != 206) throw new IOException("HTTP " + code);
                    long length = c.getContentLengthLong(), skip = code == 200 ? at : 0;
                    all = length < 0 ? -1 : code == 200 ? length : at + length;
                    if (slot == null) {
                        long when = c.getLastModified();        // the camera calls its local time GMT
                        if (when > 0) when -= java.util.TimeZone.getDefault().getOffset(when);
                        try {
                            slot = phone.shelf(folder, file, all, when);
                            if (slot == null) return true;
                            out = slot.out();
                        } catch (IOException e) {
                            throw new Full(e);
                        }
                    }
                    synchronized (this) {
                        have = at;
                        whole = all;
                        waiting = false;
                    }
                    InputStream in = c.getInputStream();
                    byte[] b = new byte[65536];
                    long t = System.nanoTime(), then = at;
                    for (int n; !stop && (n = in.read(b)) > 0; ) {
                        int from = (int) Math.min(skip, n);     // no part of a file, but all of it: pass over what is here already
                        skip -= from;
                        try {
                            out.write(b, from, n - from);
                        } catch (IOException e) {
                            throw new Full(e);
                        }
                        at += n - from;
                        tries = 0;
                        long passed = System.nanoTime() - t;
                        synchronized (this) {
                            have = at;
                            if (passed > 700000000L) {
                                long r = (at - then) * 1000000000L / passed;
                                rate = rate == 0 ? r : (rate * 2 + r) / 3;
                                t += passed;
                                then = at;
                            }
                        }
                    }
                    if (stop) return false;
                    if (all >= 0 && at < all) throw new IOException("ends after " + at + " of " + all);
                    try {
                        out.close();
                        slot.keep();
                    } catch (IOException e) {
                        throw new Full(e);
                    }
                    slot = null;
                    return true;
                } catch (Full e) {
                    throw e;
                } catch (IOException e) {
                    diary.add("saving " + file + " at " + at + ": " + e);
                    if (camera.road == null) again.run();
                    if (camera.recording()) waiting = true;     // it goes on when the recording is over
                    else if (++tries > 20) return false;
                    Thread.sleep(waiting ? 3000 : Math.min(5000, 500 * tries));
                } finally {
                    if (c != null) c.disconnect();
                }
            }
        } catch (InterruptedException e) {
            // stopped
        } finally {
            if (slot != null) {
                try {
                    if (out != null) out.close();
                } catch (IOException e) {
                    // goes away anyway
                }
                slot.discard();
            }
        }
        return false;
    }
}
