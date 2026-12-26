package tw.hero3.remote;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * A little web server inside the phone, only for the app's own page.  It hands the page out, answers everything under /~/
 * itself and passes the rest on to the camera.  So the page needs nothing on the camera's card, and it is the very same page
 * that the camera shows in any browser.
 */
final class Server {
    private static final class Request {
        String method, target, path, query;
        final Map<String, String> head = new HashMap<>();
    }

    private final Phone phone;
    private final Camera camera;
    private final Finder finder;
    private final Saver saver;
    private final Diary diary;
    private final ExecutorService crew = Executors.newCachedThreadPool();
    private final String key;                                   // other apps on the phone do not know it
    private ServerSocket door;

    Server(Phone phone, Camera camera, Finder finder, Saver saver, Diary diary) {
        this.phone = phone;
        this.camera = camera;
        this.finder = finder;
        this.saver = saver;
        this.diary = diary;
        byte[] b = new byte[16];
        new SecureRandom().nextBytes(b);
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x));
        key = s.toString();
    }

    /** -> the address to open.  The port stays the same if possible, because the page's own notes belong to it */
    String start(int port) throws IOException {
        InetAddress self = InetAddress.getByAddress(new byte[]{127, 0, 0, 1});
        try {
            door = new ServerSocket(port, 50, self);
        } catch (IOException e) {
            door = new ServerSocket(0, 50, self);
        }
        Thread t = new Thread(() -> {
            while (!door.isClosed()) {
                try {
                    Socket s = door.accept();
                    crew.execute(() -> serve(s));
                } catch (IOException e) {
                    if (!door.isClosed()) diary.add("server", e);
                }
            }
        }, "server");
        t.setDaemon(true);
        t.start();
        return "http://127.0.0.1:" + door.getLocalPort() + "/?k=" + key;
    }

    private void serve(Socket s) {
        try (Socket x = s) {
            x.setSoTimeout(20000);
            x.setTcpNoDelay(true);
            Request q = hear(x.getInputStream());
            if (q != null) answer(q, x.getOutputStream());
        } catch (IOException e) {
            // the page has lost interest
        } catch (RuntimeException e) {
            diary.add("server", e);
        }
    }

    private static Request hear(InputStream raw) throws IOException {
        InputStream in = new BufferedInputStream(raw);
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int c, last = 0; (c = in.read()) >= 0 && b.size() < 262144; ) {
            if (c == '\r') continue;
            if (c == '\n' && last == '\n') {
                String[] lines = b.toString("ISO-8859-1").split("\n"), first = lines[0].split(" ");
                if (first.length < 2 || !first[1].startsWith("/")) return null;
                Request q = new Request();
                q.method = first[0];
                q.target = first[1];
                int i = q.target.indexOf('?');
                q.path = i < 0 ? q.target : q.target.substring(0, i);
                q.query = i < 0 ? "" : q.target.substring(i + 1);
                for (int n = 1; n < lines.length; n++) {
                    int k = lines[n].indexOf(':');
                    if (k > 0) q.head.put(lines[n].substring(0, k).toLowerCase(Locale.ROOT), lines[n].substring(k + 1).trim());
                }
                return q;
            }
            b.write(c);
            last = c;
        }
        return null;
    }

    private static void send(OutputStream out, int code, String type, byte[] body, String... more) throws IOException {
        StringBuilder h = new StringBuilder("HTTP/1.1 ").append(code).append(code == 200 ? " OK" : " -").append("\r\nConnection: close\r\nCache-Control: no-store\r\nContent-Type: ").append(type).append("\r\nContent-Length: ").append(body.length).append("\r\n");
        for (String m : more) h.append(m).append("\r\n");
        out.write(h.append("\r\n").toString().getBytes(StandardCharsets.ISO_8859_1));
        out.write(body);
        out.flush();
    }

    private static void send(OutputStream out, int code, String text) throws IOException {
        send(out, code, "text/plain; charset=utf-8", text.getBytes(StandardCharsets.UTF_8));
    }

    private void answer(Request q, OutputStream out) throws IOException {
        if (q.path.equals("/") && q.query.equals("k=" + key)) {
            send(out, 302, "text/plain", new byte[0], "Location: /app/?phone", "Set-Cookie: h3=" + key + "; Path=/; HttpOnly; SameSite=Strict");
            return;
        }
        String cookies = q.head.get("cookie");
        if (cookies == null || !(";" + cookies.replace(" ", "") + ";").contains(";h3=" + key + ";")) {
            send(out, 403, "key");
        } else if (!q.method.equals("GET") && !q.method.equals("HEAD")) {
            send(out, 405, "method");
        } else if (q.path.equals("/app/") || q.path.equals("/app/icon.png")) {
            boolean page = q.path.endsWith("/");
            try (InputStream in = phone.page(page ? "index.html" : "icon.png")) {
                send(out, 200, page ? "text/html; charset=utf-8" : "image/png", Camera.read(in, 1 << 24));
            }
        } else if (q.path.startsWith("/~/")) {
            own(q.path.substring(3), q.query, out);
        } else if (q.path.matches("/(gp|videos|live)/.*")) {
            pass(q, out);
        } else {
            send(out, 404, "nothing here");
        }
    }

    /** what the page asks of the app itself */
    private void own(String what, String arg, OutputStream out) throws IOException {
        switch (what) {
            case "ask":
                try {
                    Camera.Reply a = camera.ask(arg);
                    send(out, a.code, "application/octet-stream", a.body);
                } catch (IOException e) {
                    send(out, 504, e.toString());
                }
                return;
            case "state":
                break;
            case "seek":
                finder.seek(arg);
                break;
            case "leave":
                saver.stop();
                finder.leave();
                break;
            case "pass":
                String[] p = arg.split("&", -1);
                finder.use(URLDecoder.decode(p[0], "UTF-8"), p.length > 1 ? URLDecoder.decode(p[1], "UTF-8") : null);
                break;
            case "wifi":
                phone.settings();
                break;
            case "hold":
                phone.hold(arg.startsWith("1"), arg.endsWith("1"));
                break;
            case "save":
                List<String> files = Arrays.asList(arg.split(","));
                saver.add(files);
                break;
            case "stop":
                saver.stop();
                break;
            case "done":
                saver.forget();
                break;
            case "share":
                phone.share(arg.equals("log"));
                break;
            case "note":
                diary.add("page: " + URLDecoder.decode(arg.replace("+", "%2B"), "UTF-8"));
                break;
            case "log":
                int n = arg.matches("\\d{1,7}") ? Integer.parseInt(arg) : 0;
                List<String> lines = diary.since(n);
                send(out, 200, (n + lines.size()) + "\n" + String.join("\n", lines));
                return;
            default:
                send(out, 404, what);
                return;
        }
        send(out, 200, "application/json", ("{\"step\":" + quote(finder.step()) + ",\"busy\":" + finder.busy() + ",\"ssid\":" + quote(camera.name) + ",\"pass\":" + quote(camera.password) + ",\"vpn\":" + phone.vpn() + ",\"save\":" + saver.json() + "}").getBytes(StandardCharsets.UTF_8));
    }

    private static String quote(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32 || c == '<') b.append(String.format("\\u%04x", (int) c));
            else b.append(c);
        }
        return b.append('"').toString();
    }

    private void pass(Request q, OutputStream out) throws IOException {
        HttpURLConnection c = null;
        int code;
        InputStream in;
        try {
            c = camera.open(q.method, q.target, q.head.get("range"));
            code = c.getResponseCode();
            if (code < 100) throw new IOException("no answer");
            in = q.method.equals("HEAD") ? null : code < 400 ? c.getInputStream() : c.getErrorStream();
        } catch (IOException e) {
            if (c != null) c.disconnect();
            if (!q.path.startsWith("/live/")) diary.add(q.method + " " + (q.path.startsWith("/gp/hd2") ? q.path : q.target) + " -> " + e);
            send(out, 504, e.toString());
            return;
        }
        boolean whole = false;
        try {
            StringBuilder h = new StringBuilder("HTTP/1.1 ").append(code).append(" -\r\nConnection: close\r\n");
            for (String k : new String[]{"Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified"}) {
                String v = c.getHeaderField(k);
                if (v != null) h.append(k).append(": ").append(v).append("\r\n");
            }
            h.append(q.path.equals("/gp/gpMediaMetadata") || q.path.endsWith(".THM") ? "Cache-Control: max-age=300\r\n\r\n" : "Cache-Control: no-store\r\n\r\n");
            out.write(h.toString().getBytes(StandardCharsets.ISO_8859_1));
            byte[] b = new byte[32768];
            if (in != null) {
                for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
                in.close();                                     // read to the end: the connection is good for the next request too
                whole = true;
            }
            out.flush();
        } finally {
            if (!whole) c.disconnect();
        }
    }
}
