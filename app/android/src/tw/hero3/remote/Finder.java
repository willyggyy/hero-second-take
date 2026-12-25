package tw.hero3.remote;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Brings the phone into the camera's Wi-Fi and remembers which one it was.
 *
 * step: idle      nothing was asked for
 *       checking  looking whether the phone is in the camera's Wi-Fi already    (busy)
 *       asking    the phone shows a list, the person picks the camera           (busy)
 *       joining   on the way into the known camera's Wi-Fi                      (busy)
 *       joined    the camera answers
 *       radio     the phone's Wi-Fi is switched off
 *       first     no camera is known yet
 *       old       the phone is too old to join by itself: the person does it in the settings
 *       denied    wrong password
 *       none      not found
 *       lost      it was there, and went away
 */
final class Finder {
    private final Phone phone;
    private final Camera camera;
    private final Diary diary;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private String step = "idle";
    private boolean busy;
    private volatile int turn;                                  // a newer search makes an older one void

    Finder(Phone phone, Camera camera, Diary diary) {
        this.phone = phone;
        this.camera = camera;
        this.diary = diary;
        camera.name = phone.recall("name", "");
        camera.mac = phone.recall("mac", "");
        camera.password = phone.recall("password", "goprohero");
    }

    synchronized String step() {
        return step;
    }

    synchronized boolean busy() {
        return busy;
    }

    private synchronized boolean now(int me, String what, boolean working) {
        if (me != turn) return false;
        if (!what.equals(step)) diary.add("wifi: " + what + (what.startsWith("jo") ? " " + camera.name : ""));
        step = what;
        busy = working;
        return true;
    }

    /** how: "" the camera of last time, "new" none is known yet, "other" not the one of last time */
    synchronized void seek(String how) {
        if (busy && how.isEmpty()) return;
        int me = ++turn;
        now(me, "checking", true);
        worker.execute(() -> {
            try {
                look(me, how);
            } catch (RuntimeException e) {
                diary.add("search failed", e);
                now(me, "none", false);
            }
        });
    }

    /** what the person typed in; without a name any GOPRO… will do */
    synchronized void use(String password, String name) {
        camera.password = password.isEmpty() ? "goprohero" : password;
        phone.keep("password", camera.password);
        if (name == null || name.equals(camera.name)) return;
        camera.name = name;
        camera.mac = "";
        phone.keep("name", name);
        phone.keep("mac", "");
    }

    private void look(int me, String how) {
        boolean other = how.equals("other");
        if (me != turn) return;
        if (!phone.radio()) {
            now(me, "radio", false);
            return;
        }
        if (!other) {
            Camera.Road r = camera.road;
            if (r != null && camera.meet(r)) {
                arrived(me, r);
                return;
            }
            for (Camera.Road x : phone.around()) {
                if (camera.meet(x)) {
                    arrived(me, x);
                    return;
                }
            }
        }
        if (me != turn) return;
        camera.road = null;
        phone.drop();
        boolean known = !other && !camera.name.isEmpty();
        if (!phone.canJoin()) {
            now(me, "old", false);
            return;
        }
        if (!known && how.isEmpty()) {
            now(me, "first", false);
            return;
        }
        if (!now(me, known ? "joining" : "asking", true)) return;
        attempt(me, known ? camera.name : null, known && !camera.mac.isEmpty() && !phone.recall("nomac", "").equals("yes") ? camera.mac : null);
    }

    /**
     * With name and address the phone joins without asking the person once more.  The address in cv is taken for the
     * network's own; until that has worked once, a failure is tried again with the name alone.
     */
    private void attempt(int me, String name, String mac) {
        boolean second = name != null && mac == null && !camera.mac.isEmpty();
        phone.join(name, mac, camera.password, new Phone.Joined() {
            private volatile Camera.Road mine;

            @Override
            public void in(Camera.Road r) {
                mine = r;
                if (mac != null) phone.keep("mac works", "yes");
                else if (second) phone.keep("nomac", "yes");
                worker.execute(() -> greet(me, r));
            }

            /** may come much later, when the page has asked again meanwhile and has been told that all is well */
            @Override
            public void lost() {
                synchronized (Finder.this) {
                    if (me != turn && (busy || mine == null || camera.road != mine)) return;
                    camera.road = null;
                    now(turn, "lost", false);
                }
            }

            @Override
            public void failed(boolean password) {
                if (me != turn) return;
                if (mac != null && !password && !phone.recall("mac works", "").equals("yes")) attempt(me, name, null);
                else now(me, password ? "denied" : "none", false);
            }
        });
    }

    private void greet(int me, Camera.Road r) {
        for (int i = 0; i < 6 && me == turn; i++) {
            if (camera.meet(r)) {
                arrived(me, r);
                return;
            }
            try {
                Thread.sleep(700);
            } catch (InterruptedException e) {
                return;
            }
        }
        if (now(me, "none", false)) phone.drop();
    }

    private synchronized void arrived(int me, Camera.Road r) {
        if (me != turn) return;
        camera.road = r;
        phone.keep("name", camera.name);
        phone.keep("mac", camera.mac);
        phone.keep("password", camera.password);
        now(me, "joined", false);
    }

    /** something changed about the phone's Wi-Fi: perhaps the person did by hand what was missing */
    void nudge() {
        synchronized (this) {
            if (busy || step.equals("joined") || step.equals("idle")) return;
            if (step.equals("radio")) {
                if (phone.radio()) seek("");
                return;
            }
        }
        int me = turn;
        worker.execute(() -> {
            if (me != turn) return;
            for (Camera.Road x : phone.around()) {
                if (camera.meet(x)) {
                    arrived(me, x);
                    return;
                }
            }
        });
    }

    /** files are still on their way: goes after the camera, also when nobody looks at the page */
    synchronized void follow() {
        if (step.equals("lost") || step.equals("none")) seek("");
    }

    /** gives the phone back to its usual Wi-Fi */
    synchronized void leave() {
        now(++turn, "idle", false);
        camera.road = null;
        phone.drop();
    }
}
