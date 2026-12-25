"""HERO3 Black 影片工具

  python gopro.py steady   GOPR0001.MP4                 防抖（自動接上後面的章節）
  python gopro.py steady   GOPR0001.MP4 --view linear   防抖＋拉直魚眼
  python gopro.py steady   GOPR0001.MP4 --speed 10      縮時移動攝影（TimeWarp）
  python gopro.py lapse    G0010001.JPG ...             照片縮時變影片
  python gopro.py night    G0020001.JPG ...             連拍合成一張乾淨的夜景
  python gopro.py straight GOPR0002.JPG                 照片拉直魚眼
  python gopro.py join     GOPR0001.MP4                 合併章節，不改畫質
"""
import argparse
import glob
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from steady import extras, job, media


def names(patterns):
    out = []
    for p in patterns:
        found = sorted(glob.glob(p)) if glob.has_magic(p) and not os.path.exists(p) else [p]
        if p.startswith("@") and os.path.isfile(p[1:]):            # a list, one file on each line: longer than a command may be
            with open(p[1:], encoding="utf-8") as f:
                found = f.read().splitlines()
        if os.path.isdir(p):
            found = sorted(x for x in glob.glob(os.path.join(glob.escape(p), "*")) if x.lower().endswith((".jpg", ".jpeg")))
        out += found
    missing = [p for p in out if not os.path.isfile(p)]
    if missing or not out:
        raise media.MediaError("找不到檔案：" + (missing[0] if missing else " ".join(patterns)))
    return out


def beside(src, tag, ext=None):
    """a new name next to the source; what is already there stays"""
    b, e = os.path.splitext(src)
    n, p = 1, "%s_%s%s" % (b, tag, ext or e.lower())
    while os.path.exists(p):
        n += 1
        p = "%s_%s_%d%s" % (b, tag, n, ext or e.lower())
    return p


def bar():
    t0, last = time.time(), [0]

    def show(f, what=""):
        if f >= 1 or time.time() - last[0] > 0.5:
            last[0] = time.time()
            words = {"analysing": "分析晃動", "writing": "輸出影片", "done": "完成"}.get(what, "處理中")
            sys.stderr.write("\r%-8s %5.1f%%  %4.0f 秒 " % (words, 100 * f, time.time() - t0) + ("\n" if f >= 1 else ""))
            sys.stderr.flush()
    return show


def steady(a):
    src = names(a.files)
    parts = extras.chapters(src[0]) if len(src) == 1 and not a.one_chapter else src
    tag = "timewarp" if a.speed > 1 else "slow" if a.slow > 1 else "steady"
    dst = a.out or beside(src[0], tag, ".mp4")
    tmp = None
    try:
        if len(parts) > 1:
            print("合併 %d 個章節" % len(parts))
            tmp = dst + ".joined.mp4"
            extras.join(parts, tmp)
        r = job.make(tmp or parts[0], dst, view=a.view, strength=a.strength, aspect=a.aspect, height=a.height, fov=a.fov,
                     lens=None if a.lens == "auto" else a.lens, speed=a.speed, slow=a.slow, denoise=a.denoise, sharpen=a.sharpen,
                     quality=a.quality, preset=a.preset, encoder=a.encoder, start=a.start, length=a.length, level=a.level, progress=bar(),
                     log=print if a.verbose else None)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    print("輸出：%s（%d×%d，裁切 %.0f%%–%.0f%%）" % (r["file"], *r["size"], 100 * (1 - 1 / r["zoom"][0]), 100 * (1 - 1 / r["zoom"][1])))


def lapse(a):
    src = names(a.files)
    dst = a.out or beside(src[0], "lapse", ".mp4")
    if not a.steady:
        extras.photo_video(src, dst, a.fps, a.width)
    else:
        tmp = dst + ".flat.mp4"
        try:
            extras.photo_video(src, tmp, a.fps, a.width, quality=12)
            job.make(tmp, dst, view=a.view, strength=a.strength, progress=bar(), readout=0.0)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    print("輸出：%s（%d 張）" % (dst, len(src)))


