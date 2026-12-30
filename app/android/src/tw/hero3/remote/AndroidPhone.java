package tw.hero3.remote;

import android.Manifest;
import android.annotation.TargetApi;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.media.MediaScannerConnection;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.MacAddress;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.net.wifi.WifiNetworkSpecifier;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.PatternMatcher;
import android.provider.MediaStore;
import android.provider.Settings;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.function.Consumer;

/** The real phone: Wi-Fi, gallery, sharing. */
final class AndroidPhone implements Phone {
    private final Context context;
    private final Diary diary;
    private final ConnectivityManager nets;
    private final WifiManager wifi;
    private final SharedPreferences notes;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayList<Uri> fresh = new ArrayList<>();             // saved last, for sharing
    private ConnectivityManager.NetworkCallback joined;
    private Finder finder;
    private WifiManager.WifiLock quick;
    private volatile long refused;                                      // when the camera last turned the password down
    volatile MainActivity screen;                                       // null: the app is not open
    volatile Boolean allowed;                                           // the answer to "may it save files?", on old phones

    AndroidPhone(Context context, Diary diary) {
        this.context = context;
        this.diary = diary;
        nets = context.getSystemService(ConnectivityManager.class);
        wifi = context.getSystemService(WifiManager.class);
        notes = context.getSharedPreferences("camera", Context.MODE_PRIVATE);
        if (Build.VERSION.SDK_INT >= 34) listen();
    }

    @TargetApi(34)
    private void listen() {
        try {
            wifi.addLocalOnlyConnectionFailureListener(context.getMainExecutor(), (what, why) -> {
                diary.add("phone: joining failed, reason " + why);
                if (why == WifiManager.STATUS_LOCAL_ONLY_CONNECTION_FAILURE_AUTHENTICATION) refused = System.currentTimeMillis();
            });
        } catch (RuntimeException e) {
            diary.add("no reasons from this phone", e);
        }
    }

