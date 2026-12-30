"""python app/android/build_app.py [--check]     makes HERO3.apk in the project's folder

Needs a JDK (17) and the Android SDK (build-tools and one platform).  They are looked for in JAVA_HOME and ANDROID_HOME,
then in ~/AndroidDev.  No Gradle, no libraries, nothing is downloaded.  --check only compiles.
key.jks is the app's signature: with another one the phone does not take an update, only a new installation.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION, CODE = "1.7", 9
LEAST, TARGET = 26, 34


def newest(folder, pattern):
    found = sorted(folder.glob(pattern), key=lambda p: [int(x) if x.isdigit() else 0 for x in p.name.replace("-", ".").replace("+", ".").split(".")])
    return found[-1] if found else None


def tools():
    home = Path.home() / "AndroidDev"
    jdk = next((p for p in (os.environ.get("JAVA_HOME") and Path(os.environ["JAVA_HOME"]), newest(home / "jdk", "jdk-*")) if p and list(p.glob("bin/javac*"))), None)
    sdk = next((p for p in (os.environ.get("ANDROID_HOME") and Path(os.environ["ANDROID_HOME"]), home / "sdk") if p and (p / "build-tools").is_dir()), None)
    if not jdk or not sdk:
        raise SystemExit("no JDK or Android SDK found, see the top of this file")
    return jdk / "bin", newest(sdk / "build-tools", "*"), newest(sdk / "platforms", "android-*") / "android.jar"


def run(*a, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding="utf-8", errors="replace", **k)
    if r.returncode:
        raise SystemExit("%s\n%s%s" % (Path(a[0]).name, r.stdout, r.stderr))
    return r.stdout + r.stderr


def build(out, check=False, debug=False):
    java, bt, android = tools()
    exe = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory(prefix="hero3apk") as t:                 # not in the project: OneDrive locks files while it uploads them
        t = Path(t)
        for d in ("gen", "classes", "dex", "assets"):
            (t / d).mkdir()
        for f in ("index.html", "icon.png"):
            shutil.copy(ROOT / "app" / f, t / "assets" / f)
        shutil.copytree(HERE / "res", t / "res")                               # aapt2 cannot read from a path with Chinese in it
        shutil.copy(HERE / "AndroidManifest.xml", t)
        aapt = bt / ("aapt2" + exe)
        run(aapt, "compile", "--dir", t / "res", "-o", t / "res.zip")
        run(aapt, "link", "-o", t / "base.apk", "-I", android, "--manifest", t / "AndroidManifest.xml", "--java", t / "gen", "-A", t / "assets", "--min-sdk-version", LEAST, "--target-sdk-version", TARGET, *["--debug-mode"] * debug,
            "--version-code", CODE, "--version-name", VERSION, t / "res.zip")
        source = sorted((HERE / "src").rglob("*.java")) + sorted((t / "gen").rglob("*.java"))
        said = run(java / ("javac" + exe), "-J-Dfile.encoding=UTF-8", "-encoding", "UTF-8", "-Xlint:all,-options,-processing,-classfile", "-source", "8", "-target", "8", "-bootclasspath", android, "-cp", bt / "core-lambda-stubs.jar", "-d", t / "classes", *source)
        if said.strip():
            print(said.strip())
        if check:
            return
        run(java / ("java" + exe), "-cp", bt / "lib" / "d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", LEAST, "--lib", android, "--output", t / "dex", *sorted((t / "classes").rglob("*.class")))
        with zipfile.ZipFile(t / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
            z.write(t / "dex" / "classes.dex", "classes.dex")
        run(bt / ("zipalign" + exe), "-f", "4", t / "base.apk", t / "aligned.apk")
        key = HERE / "key.jks"
        if not key.exists():
            run(java / ("keytool" + exe), "-genkeypair", "-keystore", key, "-storepass", "hero3app", "-keypass", "hero3app", "-alias", "hero3", "-keyalg", "RSA", "-keysize", "3072", "-validity", "18250", "-dname", "CN=HERO3")
        run(java / ("java" + exe), "-jar", bt / "lib" / "apksigner.jar", "sign", "--ks", key, "--ks-pass", "pass:hero3app", "--out", t / "signed.apk", t / "aligned.apk")
        run(java / ("java" + exe), "-jar", bt / "lib" / "apksigner.jar", "verify", "--min-sdk-version", LEAST, t / "signed.apk")
        shutil.copyfile(t / "signed.apk", out)
        print("%s  %d KB" % (Path(out).name, Path(out).stat().st_size // 1024))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--debug", action="store_true", help="lets a PC look into the app; not for other people")
    a.add_argument("--out", type=Path, default=ROOT / "HERO3.apk")
    o = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    build(o.out, o.check, o.debug)
