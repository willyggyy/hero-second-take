package tw.hero3.remote;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.webkit.WebView;

import java.io.File;
import java.io.IOException;

/** Everything that lives as long as the app does, whether its page is on the screen or not. */
final class Core {
    private static Core one;
    final Diary diary;
    final AndroidPhone phone;
    final Camera camera;
    final Finder finder;
    final Saver saver;
    final String address;

    private Core(Context c) throws IOException {
        diary = new Diary(new File(c.getFilesDir(), "diary.txt"));
        String version = "?", web = "none";
        try {
            version = c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
            PackageInfo w = WebView.getCurrentWebViewPackage();
            if (w != null) web = w.packageName + " " + w.versionName;
        } catch (PackageManager.NameNotFoundException | RuntimeException e) {
            diary.add("versions", e);
        }
        diary.add("---- HERO3 " + version + ", " + Build.MANUFACTURER + " " + Build.MODEL + ", Android " + Build.VERSION.RELEASE + " (" + Build.VERSION.SDK_INT + "), " + web);
        phone = new AndroidPhone(c, diary);
        camera = new Camera("http://10.5.5.9", "http://10.5.5.9:8080", "http://10.5.5.9:8554", diary);
        finder = new Finder(phone, camera, diary);
        saver = new Saver(phone, camera, diary);
        saver.whenLost(finder::follow);
        address = new Server(phone, camera, finder, saver, diary).start(18533);
        phone.watch(finder);
    }

    /** the first call takes a moment and does not belong on the main thread */
    static synchronized Core of(Context c) throws IOException {
        if (one == null) one = new Core(c.getApplicationContext());
        return one;
    }
}
