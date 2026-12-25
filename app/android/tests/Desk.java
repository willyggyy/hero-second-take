package tw.hero3.remote;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The Android app without the phone: the same server and the same logic, with a stand-in for what only a phone can do.
 * java tw.hero3.remote.Desk PORT CAMERA_WIFI_PORT CAMERA_WEB_PORT APP_FOLDER WORK_FOLDER
 * Commands in the file WORK_FOLDER/cmd:  radio on|off   manual on|off   old on|off   wrong on|off   othermac on|off   vpn on|off   full on|off   away   quit
 */
final class Desk implements Phone {
    private final int wifi;
    private final File app, work;
    private final Map<String, String> notes = new HashMap<>();
    private final Map<String, Boolean> is = new HashMap<>();
    private volatile Joined ear;
    private volatile int turn;

    private Desk(int wifi, File app, File work) {
        this.wifi = wifi;
        this.app = app;
        this.work = work;
        is.put("radio", true);
    }

    private boolean is(String what) {
        return is.getOrDefault(what, false);
    }

    private static void tell(String s) {
        System.out.println(s);
        System.out.flush();
    }

    private static HttpURLConnection open(URL u) throws IOException {
        return (HttpURLConnection) u.openConnection();
    }

    /** the pretend camera says whether its Wi-Fi is on */
    private boolean near() {
        try {
            HttpURLConnection c = open(new URL("http://127.0.0.1:" + wifi + "/button/look"));
            return new String(Camera.read(c.getInputStream(), 9999), StandardCharsets.UTF_8).contains("\"wifi\": true");
        } catch (IOException e) {
            return false;
        }
    }

    @Override
    public boolean radio() {
        return is("radio");
    }

    @Override
    public boolean canJoin() {
        return !is("old");
    }

    @Override
    public boolean vpn() {
        return is("vpn");
    }

    @Override
    public List<Camera.Road> around() {
        List<Camera.Road> all = new ArrayList<>();
        if (is("manual") && near()) all.add(Desk::open);
        return all;
    }

    @Override
    public void join(String name, String mac, String password, Joined ear) {
        int me = ++turn;
        tell("join " + name + " " + mac + " " + password);
        this.ear = ear;
        new Thread(() -> {
            try {
                for (int i = 0; i < 20 && me == turn; i++) {
                    Thread.sleep(200);
                    if (i > 4 && near() && !(mac != null && is("othermac"))) {
                        if (is("wrong")) ear.failed(true);
                        else ear.in(Desk::open);
                        return;
                    }
                }
            } catch (InterruptedException e) {
                return;
            }
            if (me == turn) ear.failed(false);
        }).start();
    }

    @Override
    public void drop() {
        turn++;
        ear = null;
        tell("drop");
    }

    @Override
    public void settings() {
        tell("settings");
    }

    @Override
    public void hold(boolean awake, boolean keys) {
        tell("hold " + awake + " " + keys);
    }

    @Override
    public Slot shelf(String file, long size, long when) throws IOException {
        File f = new File(work, file.substring(file.indexOf('/') + 1)), part = new File(f.getPath() + ".part");
        if (f.length() == size) return null;
        if (is("full")) throw new IOException("no space left");
        OutputStream out = new FileOutputStream(part);
        return new Slot() {
            @Override
            public OutputStream out() {
                return out;
            }

            @Override
            public void keep() throws IOException {
                if (when > 0) part.setLastModified(when);
                if (!part.renameTo(f)) throw new IOException("rename");
            }

            @Override
            public void discard() {
                part.delete();
            }
        };
    }

    @Override
    public void saving(boolean on) {
        tell("saving " + on);
    }

    @Override
    public void share(boolean diary) {
        tell("share " + diary);
    }

    @Override
    public InputStream page(String name) throws IOException {
        return new FileInputStream(new File(app, name));
    }

    @Override
    public String recall(String key, String usual) {
        return notes.getOrDefault(key, usual);
    }

    @Override
    public void keep(String key, String value) {
        notes.put(key, value);
    }

    public static void main(String[] a) throws Exception {
        if (a[0].equals("film")) {
            try (java.io.RandomAccessFile f = new java.io.RandomAccessFile(a[1], "rw")) {
                tell("" + Film.shift(f.getChannel(), f.getChannel(), Long.parseLong(a[2])));
            } catch (IOException e) {
                tell("0");
            }
            return;
        }
        Desk phone = new Desk(Integer.parseInt(a[1]), new File(a[3]), new File(a[4]));
        phone.work.mkdirs();
        Diary diary = new Diary(new File(phone.work, "diary.txt"));
        Camera camera = new Camera("http://127.0.0.1:" + a[1], "http://127.0.0.1:" + a[2], diary);
        Finder finder = new Finder(phone, camera, diary);
        Saver saver = new Saver(phone, camera, diary);
        saver.whenLost(finder::follow);
        String address = new Server(phone, camera, finder, saver, diary).start(Integer.parseInt(a[0]));
        try (FileOutputStream f = new FileOutputStream(new File(phone.work, "address.txt"))) {
            f.write(address.getBytes(StandardCharsets.UTF_8));
        }
        tell("open " + address);
        File cmd = new File(phone.work, "cmd");
        for (; ; Thread.sleep(50)) {
            if (!cmd.exists()) continue;
            Thread.sleep(20);
            String all;
            try (InputStream in = new FileInputStream(cmd)) {
                all = new String(Camera.read(in, 9999), StandardCharsets.UTF_8);
            }
            if (!cmd.delete()) continue;
            for (String s : all.split("\\s*\\n\\s*")) {
                String[] w = s.trim().split(" ");
                if (w[0].equals("quit")) System.exit(0);
                else if (w[0].equals("away")) {
                    Joined e = phone.ear;
                    if (e != null) e.lost();
                } else if (w.length > 1) {
                    phone.is.put(w[0], w[1].equals("on"));
                    finder.nudge();
                }
            }
        }
    }
}