def night(a):
    src = names(a.files)
    dst = a.out or beside(src[0], "night")
    n = extras.night(src, dst, brighten=a.brighten, progress=bar())
    print("\n輸出：%s（用了 %d 張裡的 %d 張）" % (dst, len(src), n))


def straight(a):
    for p in names(a.files):
        dst = a.out if a.out and len(a.files) == 1 else beside(p, "linear")
        extras.straighten(p, dst, a.fov, a.lens)
        print("輸出：" + dst)


def join(a):
    src = names(a.files)
    parts = extras.chapters(src[0]) if len(src) == 1 else src
    dst = a.out or beside(src[0], "joined", ".mp4")
    extras.join(parts, dst)
    print("輸出：%s（%d 個檔案）" % (dst, len(parts)))


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)

    def add(name, fn, text):
        q = sub.add_parser(name, help=text)
        q.add_argument("files", nargs="+")
        q.add_argument("-o", "--out", help="輸出檔名")
        q.set_defaults(fn=fn)
        return q
    q = add("steady", steady, "防抖")
    q.add_argument("--view", choices=["wide", "linear", "superview"], default="wide", help="wide 原本的廣角、linear 拉直、superview 把 4:3 撐滿 16:9")
    q.add_argument("--strength", choices=list(job.STRENGTH), default="standard", help="防抖強度，boost 裁切最多")
    q.add_argument("--level", action="store_true", help="地平線保持水平")
    q.add_argument("--aspect", choices=list(job.ASPECT), default="16:9", help="9:16 是手機直式")
    q.add_argument("--height", type=int, help="輸出高度，例如 1080")
    q.add_argument("--fov", type=float, help="linear 的水平視角（度）")
    q.add_argument("--lens", choices=["auto", "wide", "medium", "narrow"], default="auto", help="拍攝時的視角，auto 會從畫面自動量")
    q.add_argument("--speed", type=int, default=1, help="加速倍數，例如 10")
    q.add_argument("--slow", type=int, default=1, help="慢動作倍數，例如 2（會補中間畫面，較慢）")
    q.add_argument("--denoise", choices=list(job.DENOISE), default="off", help="降噪")
    q.add_argument("--sharpen", choices=list(job.SHARPEN), default="light", help="銳化")
    q.add_argument("--quality", type=int, default=17, help="數字越小畫質越高，檔案越大")
    q.add_argument("--preset", default="veryfast", help="x264 速度")
    q.add_argument("--encoder", default="libx264", help="硬體編碼可用 h264_qsv、h264_nvenc、h264_amf")
    q.add_argument("--start", type=float, default=0, help="從第幾秒開始")
    q.add_argument("--length", type=float, default=0, help="只做幾秒")
    q.add_argument("--one-chapter", action="store_true", help="不要自動接後面的章節")
    q.add_argument("--verbose", action="store_true")
    q = add("lapse", lapse, "照片縮時變影片")
    q.add_argument("--fps", type=int, default=30)
    q.add_argument("--width", type=int, default=2880)
    q.add_argument("--steady", action="store_true", help="邊走邊拍的縮時也防抖")
    q.add_argument("--view", choices=["wide", "linear", "superview"], default="wide")
    q.add_argument("--strength", choices=list(job.STRENGTH), default="boost")
    q = add("night", night, "連拍合成夜景")
    q.add_argument("--brighten", type=float, default=1.0, help="提亮，例如 1.5")
    q = add("straight", straight, "照片拉直魚眼")
    q.add_argument("--fov", type=float)
    q.add_argument("--lens", choices=["wide", "medium", "narrow"], default="wide")
    add("join", join, "合併章節")
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except media.MediaError as e:
        sys.exit("錯誤：" + str(e))
    except KeyboardInterrupt:
        sys.exit("已取消")


if __name__ == "__main__":
    main()
