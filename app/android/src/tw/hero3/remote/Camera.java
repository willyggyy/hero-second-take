package tw.hero3.remote;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ConnectException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Talks to the camera.  Its Wi-Fi part (port 80) takes the commands, its web server (port 8080) has the files, the program from the card (port 8554)
 *  pushes the live picture. */
final class Camera {
    /** the way to the camera; on the phone it leads through the camera's Wi-Fi and no other network */
    interface Road {
        HttpURLConnection open(URL url) throws IOException;
    }

    static final class Reply {
        final int code;
        final byte[] body;

        Reply(int code, byte[] body) {
            this.code = code;
            this.body = body;
        }
    }

    private static final Pattern QUESTION = Pattern.compile("((?:camera|bacpac)/([A-Za-z]{2}))(?:=([%A-Za-z0-9/._-]*))?");
    private final String wifi, web, live;
    private final Diary diary;
    private final Object line = new Object();                   // the Wi-Fi part answers one question at a time
    private int asked, failed;
    volatile Road road;                                         // null: not connected
    volatile String name = "", mac = "", password = "goprohero";

    Camera(String wifi, String web, String live, Diary diary) {
        this.wifi = wifi;
        this.web = web;
        this.live = live;
        this.diary = diary;
    }

    /** camera/VV=%04, bacpac/se: the same words as in the helper on the card */
    Reply ask(String what) throws IOException {
        Matcher m = QUESTION.matcher(what);
        if (!m.matches()) return new Reply(400, new byte[0]);
        Road r = road;
        if (r == null) throw new ConnectException("not connected");
        /* deleting takes its time; how the camera is comes at once or not at all */
        int patience = m.group(2).matches("D[ALFG]|FO") ? 30000 : what.equals("camera/sx") ? 2500 : 6000;
        long t = System.nanoTime();
        try {
            Reply a = say(r, m.group(1), m.group(3), patience);
            if (a.code == 403 && learn(r)) a = say(r, m.group(1), m.group(3), patience);
            asked++;
            long ms = (System.nanoTime() - t) / 1000000;
            boolean usual = a.code == 200 && ms < 1500 && (m.group(2).matches("sx|se|cv|sd") || a.body.length > 0 && a.body[0] == 0);
            if (!usual) diary.add("ask " + what + " -> " + a.code + " " + hex(a.body, 4) + " " + ms + " ms");
            return a;
        } catch (IOException e) {
            failed++;
            diary.add("ask " + what + " -> " + e + " after " + (System.nanoTime() - t) / 1000000 + " ms (" + failed + " of " + asked + ")");
            throw e;
        }
    }

    private Reply say(Road r, String path, String arg, int patience) throws IOException {
        StringBuilder u = new StringBuilder(wifi).append('/').append(path).append("?t=");
        for (byte b : password.getBytes(StandardCharsets.UTF_8)) {
            char c = (char) (b & 255);
            if (c > 32 && c < 127 && "%&+#\"<>\\^`{|}".indexOf(c) < 0) u.append(c);
            else u.append(String.format("%%%02X", (int) c));
        }
        if (arg != null) u.append("&p=").append(arg);
        synchronized (line) {
            return fetch(r, u.toString(), patience);
        }
    }

    /** Is the camera at the end of this road?  Then it tells its name, address and password, which need no password. */
    boolean meet(Road r) {
        try {
            byte[] b = fetch(r, wifi + "/bacpac/cv", 3000).body;
            int n = b.length > 18 ? b[18] & 255 : 0;
            if (n == 0 || n > 32 || b.length < 19 + n || b[0] != 0) return false;
            name = new String(b, 19, n, StandardCharsets.UTF_8);
            mac = String.format("%02x:%02x:%02x:%02x:%02x:%02x", b[12], b[13], b[14], b[15], b[16], b[17]);
            learn(r);
            return true;
        } catch (IOException e) {
            diary.add("nobody here: " + e);
            return false;
        }
    }

    private boolean learn(Road r) {
        try {
            Reply a = fetch(r, wifi + "/bacpac/sd", 3000);
            int n = a.body.length > 1 ? a.body[1] & 255 : 0;
            if (a.code != 200 || n < 8 || a.body.length < 2 + n) return false;
            password = new String(a.body, 2, n, StandardCharsets.UTF_8);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    /** Is it recording just now?  Then it lets nobody read the card. */
    boolean recording() {
        try {
            byte[] b = ask("camera/sx").body;
            return b.length > 29 && b[29] == 1;
        } catch (IOException e) {
            return false;
        }
    }

    /** a file or program of the camera's web server; whoever asks reads it and disconnects */
    HttpURLConnection open(String method, String target, String range) throws IOException {
        Road r = road;
        if (r == null) throw new ConnectException("not connected");
        HttpURLConnection c = r.open(new URL(web + target));
        c.setRequestMethod(method);
        c.setConnectTimeout(4000);
        c.setReadTimeout(target.startsWith("/gp/gpMediaList") ? 130000 : 20000);        // the list program may take that long, and must not be cut off
        c.setUseCaches(false);
        c.setInstanceFollowRedirects(false);
        c.setRequestProperty("User-Agent", "HERO3");
        c.setRequestProperty("Accept-Encoding", "identity");
        if (range != null) c.setRequestProperty("Range", range);
        return c;
    }

    /** the program from the card.  body: null, or what is sent to it */
    HttpURLConnection push(String target, byte[] body) throws IOException {
        Road r = road;
        if (r == null) throw new ConnectException("not connected");
        HttpURLConnection c = r.open(new URL(live + target));
        c.setConnectTimeout(4000);
        c.setReadTimeout(8000);                                 // it says something every two seconds, even when there is no picture
        c.setUseCaches(false);
        c.setInstanceFollowRedirects(false);
        c.setRequestProperty("User-Agent", "HERO3");
        c.setRequestProperty("Accept-Encoding", "identity");
        c.setRequestProperty("Connection", "close");
        if (body == null) return c;
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setFixedLengthStreamingMode(body.length);
        c.setRequestProperty("Content-Type", "application/octet-stream");
        try (OutputStream o = c.getOutputStream()) {
            o.write(body);
        }
        return c;
    }

    private static Reply fetch(Road r, String url, int patience) throws IOException {
        HttpURLConnection c = r.open(new URL(url));
        try {
            c.setConnectTimeout(Math.min(patience, 3000));
            c.setReadTimeout(patience);
            c.setUseCaches(false);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("User-Agent", "HERO3");        // the camera has room for 768 bytes of request, no more
            c.setRequestProperty("Accept-Encoding", "identity");
            c.setRequestProperty("Connection", "close");
            int code = c.getResponseCode();
            if (code < 0) throw new IOException("no answer");
            return new Reply(code, read(code < 400 ? c.getInputStream() : c.getErrorStream(), 65536));
        } finally {
            c.disconnect();
        }
    }

    static byte[] read(InputStream in, int most) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        if (in == null) return new byte[0];
        byte[] b = new byte[8192];
        for (int n; out.size() < most && (n = in.read(b)) > 0; ) out.write(b, 0, n);
        return out.toByteArray();
    }

    static String hex(byte[] b, int most) {
        StringBuilder s = new StringBuilder("[");
        for (int i = 0; i < b.length && i < most; i++) s.append(String.format(i == 0 ? "%02x" : " %02x", b[i]));
        return s.append(b.length > most ? " …" + b.length + "]" : "]").toString();
    }
}
