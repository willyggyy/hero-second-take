"""python firmware/build.py [--iso-limit 1600] [--protune-sharpness high] [--bitrate experimental] ...

Writes sdcard/ (the app and all picture profiles; nothing is flashed) and flash/ (permanent until the stock
firmware is flashed again).  Options change what is flashed and add the profile "own" to the card."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "firmware" / "src"))
import package
import patches as P
import sdcard


def stock_firmware():
    data = package.load_stock(ROOT / "firmware-stock" / "download" / "UPDATE.zip")
    s = package.main_section(data)
    return data, P.Image(data[s.body:s.body + s.length])


def flash_files(options=None):
    data, stock = stock_firmware()
    changes = P.make(stock, **(options or {}))
    body = bytes(P.apply(P.Image(stock.b), changes).b)
    return {package.NAME: package.replace_main(data, body), "update.cmd": package.UPDATE_CMD}, changes


APP = ("index.html", "icon.png", "start.sh", "api.sh", "live")            # live: firmware/src/cc.py makes it of live.c


def card_files(options=None, extras=None):
    out = sdcard.library(stock_firmware()[1], options, extras)
    for name in APP:
        out["app/" + name] = (ROOT / "app" / name).read_bytes()
    return out


def write(folder, files):
    for old in folder.rglob("*") if folder.is_dir() else ():
        if old.is_file() and old.relative_to(folder).as_posix() not in files:
            raise SystemExit(f"{old} does not belong to this build; move it away first")
    for name, data in files.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--bitrate", choices=P.BITRATE_LEVELS, default=P.DEFAULT["bitrate"])
    a.add_argument("--iso-limit", type=int, choices=P.ISO_CAP_DB, default=P.DEFAULT["iso_limit"])
    a.add_argument("--protune-sharpness", choices=P.PROTUNE_SHARPNESS, default=P.DEFAULT["protune_sharpness"])
    for name in ("anti-blur", "sharpness", "detail"):
        a.add_argument(f"--{name}", action=argparse.BooleanOptionalAction, default=True)
    a.add_argument("--night", type=int, choices=sdcard.NIGHT_INDEX, help="photos with this many seconds of exposure")
    a.add_argument("--night-iso", type=int, choices=sdcard.NIGHT_ISO, default=100)
    a.add_argument("--record", type=int, metavar="SECONDS", help="record this long after switching on, then switch off")
    a.add_argument("--record-delay", type=int, default=0, metavar="SECONDS")
    a.add_argument("--superview", action="store_true", help="experimental wide view")
    a.add_argument("--out", type=Path, default=ROOT)
    o = a.parse_args()
    options = {k: getattr(o, k) for k in P.DEFAULT}
    extras = {}
    if o.superview:
        extras["superview"] = {}
    if o.night:
        extras["night"] = {"seconds": o.night, "iso": o.night_iso}
    if o.record:
        extras["autorec"] = {"delay": o.record_delay, "seconds": o.record}
    changed = {k: v for k, v in options.items() if v != P.DEFAULT[k]}
    card = card_files(changed, extras)
    flash, changes = flash_files(options)
    write(o.out / "sdcard", card)
    write(o.out / "flash", flash)
    print(f"{len(changes)} changes, {sum(len(p.data) for p in changes)} bytes")
    print("sdcard:", ", ".join(f"{k} ({len(v)})" for k, v in card.items()))
    print("flash:", ", ".join(f"{k} ({len(v)})" for k, v in flash.items()))


if __name__ == "__main__":
    main()