    /** tells the search when Wi-Fi is switched on or the person joined a network by hand */
    void watch(Finder finder) {
        this.finder = finder;
        BroadcastReceiver ear = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                finder.nudge();
            }
        };
        IntentFilter when = new IntentFilter(WifiManager.WIFI_STATE_CHANGED_ACTION);
        if (Build.VERSION.SDK_INT >= 33) context.registerReceiver(ear, when, Context.RECEIVER_NOT_EXPORTED);
        else context.registerReceiver(ear, when);
        nets.registerNetworkCallback(new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build(), new ConnectivityManager.NetworkCallback() {
            @Override
            public void onLinkPropertiesChanged(Network n, LinkProperties p) {
                if (cameras(p)) finder.nudge();
            }
        });
    }

    /** the camera hands out the addresses 10.5.5.x */
    private static boolean cameras(LinkProperties p) {
        if (p != null) for (LinkAddress a : p.getLinkAddresses()) if (String.valueOf(a.getAddress().getHostAddress()).startsWith("10.5.5.")) return true;
        return false;
    }

    private static Camera.Road through(Network n) {
        return url -> (HttpURLConnection) n.openConnection(url);
    }

    @Override
    public boolean radio() {
        return wifi.isWifiEnabled();
    }

    @Override
    public boolean canJoin() {
        return Build.VERSION.SDK_INT >= 29;
    }

    @Override
    public boolean vpn() {
        NetworkCapabilities c = nets.getNetworkCapabilities(nets.getActiveNetwork());
        return c != null && c.hasTransport(NetworkCapabilities.TRANSPORT_VPN);
    }

    @Override
    @SuppressWarnings("deprecation")
    public List<Camera.Road> around() {
        List<Camera.Road> all = new ArrayList<>();
        for (Network n : nets.getAllNetworks()) {
            NetworkCapabilities c = nets.getNetworkCapabilities(n);
            if (c != null && c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) && !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) && cameras(nets.getLinkProperties(n))) all.add(through(n));
        }
        return all;
    }

    @Override
    @TargetApi(29)
    public void join(String name, String mac, String password, Joined ear) {
        drop();
        diary.add("phone: join " + (name == null ? "GoPro…" : name) + (mac == null ? "" : " " + mac));
        ConnectivityManager.NetworkCallback mine = new ConnectivityManager.NetworkCallback() {
            private Network here;

            @Override
            public void onAvailable(Network n) {
                here = n;
                ear.in(through(n));
            }

            @Override
            public void onLost(Network n) {
                if (n.equals(here)) ear.lost();
            }

            @Override
            public void onUnavailable() {
                forget(this);
                main.postDelayed(() -> ear.failed(System.currentTimeMillis() - refused < 15000), 400);     // the reason may come a little later
            }
        };
        try {
            WifiNetworkSpecifier.Builder b = new WifiNetworkSpecifier.Builder().setWpa2Passphrase(password);
            if (name == null) b.setSsidPattern(new PatternMatcher("[gG][oO][pP][rR][oO].*", PatternMatcher.PATTERN_ADVANCED_GLOB));      // GOPRO-BP-… or what the person made of it
            else b.setSsid(name);
            if (mac != null) b.setBssid(MacAddress.fromString(mac));
            NetworkRequest r = new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).setNetworkSpecifier(b.build()).build();
            synchronized (this) {
                joined = mine;
            }
            refused = 0;
            nets.requestNetwork(r, mine, main, name == null ? 90000 : 30000);
        } catch (RuntimeException e) {
            diary.add("the phone cannot ask for this network", e);
            forget(mine);
            main.post(() -> ear.failed(e instanceof IllegalArgumentException));
        }
    }

    private synchronized void forget(ConnectivityManager.NetworkCallback c) {
        if (joined == c) joined = null;
    }

    @Override
    public synchronized void drop() {
        if (joined == null) return;
        try {
            nets.unregisterNetworkCallback(joined);
        } catch (IllegalArgumentException e) {
            // it has ended by itself
        }
        joined = null;
    }

    @Override
    public void settings() {
        MainActivity a = screen;
        if (a == null) return;
        a.runOnUiThread(() -> {
            try {
                a.startActivity(new Intent(Build.VERSION.SDK_INT >= 29 ? Settings.Panel.ACTION_WIFI : Settings.ACTION_WIFI_SETTINGS));
            } catch (ActivityNotFoundException e) {
                a.startActivity(new Intent(Settings.ACTION_SETTINGS));
            }
        });
    }

    /** the phone's Wi-Fi must not doze between two packets while the app is on the screen: the live picture would come late */
    @SuppressWarnings("deprecation")
    void quick(boolean on) {
        if (quick == null) {
            quick = wifi.createWifiLock(Build.VERSION.SDK_INT >= 29 ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY : WifiManager.WIFI_MODE_FULL_HIGH_PERF, "HERO3:picture");
            quick.setReferenceCounted(false);
        }
        if (on) quick.acquire();
        else if (quick.isHeld()) quick.release();
    }

    @Override
    public void hold(boolean awake, boolean keys) {
        MainActivity a = screen;
        if (a != null) a.hold(awake, keys);
    }

    @Override
    public boolean shows() {
        return screen != null;
    }

    @Override
    public String show(InputStream pictures, Runnable quit, Consumer<String> ear) {
        MainActivity a = screen;
        return a == null ? "phone: nobody looks" : a.picture.show(pictures, quit, this::signal, ear);
    }

    @Override
    public void place(int[] box) {
        MainActivity a = screen;
        if (a != null) a.picture.place(box);
    }

    @Override
    @SuppressWarnings("deprecation")
    public int[] signal() {
        WifiInfo w = wifi.getConnectionInfo();                          // what the network itself tells about it is as old as the connection
        if (w == null || w.getRssi() < -126) return null;
        return Build.VERSION.SDK_INT < 29 ? new int[]{w.getRssi(), 0, w.getLinkSpeed()} : new int[]{w.getRssi(), w.getRxLinkSpeedMbps(), w.getTxLinkSpeedMbps()};
    }

    @Override
    public byte[] shot() {
        MainActivity a = screen;
        return a == null ? null : a.picture.shot(240);
    }

    /* ---- the gallery */

    private void remember(Uri u) {
        synchronized (fresh) {
            if (u != null && !fresh.contains(u)) fresh.add(u);
        }
    }

    @Override
    public Slot shelf(String folder, String file, long size, long when) throws IOException {
        String name = file.substring(file.indexOf('/') + 1);
        boolean film = name.toUpperCase(Locale.ROOT).endsWith(".MP4");
        if (size > 0 && Environment.getExternalStorageDirectory().getUsableSpace() < size + (100 << 20)) throw new IOException("no space for " + size + " bytes");
        return Build.VERSION.SDK_INT >= 29 ? gallery(folder, name, film, size, when) : directory(folder, name, film, size, when);
    }

    private static long zone(long when) {
        return TimeZone.getDefault().getOffset(when > 0 ? when : System.currentTimeMillis()) / 1000;
    }

    @TargetApi(29)
    private Slot gallery(String folder, String name, boolean film, long size, long when) throws IOException {
        ContentResolver r = context.getContentResolver();
        Uri shelf = film ? MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY) : MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        String place = Environment.DIRECTORY_DCIM + "/" + folder + "/";
        try (Cursor c = r.query(shelf, new String[]{MediaStore.MediaColumns._ID}, "relative_path=? AND _display_name=? AND _size=?", new String[]{place, name, "" + size}, null)) {
            if (c != null && c.moveToFirst()) {
                remember(ContentUris.withAppendedId(shelf, c.getLong(0)));
                return null;
            }
        }
        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        v.put(MediaStore.MediaColumns.MIME_TYPE, film ? "video/mp4" : "image/jpeg");
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, place);
        v.put(MediaStore.MediaColumns.IS_PENDING, 1);
        if (when > 0) v.put(MediaStore.MediaColumns.DATE_TAKEN, when);
        Uri u = r.insert(shelf, v);
        ParcelFileDescriptor f = u == null ? null : r.openFileDescriptor(u, "rw");
        if (f == null) throw new IOException("the gallery takes nothing");
        FileOutputStream out = new FileOutputStream(f.getFileDescriptor());
        return new Slot() {
            @Override
            public OutputStream out() {
                return new OutputStream() {                             // closing it leaves the file open for keep()
                    @Override
                    public void write(int b) throws IOException {
                        out.write(b);
                    }

                    @Override
                    public void write(byte[] b, int from, int n) throws IOException {
                        out.write(b, from, n);
                    }
                };
            }

            @Override
            public void keep() throws IOException {
                if (film) {
                    try {
                        diary.add(name + ": " + Film.shift(new FileInputStream(f.getFileDescriptor()).getChannel(), out.getChannel(), zone(when)) + " times set right");
                    } catch (IOException | RuntimeException e) {
                        diary.add("the clock of " + name, e);
                    }
                }
                f.close();
                ContentValues ready = new ContentValues();
                ready.put(MediaStore.MediaColumns.IS_PENDING, 0);
                if (r.update(u, ready, null, null) < 1) throw new IOException("the gallery has lost " + name);
                remember(u);
            }

            @Override
            public void discard() {
                try {
                    f.close();
                } catch (IOException e) {
                    // goes away anyway
                }
                r.delete(u, null, null);
            }
        };
    }

    /** before Android 10 the gallery is a folder, and the person has to allow it */
    private Slot directory(String folder, String name, boolean film, long size, long when) throws IOException {
        allowed = null;
        MainActivity a = screen;
        for (int i = 0; context.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED; i++) {
            if (a == null || i > 200 || Boolean.FALSE.equals(allowed)) throw new IOException("not allowed to save");
            if (i == 0) a.runOnUiThread(() -> a.requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, MainActivity.SAVE));
            try {
                Thread.sleep(300);
            } catch (InterruptedException e) {
                throw new IOException("stopped");
            }
        }
        File d = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DCIM), folder), done = new File(d, name), part = new File(d, name + ".part");
        if (!d.isDirectory() && !d.mkdirs()) throw new IOException("no folder " + d);
        String[] path = {done.getPath()}, type = {film ? "video/mp4" : "image/jpeg"};
        if (done.length() == size) {
            MediaScannerConnection.scanFile(context, path, type, (p, u) -> remember(u));
            return null;
        }
        OutputStream out = new FileOutputStream(part);
        return new Slot() {
            @Override
            public OutputStream out() {
                return out;
            }

            @Override
            public void keep() throws IOException {
                if (film) {
                    try (RandomAccessFile f = new RandomAccessFile(part, "rw")) {
                        Film.shift(f.getChannel(), f.getChannel(), zone(when));
                    } catch (IOException | RuntimeException e) {
                        diary.add("the clock of " + name, e);
                    }
                }
                if (when > 0) part.setLastModified(when);
                if (!part.renameTo(done)) throw new IOException("cannot name it " + done);
                MediaScannerConnection.scanFile(context, path, type, (p, u) -> remember(u));
            }

            @Override
            public void discard() {
                part.delete();
            }
        };
    }

    @Override
    public void saving(boolean on) {
        if (!on) {
            MainActivity a = screen;
            if (a != null) a.idle();
            else finder.leave();                                        // the app was closed meanwhile
            return;
        }
        synchronized (fresh) {
            fresh.clear();
        }
        MainActivity a = screen;
        if (a != null && Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED && recall("asked", "").isEmpty()) {
            keep("asked", "yes");
            a.runOnUiThread(() -> a.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, MainActivity.NOTES));
        }
        try {
            context.startForegroundService(new Intent(context, SaveService.class));     // it ends by itself
        } catch (RuntimeException e) {
            diary.add("saving goes on only while the app is open", e);
        }
    }

    @Override
    public void share(boolean book) {
        MainActivity a = screen;
        ArrayList<Uri> all = new ArrayList<>();
        if (book) all.add(Logs.ADDRESS);
        else synchronized (fresh) {
            all.addAll(fresh);
        }
        if (a == null || all.isEmpty()) return;
        boolean film = false, photo = false;
        for (Uri u : all) {
            film |= u.toString().contains("/video/");
            photo |= u.toString().contains("/images/");
        }
        Intent i = new Intent(all.size() > 1 ? Intent.ACTION_SEND_MULTIPLE : Intent.ACTION_SEND);
        i.setType(book ? "text/plain" : film && photo ? "*/*" : film ? "video/mp4" : "image/jpeg");
        if (all.size() > 1) i.putParcelableArrayListExtra(Intent.EXTRA_STREAM, all);
        else i.putExtra(Intent.EXTRA_STREAM, all.get(0));
        ClipData c = ClipData.newRawUri("", all.get(0));                // carries the right to read them
        for (int k = 1; k < all.size(); k++) c.addItem(new ClipData.Item(all.get(k)));
        i.setClipData(c);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        a.runOnUiThread(() -> a.startActivity(Intent.createChooser(i, null)));
    }

    /* ---- small things */

    @Override
    public InputStream page(String name) throws IOException {
        return context.getAssets().open(name);
    }

    @Override
    public String recall(String key, String usual) {
        return notes.getString(key, usual);
    }

    @Override
    public void keep(String key, String value) {
        notes.edit().putString(key, value).apply();
    }
}
