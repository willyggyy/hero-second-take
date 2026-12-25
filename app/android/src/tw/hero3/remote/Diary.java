package tw.hero3.remote;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.PrintWriter;
import java.io.RandomAccessFile;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** What happened, for finding out afterwards why something did not work. */
final class Diary {
    private static final int LONG = 200000;
    private final File file;
    private final List<String> lines = new ArrayList<>();       // since the app started
    private final SimpleDateFormat clock = new SimpleDateFormat("MM-dd HH:mm:ss.SSS", Locale.ROOT);

    Diary(File file) {
        this.file = file;
        if (file.length() > LONG) {
            File old = new File(file.getPath() + ".old");
            old.delete();
            file.renameTo(old);
        }
    }

    synchronized void add(String text) {
        String line = clock.format(new Date()) + "  " + text.replace('\n', ' ');
        if (lines.size() < 4000) lines.add(line);
        try (FileOutputStream f = new FileOutputStream(file, true)) {
            f.write((line + "\n").getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            // no room for a diary: the app works without
        }
    }

    void add(String text, Throwable e) {
        StringWriter w = new StringWriter();
        e.printStackTrace(new PrintWriter(w));
        String[] at = w.toString().split("\\s*\\n\\s*");
        StringBuilder s = new StringBuilder(text);
        for (int i = 0; i < at.length && i < 9; i++) s.append(i == 0 ? ": " : " < ").append(at[i]);
        add(s.toString());
    }

    /** the lines from number n on */
    synchronized List<String> since(int n) {
        return new ArrayList<>(lines.subList(Math.min(Math.max(n, 0), lines.size()), lines.size()));
    }

    /** the end of the file, earlier days included */
    synchronized String tail(int bytes) {
        try (RandomAccessFile f = new RandomAccessFile(file, "r")) {
            f.seek(Math.max(0, f.length() - bytes));
            byte[] b = new byte[(int) (f.length() - f.getFilePointer())];
            f.readFully(b);
            return new String(b, StandardCharsets.UTF_8);
        } catch (IOException e) {
            return String.join("\n", lines);
        }
    }
}
