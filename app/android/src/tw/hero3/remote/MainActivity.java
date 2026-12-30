package tw.hero3.remote;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.io.IOException;

/** One window with the page in it.  What the phone itself has to do for the page is here and in AndroidPhone. */
public final class MainActivity extends Activity {
    static final int SAVE = 1, NOTES = 2;
    private static final String RECORD = "tw.hero3.remote.RECORD";      // a long press on the app's icon offers it
    private static final long PATIENCE = 8000;                          // how long the camera's Wi-Fi is kept for somebody who left the app
    private final Handler later = new Handler(Looper.getMainLooper());
    private FrameLayout frame;
    Picture picture;                                                    // the live one, under the page
    private WebView web;
    private View film;                                                  // a clip that fills the screen
    private WebChromeClient.CustomViewCallback filmOver;
    private Core core;
    private boolean keys, open, eager;                                  // eager: record as soon as the camera answers
    private int usual, falls;

    @Override
    @SuppressWarnings("deprecation")
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        frame = new FrameLayout(this);
        frame.setBackgroundColor(getColor(R.color.shell));
        setContentView(frame);
        picture = new Picture(frame);
        usual = getWindow().getDecorView().getSystemUiVisibility();
        bars();
        try {
            web = new WebView(this);
        } catch (RuntimeException e) {
            tell("這支手機的「Android System WebView」不能用，請到 Play 商店更新它。\n\n" + e);
            return;
        }
        prepare();
        eager = saved == null && RECORD.equals(getIntent().getAction());
        frame.addView(web, new FrameLayout.LayoutParams(-1, -1));
        new Thread(() -> {
            try {
                Core c = Core.of(this);
                runOnUiThread(() -> begin(c));
            } catch (IOException | RuntimeException e) {
                runOnUiThread(() -> tell("App 沒有啟動成功。把它從最近使用的程式裡關掉，再打開一次。\n\n" + e));
            }
        }, "start").start();
    }

    private void begin(Core c) {
        if (isDestroyed()) return;
        core = c;
        c.phone.screen = this;
        c.phone.quick(open);
        web.loadUrl(c.address);
        PackageInfo w = WebView.getCurrentWebViewPackage();
        try {
            if (w != null && Integer.parseInt(w.versionName.split("\\.")[0]) < 111) tell("這支手機的「Android System WebView」太舊（" + w.versionName + "），畫面可能會亂掉。請到 Play 商店更新它。\n\n按一下這裡繼續");
        } catch (RuntimeException e) {
            // an unusual version number says nothing
        }
    }

    @SuppressWarnings("SetJavaScriptEnabled")
    private void prepare() {
        web.setBackgroundColor(0);                                      // the page paints itself, except where the picture is
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setTextZoom(Math.max(90, Math.min(s.getTextZoom(), 115)));    // very large print would push the shutter off the screen
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !"127.0.0.1".equals(r.getUrl().getHost());
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                falls = 0;
                if (eager && url.contains("/app/")) start();
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (!r.isForMainFrame() || core == null) return;
                core.diary.add("page: " + e.getErrorCode() + " " + e.getDescription());
                if (falls++ < 3) later.postDelayed(() -> v.loadUrl(core.address), 500);
                else tell("畫面打不開（" + e.getDescription() + "）。把 App 關掉再打開一次。");
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                if (core != null) core.diary.add("the page has died, " + (d.didCrash() ? "crash" : "no memory"));
                recreate();
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                if (core != null && m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) core.diary.add("console: " + m.message() + " " + m.lineNumber());
                return true;
            }

            @Override
            public void onShowCustomView(View v, CustomViewCallback over) {
                if (film != null) {
                    over.onCustomViewHidden();
                    return;
                }
                film = v;
                filmOver = over;
                v.setBackgroundColor(0xff000000);
                frame.addView(v, new FrameLayout.LayoutParams(-1, -1));
                bars();
            }

            @Override
            public void onHideCustomView() {
                if (film == null) return;
                frame.removeView(film);
                film = null;
                filmOver.onCustomViewHidden();
                bars();
            }
        });
    }

    /** says something in place of the page; a tap takes it away */
    private void tell(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(17);
        t.setTextColor(getColor(R.color.ink));
        t.setBackgroundColor(getColor(R.color.shell));
        t.setGravity(Gravity.CENTER);
        int p = Math.round(28 * getResources().getDisplayMetrics().density);
        t.setPadding(p, p, p, p);
        t.setOnClickListener(frame::removeView);
        frame.addView(t, new FrameLayout.LayoutParams(-1, -1));
    }

    /** a phone held sideways has no room for the system's bars */
    @SuppressWarnings("deprecation")
    private void bars() {
        Configuration c = getResources().getConfiguration();
        boolean hide = film != null || c.orientation == Configuration.ORIENTATION_LANDSCAPE && c.smallestScreenWidthDp < 600;
        View d = getWindow().getDecorView();
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController w = d.getWindowInsetsController();
            if (w == null) return;
            w.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            if (hide) w.hide(WindowInsets.Type.systemBars());
            else w.show(WindowInsets.Type.systemBars());
        } else {
            d.setSystemUiVisibility(hide ? usual | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION : usual);
        }
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        bars();
    }

    @Override
    public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) bars();
    }

    /* ---- what the page asks for */

    void hold(boolean awake, boolean keys) {
        runOnUiThread(() -> {
            this.keys = keys;
            if (awake) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }

    /** the volume keys are the shutter while the picture is on the screen; a Bluetooth button for selfies sends the same keys */
    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        if (keys && web != null && (k == KeyEvent.KEYCODE_VOLUME_UP || k == KeyEvent.KEYCODE_VOLUME_DOWN || k == KeyEvent.KEYCODE_CAMERA)) {
            if (e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) web.evaluateJavascript("phoneKey()", null);
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (film != null) {
            web.getWebChromeClient().onHideCustomView();
            return;
        }
        if (web == null) super.onBackPressed();
        else web.evaluateJavascript("phoneBack()", v -> {
            if (!"true".equals(v)) moveTaskToBack(true);
        });
    }

    @Override
    public void onRequestPermissionsResult(int what, String[] names, int[] answers) {
        if (what == SAVE && core != null) core.phone.allowed = answers.length > 0 && answers[0] == PackageManager.PERMISSION_GRANTED;
    }

    /* ---- coming and going */

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (RECORD.equals(i.getAction())) start();
    }

    private void start() {
        eager = true;
        if (web != null) web.evaluateJavascript("typeof phoneStart === 'function' && (phoneStart(), 1)", v -> {
            if ("1".equals(v)) eager = false;
        });
    }

    @Override
    protected void onStart() {
        super.onStart();
        open = true;
        later.removeCallbacks(leave);
        if (core != null) core.phone.quick(true);
        if (web != null) web.onResume();
    }

    @Override
    protected void onStop() {
        super.onStop();
        open = false;
        if (core != null) core.phone.quick(false);
        if (web != null) web.onPause();
        later.postDelayed(leave, PATIENCE);
    }

    /** files are saved: if nobody looks, the phone can have its usual Wi-Fi back */
    void idle() {
        runOnUiThread(() -> {
            if (!open) later.postDelayed(leave, PATIENCE);
        });
    }

    private final Runnable leave = new Runnable() {
        @Override
        public void run() {
            MainActivity now = core == null ? null : core.phone.screen;     // perhaps another window has taken this one's place
            if (core == null || now != null && now.open || core.saver.busy()) return;
            if (core.finder.busy()) later.postDelayed(this, PATIENCE);
            else core.finder.leave();
        }
    };

    @Override
    protected void onDestroy() {
        if (core != null && core.phone.screen == this) core.phone.screen = null;
        if (web != null) {
            frame.removeView(web);
            web.destroy();
        }
        picture.end();
        super.onDestroy();
    }
}
