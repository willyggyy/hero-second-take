package tw.hero3.remote;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;
import java.util.function.Consumer;

/** What only the phone itself can do.  At the PC tests/Desk.java plays this part. */
interface Phone {
    /** how a search for the camera's Wi-Fi ends */
    interface Joined {
        void in(Camera.Road road);

        void lost();

        /** password: the camera was there, but did not take it */
        void failed(boolean password);
    }

    /** one new file in the phone's gallery */
    interface Slot {
        OutputStream out() throws IOException;

        void keep() throws IOException;

        void discard();
    }

    /** is the phone's Wi-Fi switched on? */
    boolean radio();

    /** may an app join a Wi-Fi by itself?  Android 10 and newer */
    boolean canJoin();

    boolean vpn();

    /** ways into the networks the phone is in already and that could be the camera's */
    List<Camera.Road> around();

    /** name null: any network whose name starts with GoPro, in small or capital letters; the person picks it */
    void join(String name, String mac, String password, Joined ear);

    void drop();

    /** the phone's own page for switching Wi-Fi on or choosing a network */
    void settings();

    void hold(boolean awake, boolean keys);

    /** can it show the live picture by itself, under the page? */
    boolean shows();

    /** Shows the pictures that come in until they end or quit has been called.  ear hears lines of JSON for the page.  -> why it has ended */
    String show(InputStream pictures, Runnable quit, Consumer<String> ear);

    /** where the page has its hole for the picture: left, top, width, height */
    void place(int[] box);

    /** a small copy of the picture, as JPEG.  null: there is none */
    byte[] shot();

    /** the way to the camera: signal in dBm, Mbit/s from it, Mbit/s to it.  null: this phone does not say */
    int[] signal();

    /** the folders in the gallery: the photos of a time-lapse have one of their own */
    String USUAL = "HERO3", LAPSE = "HERO3 縮時";

    /** folder: one of these two.  when: milliseconds since 1970, 0 if unknown.  null: this very file is in there already */
    Slot shelf(String folder, String file, long size, long when) throws IOException;

    /** files are coming in: the phone must not fall asleep over it */
    void saving(boolean on);

    /** hands the files saved last, or the diary, to another app */
    void share(boolean diary);

    /** index.html, icon.png */
    InputStream page(String name) throws IOException;

    String recall(String key, String usual);

    void keep(String key, String value);
}
