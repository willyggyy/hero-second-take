"""The live picture for the app, sharper than HD3.03.03.00 sends it.

As long as nothing is recorded the camera films in one of its viewfinder modes and sends that as a stream.  Sizes and
bitrates stand in tables.  The firmware has a test command of its own, 720pvf (C02957D8), which writes 1280 x 720 and
3 Mbit/s into the same places for two of these modes.

view0.ash  the numbers of the original
view1.ash  twice its width and height
view2.ash  three times: 720 lines
view.ash   calls the chosen one, at every start.  The app tries another one while the camera runs, and only when a picture has
           arrived app/api.sh writes it here: should a camera not bear it, the next start is as before
"""
import struct
import patches as P

SHAPES = {"16:9": ((432, 240), (864, 480), (1280, 720)), "17:9": ((448, 240), (896, 480), (1344, 720)), "4:3": ((320, 240), (640, 480), (960, 720))}
MODES = {0x2C: "16:9", 0x2D: "17:9", 0x30: "16:9", 0x31: "16:9", 0x32: "4:3", 0x33: "4:3", 0x34: "4:3", 0x35: "16:9"}      # which one: C0429E7C
RATES = (None, 2.2, 3.6)                                 # Mbit/s
SIZES = (0xC0626568, 0xC06269A0)                         # 60 and 50 Hz: a word before, width, height, two more
SMALL = (0xC0626DD8, 0xC0626F88)                         # once more, in 16 bits each, then the frame rate
GROUP = 0xC0624144                                       # pictures from one whole picture to the next.  A piece of the stream begins
SHORT = 4                                                # with one, so 4 instead of 8 make the pieces shorter and the delay with them
USUAL = 0


def numbers(stock, level):
    """{address: 32 bits}"""
    out = {}
    for mode, shape in MODES.items():
        w, h = SHAPES[shape][level]
        for table in SIZES:
            out[table + 20 * mode + 4], out[table + 20 * mode + 8] = w, h
        for table in SMALL:
            out[table + 8 * mode] = w | h << 16
        for slot in range(4):
            at = P.BITRATE + 0x40 * mode + 0x10 * slot + 4
            out[at] = struct.unpack("<I", struct.pack("<f", RATES[level]) if level else stock.bytes(at, 4))[0]
    out[GROUP] = SHORT if level else struct.unpack("<I", stock.bytes(GROUP, 4))[0]
    return out


def files(stock):
    """{name on the card: text}"""
    out = {f"view{n}.ash": "".join(f"writel 0x{a:08X} 0x{v:08X}\n" for a, v in numbers(stock, n).items()) for n in range(len(RATES))}
    return out | {"view.ash": f"d:\\h3b\\view{USUAL}.ash\n"}
