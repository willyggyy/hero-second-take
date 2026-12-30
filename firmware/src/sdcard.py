"""Turns the patch list into scripts for the camera's own shell.

Rules learnt from the firmware's script reader: LF line ends only (CRLF is refused), a script may start
another one by naming it, and one file must stay below about 270 commands.
"""
import json
import look
import patches as P
import view

LIMIT = 180
FOLDER = "h3b"
LOG = f"d:\\{FOLDER}\\log.txt"
FILES = {"bitrate": "bitrate", "anti-blur": "antiblur", "iso-limit": "iso", "sharpness": "sharp", "detail": "detail"}
FLASHES = ["t app led red_front on 200", "t app led red_back on 200"] * 6     # the blue lights cannot be switched from here
VERSION = "1.7"                                   # the same as of the app: index.html, build_app.py
HEAD = f"# H3B-Renew {VERSION} for GoPro HERO3 Black, firmware HD3.03.03.00 only\n"


def path(name):
    return f"{FOLDER}/{name}.ash"


def call(name):
    return f"d:\\{FOLDER}\\{name}.ash"


def commands(stock, changes):
    """exact-size writes: only bytes that belong to a change are touched"""
    new = P.apply(P.Image(stock.b), changes)
    touched = {p.addr + i for p in changes for i in range(len(p.data))}
    out = []
    for w in sorted({a & ~3 for a in touched}):
        hit = [w + i in touched for i in range(4)]
        if all(hit):
            out.append("writel 0x%08X 0x%08X" % (w, int.from_bytes(new.bytes(w, 4), "little")))
            continue
        for h in (0, 2):
            if hit[h] and hit[h + 1]:
                out.append("writew 0x%08X 0x%04X" % (w + h, int.from_bytes(new.bytes(w + h, 2), "little")))
            else:
                out += ["writeb 0x%08X 0x%02X" % (w + i, new.bytes(w + i, 1)[0]) for i in (h, h + 1) if hit[i]]
    for p in changes:
        if p.live:
            out.append({1: "writeb 0x%08X 0x%02X", 2: "writew 0x%08X 0x%04X"}[len(p.data)] % (p.live, int.from_bytes(p.data, "little")))
    return out


def files_for(stock, changes, name):
    cmds = commands(stock, changes)
    if not cmds:
        return {}
    parts = [cmds[i:i + LIMIT] for i in range(0, len(cmds), LIMIT)]
    names = [name] if len(parts) == 1 else [f"{name}{i + 1}" for i in range(len(parts))]
    return {n: "\n".join(c) + "\n" for n, c in zip(names, parts)}


CHECKS = (
    ("anti-blur switch", "readb", P.AAA_STATIC + 0x39),
    ("anti-blur switch in use", "readb", P.AAA_LIVE + 0x39),
    ("gain limit", "readw", P.AAA_STATIC + 0x40),
    ("gain limit in use", "readw", P.AAA_LIVE + 0x40),
    ("1080p60 bitrate", "readl", P.bitrate_addr(1, "normal")),
    ("1080p60 Protune bitrate", "readl", P.bitrate_addr(1, "protune")),
    ("sharpness, standard table 1, ISO 800", "readl", P.record("standard", 1, 3) + P.SHARP["up"]),
    ("sharpness, Protune table 0, ISO 100", "readl", P.record("protune", 0, 0) + P.SHARP["up"]),
    ("smoothing, standard table 0, ISO 1600", "readl", P.record("standard", 0, 4) + 0x387A),
)


def log_script():
    out = [f"echo H3B-Renew log > {LOG}", f"ver >> {LOG}"]
    for text, cmd, addr in CHECKS:
        out += [f"echo {text} >> {LOG}", f"{cmd} 0x{addr:08X} >> {LOG}"]
    return "\n".join(out) + "\n"


NIGHT_INDEX = {1: 384, 2: 256, 4: 128, 8: 1}      # 128 steps per stop, 1012 = 1/30 s; 0 would mean "not set"
NIGHT_ISO = (100, 200, 400, 800, 1600)


def night(seconds=8, iso=100):
    """photo mode with a fixed long exposure; every photo uses it until the camera is switched off"""
    if iso not in NIGHT_ISO:
        raise ValueError(f"ISO must be one of {NIGHT_ISO}")
    return ["t app appmode photo", "sleep 2", f"t ia2 -ae still_exp {iso} {NIGHT_INDEX[seconds]} 0"]


def autorec(delay=0, seconds=60):
    """wait, record for a while, stop, switch off"""
    if not (0 <= delay <= 24 * 3600 and 1 <= seconds <= 4 * 3600):
        raise ValueError("delay up to 24 hours, recording up to 4 hours")
    wait, switch_off = [f"sleep {int(delay)}"] * bool(delay), ["t app button power P", "sleep 4", "t app button power R"]      # a short press only changes the mode
    return [*wait, "t app button shutter PR", f"sleep {int(seconds)}", "t app button shutter PR", "sleep 5", *switch_off]


def superview():
    """the firmware's own test warp; it stores one small file, test.warp, in the camera's internal memory"""
    return ["t ia2 -warp 1"]


EXTRAS = {"night": night, "autorec": autorec, "superview": superview}


