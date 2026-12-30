"""python app/android/tests/check_api.py     which Android functions the app uses that its oldest phones do not have

Every one of them must stand behind a check of the phone's version; the list below says where.
"""
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build_app  # noqa: E402

GUARDED = {                                                       # looked at one by one: only reached on phones that have it
    "listen": 34, "lambda$listen$0": 34, "join": 29, "gallery": 29, "lambda$join$": 29,
}
# class.method (as javap names it) -> functions that are asked for only after a look at Build.VERSION.SDK_INT
INLINE = {
    "AndroidPhone.watch": {"android/content/Context.registerReceiver"},                                       # >= 33
    "AndroidPhone.saving": set(),
    "AndroidPhone.signal": {"android/net/wifi/WifiInfo.getRxLinkSpeedMbps", "android/net/wifi/WifiInfo.getTxLinkSpeedMbps"},      # >= 29
    "Picture.decoders": {"android/media/MediaCodecInfo.isHardwareAccelerated"},                                 # >= 29
    "Picture$Showing$Decoder.rate": {"android/view/Surface.setFrameRate"},                                      # >= 30, where it is called
    "SaveService.onStartCommand": {"android/app/Service.startForeground"},                                      # >= 29
    "MainActivity.bars": {"android/view/View.getWindowInsetsController", "android/view/WindowInsetsController.setSystemBarsBehavior", "android/view/WindowInsetsController.hide", "android/view/WindowInsetsController.show", "android/view/WindowInsets$Type.systemBars"},      # >= 30
}


def levels(xml):
    api = {}
    for c in ET.parse(xml).getroot().iter("class"):
        since = int(c.get("since", "1"))
        api[c.get("name")] = (since, [x.get("name") for x in c if x.tag in ("extends", "implements")], {m.get("name"): int(m.get("since", since)) for m in c if m.tag in ("method", "field")})
    return api


def since(api, cls, member):
    if cls not in api:
        return None
    own, parents, members = api[cls]
    found = [members[member]] if member in members else []
    found += [s for s in (since(api, p, member) for p in parents) if s is not None]
    return max(own, min(found)) if found else None


def main():
    java, _, android = build_app.tools()
    api = levels(android.parent / "data" / "api-versions.xml")
    exe = ".exe" if os.name == "nt" else ""
    bad, seen = [], 0
    with tempfile.TemporaryDirectory(prefix="hero3api") as t:
        t = Path(t)
        (t / "R.java").write_text("package tw.hero3.remote; final class R { static final class color { static int shell, ink; } static final class drawable { static int mark; } }")
        build_app.run(java / ("javac" + exe), "-J-Dfile.encoding=UTF-8", "-nowarn", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-bootclasspath", android, "-cp", build_app.tools()[1] / "core-lambda-stubs.jar", "-d", t, t / "R.java", *sorted((HERE / "src").rglob("*.java")))
        text = subprocess.run([str(java / ("javap" + exe)), "-J-Dfile.encoding=UTF-8", "-p", "-c", *map(str, sorted(t.rglob("*.class")))], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    name = parent = where = ""
    for line in text.splitlines():
        m = re.match(r"(?:\w+ )*(?:class|interface) ([\w.$]+)(?: extends ([\w.$]+))?.*{$", line)
        if m:
            name, parent, where = m[1].split(".")[-1], (m[2] or "java.lang.Object").replace(".", "/"), ""
            continue
        m = re.match(r"  \S.*?([\w$<>.]+)\(.*\).*;$", line)
        if m:
            where = m[1].split(".")[-1]
        m = re.search(r"// (?:Interface)?(Method|Field) (?:([\w/$]+)\.)?\"?([\w<>$]+)\"?:(\S+)", line)
        if not m or (m[2] or "").startswith("tw/"):
            continue
        cls = m[2] or parent                                      # without a class: inherited from the parent, or its own
        seen += 1
        s = since(api, cls, m[3] + m[4] if m[1] == "Method" else m[3])
        if s is None:
            if m[2] and cls in api:
                bad.append((name, where, cls + "." + m[3] + m[4], "not found"))
            continue
        if s > build_app.LEAST:
            ok = any(where.startswith(k) and s <= v for k, v in GUARDED.items()) or cls + "." + m[3] in INLINE.get(name + "." + where, ())
            print("%s %-34s %-44s since %d" % ("ok " if ok else "BAD", name + "." + where, cls.split("/")[-1] + "." + m[3], s))
            if not ok:
                bad.append((name, where, cls + "." + m[3], s))
    print(seen, "uses looked at")
    return bad


if __name__ == "__main__":
    b = main()
    for x in b:
        print("!", *x)
    raise SystemExit(bool(b))
