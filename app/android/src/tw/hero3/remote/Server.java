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
import java.net.SocketTimeoutException;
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
import java.util.function.Consumer;

/**
 * A little web server inside the phone, only for the app's own page.  It hands the page out, answers everything under /~/
 * itself and passes the rest on to the camera.  So the page needs nothing on the camera's card, and it is the very same page
 * that the camera shows in any browser.
 */
final class Server {
    private static final class Request {
        String method, target, path, query;
        final Map<String, String> head = new HashMap<>();
        InputStream body;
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
                q.body = in;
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
        } else if (q.path.matches("/push/\\w{1,64}(/(now|plain|mine))?") && q.method.equals("GET") || q.path.matches("/push/\\w{1,64}/look") && q.method.equals("POST")) {
            push(q, out);
        } else if (!q.method.equals("GET") && !q.method.equals("HEAD")) {
            send(out, 405, "method");
        } else if (q.path.equals("/app/") || q.path.equals("/app/icon.png")) {
            boolean page = q.path.endsWith("/");
            try (InputStream in = phone.page(page ? "index.html" : "icon.png")) {
                send(out, 200, page ? "text/html; charset=utf-8" : "image/png", Camera.read(in, 1 << 24));
            }
        } else if (q.path.startsWith("/~/")) {
            own(q.path.substring(3), q.query, q, out);
        } else if (q.path.matches("/(gp|videos|live)/.*")) {
            pass(q, out);
        } else {
            send(out, 404, "nothing here");
        }
    }

    /** what the page asks of the app itself */
    private void own(String what, String arg, Request q, OutputStream out) throws IOException {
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
            case "live":
                live(arg, q.body, out);
                return;
            case "place":
                if (!arg.matches("-?\\d{1,6}(,-?\\d{1,6}){3}")) break;
                String[] n4 = arg.split(",");
                phone.place(new int[]{Integer.parseInt(n4[0]), Integer.parseInt(n4[1]), Integer.parseInt(n4[2]), Integer.parseInt(n4[3])});
                send(out, 200, "");
                return;
            case "shot":
                byte[] shot = phone.shot();
                if (shot == null) send(out, 404, "nothing to see");
                else send(out, 200, "image/jpeg", shot);
                return;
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

    static String quote(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32 || c == '<') b.append(String.format("\\u%04x", (int) c));
            else b.append(c);
        }
        return b.append('"').toString();
    }

    /** The live picture, shown by the phone itself.  The answer goes on as long as it does and tells the page how it goes; it ends when the page goes away */
    private void live(String key, InputStream page, OutputStream out) throws IOException {
        if (!phone.shows() || !key.matches("\\w{1,64}")) {
            send(out, 501, "this phone leaves it to the browser");
            return;
        }
        HttpURLConnection c = null;
        boolean begun = false;
        try {
            HttpURLConnection way = c = camera.push("/" + key, null);
            int code = c.getResponseCode();
            if (code != 200) {
                send(out, code < 100 ? 504 : code, "the camera says " + code);
                return;
            }
            InputStream in = c.getInputStream();
            Runnable quit = () -> crew.execute(way::disconnect);
            begun = true;
            out.write("HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
            out.flush();
            Consumer<String> ear = line -> {
                synchronized (out) {
                    try {
                        out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                        out.flush();
                    } catch (IOException e) {
                        quit.run();
                    }
                }
            };
            crew.execute(() -> {
                for (boolean on = true; on; ) {
                    try {
                        on = page.read() >= 0;
                    } catch (SocketTimeoutException e) {
                        // the page has nothing to say, and is still there
                    } catch (IOException e) {
                        on = false;
                    }
                }
                quit.run();
            });
            Thread me = Thread.currentThread();
            int usual = me.getPriority();
            me.setPriority(Thread.MAX_PRIORITY);
            try {
                ear.accept("{\"end\":" + quote(phone.show(in, quit, ear)) + "}");
            } finally {
                me.setPriority(usual);
            }
        } catch (IOException e) {
            if (!begun) send(out, 504, e.toString());
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** The live picture, which never ends: every bit of it goes on at once.  And the colour looks, which go the other way */
    private void push(Request q, OutputStream out) throws IOException {
        byte[] body = null;
        if (q.method.equals("POST")) {
            String n = q.head.get("content-length");
            if (n == null || !n.matches("\\d{1,5}")) {
                send(out, 400, "length");
                return;
            }
            body = new byte[Integer.parseInt(n)];
            for (int i = 0, k; i < body.length; i += k) if ((k = q.body.read(body, i, body.length - i)) <= 0) return;
        }
        Thread me = Thread.currentThread();
        int usual = me.getPriority();
        HttpURLConnection c = null;
        boolean begun = false;
        try {
            c = camera.push(q.path.substring(5), body);
            int code = c.getResponseCode();
            if (code < 100) throw new IOException("no answer");
            InputStream in = code < 400 ? c.getInputStream() : c.getErrorStream();
            begun = true;
            me.setPriority(Thread.MAX_PRIORITY);
            out.write(("HTTP/1.1 " + code + " -\r\nConnection: close\r\nContent-Type: application/octet-stream\r\nCache-Control: no-store\r\n\r\n").getBytes(StandardCharsets.ISO_8859_1));
            out.flush();
            byte[] b = new byte[32768];
            if (in != null) for (int n; (n = in.read(b)) > 0; ) {
                out.write(b, 0, n);
                out.flush();
            }
        } catch (IOException e) {
            if (!begun) send(out, 504, e.toString());           // later: the page has gone, or the camera is silent.  The page finds that out itself
        } finally {
            me.setPriority(usual);
            if (c != null) c.disconnect();
        }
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