def _main(order, extras, name):
    """The changes take effect at the next recording: its first step sets up sensor and encoder again (C0429998) and
    copies the picture tables from where they were changed (C04A86C0).  Only with an LCD BacPac, whose live view keeps
    running, that step is left out (C04297D4) and the user has to change the mode once.
    look.ash is there once a look was chosen in the app; without it the shell says so on its serial port and goes on.
    good: the camera has been running for half a minute with it, so it stays.
    Once this script is done no other can be started any more (see look.py).  What the app changes later, such as the live
    picture (view.py), goes through the memory (live.c)."""
    main = [HEAD.rstrip(), f"# profile {name}", "# Delete this file or take the card out: the camera is back to normal."]
    main += [call(n) for n in order]
    main += ["sleep 1", call("log"), f"echo profile {name} >> {LOG}", call("live"), call("look"), *FLASHES]
    for extra, arguments in (extras or {}).items():
        main += [f"# {extra}"] + EXTRAS[extra](**(arguments or {}))
    return "\n".join(main + ["sleep 30", call("good")]) + "\n"


def compare():
    """two starts by hand: this one keeps the original picture, from the next one on it is the standard profile"""
    main = [HEAD.rstrip(), "# profile compare", "# Keeps the original picture until the camera is switched off; then the standard profile is used."]
    main += ["sleep 5", f"cp {call('std')} d:\\autoexec.ash", call("log"), f"echo profile compare >> {LOG}", f"echo none > d:\\{FOLDER}\\now.txt"]
    return "\n".join(main) + "\n"


def expected(stock, changes):
    """what the log must say when the changes are in place; the values in use follow the stored ones"""
    new, out = P.apply(P.Image(stock.b), changes), {}
    for text, cmd, addr in CHECKS:
        stored = {P.AAA_LIVE + 0x39: P.AAA_STATIC + 0x39, P.AAA_LIVE + 0x40: P.AAA_STATIC + 0x40}.get(addr, addr)
        n = {"readb": 1, "readw": 2, "readl": 4}[cmd]
        out[text] = "0x%0*x" % (2 * n, int.from_bytes(new.bytes(stored, n), "little"))
    return out


PROFILES = (
    ("std", "標準防抖", "快門快一級、位元率提高、銳度與降噪重新調過。一般都用這個。", {}, {}),
    ("clean", "乾淨畫面", "同標準，但感光度最高只到 ISO 1600。暗處雜訊少，畫面會比較暗。", {"iso_limit": 1600}, {}),
    ("crisp", "Protune 直出", "同標準，Protune 影片的銳利度調高，不後製也好看。", {"protune_sharpness": "high"}, {}),
    ("max", "極限位元率", "實驗：Protune 提高到 50–60 Mb/s。要用高速記憶卡，錄影中斷就換回標準。", {"bitrate": "experimental"}, {}),
    ("night2", "夜景照片 2 秒", "拍照固定曝光 2 秒、ISO 400，相機一定要放穩。錄影同標準。", {}, {"night": {"seconds": 2, "iso": 400}}),
    ("night8", "夜景照片 8 秒", "拍照固定曝光 8 秒、ISO 200，適合星空和車流。錄影同標準。", {}, {"night": {"seconds": 8, "iso": 200}}),
    ("plain", "原廠畫質", "防抖、銳度、降噪、位元率都照原廠，只有 App 的濾鏡和調色有作用。", None, {}),
    ("wide", "SuperView 試驗", "實驗：打開韌體裡沒公開的廣角變形測試，畫面可能不如預期。", {}, {"superview": {}}),
)


def library(stock, options=None, extras=None):
    """files for the card: {relative path: bytes}.  It holds every profile, the app copies the chosen one to
    autoexec.ash.  options and extras = {"night": {"seconds": 4}, ...} add one more, "own", and choose it."""
    profiles = list(PROFILES)
    if options or extras:
        profiles.append(("own", "自訂", "用 build.py 的選項做的設定。", options or {}, extras or {}))
    files, known, listed = {path("log"): log_script(), **{f"{FOLDER}/{k}": v for m in (look, view) for k, v in m.files(stock).items()}}, {}, []
    for ident, title, text, options, extras in profiles:
        changes, order = [] if options is None else P.make(stock, **options), []
        for group, name in FILES.items():
            texts = files_for(stock, [p for p in changes if p.group == group], name)
            key = (group, tuple(texts.values()))
            if texts and key not in known:
                n = sum(k[0] == group for k in known)
                known[key] = {(k + "abcdefgh"[n - 1] if n else k): v for k, v in texts.items()}
                files.update({path(k): v for k, v in known[key].items()})
            order += list(known.get(key, ()))
        files[path(ident)] = _main(order, extras, ident)
        listed.append({"id": ident, "name": title, "text": text, "check": expected(stock, changes)})
        if ident == "std":
            files[path("compare")] = compare()
            last = {"id": "compare", "name": "對照錄影", "text": "開機兩次，各錄一段同樣的畫面：第一次是原廠畫質，關機再開就是標準防抖。", "check": expected(stock, [])}
    listed.append(last)
    files["autoexec.ash"] = files[path("own" if len(profiles) > len(PROFILES) else "std")]
    out = {k: v.encode("ascii") for k, v in files.items()}
    out[f"{FOLDER}/profiles.json"] = (json.dumps(listed, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    return out
