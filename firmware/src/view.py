"""The live picture for the app: quicker and sharper than HD3.03.03.00 sends it.

As long as nothing is recorded the camera films in one of its viewfinder modes, 24 or 30 pictures a second, codes that
as a small stream and packs it into pieces of eight pictures.  Measured on a real camera, from something that moves to a
computer that has it, at 30 a second: 250 ms, and seconds until a player for such pieces shows it.  The camera's own way
from the sensor through the coder takes so and so many pictures, so filming quicker makes it shorter: 151 ms at 60 a
second, 122 at 120.  live.c takes each picture out of the memory as soon as it is coded.

view0.ash  the original's numbers
view1.ash  240 lines, 60 a second: for a weak Wi-Fi
view2.ash  480 lines, 60 a second: what the app uses
view3.ash  720 lines, 60 a second
view4.ash  480 lines, 120 a second, 100 with 4:3.  Not in the middle view, which the sensor does not have at that rate
view5.ash  480 lines, 60 a second, with little more than half the bits: where the Wi-Fi does not keep up, far away and right next to the camera
Where the picture is 4:3, for photos too, "60" is 48 a second.

app/api.sh has live.c carry one out while the camera runs; all of them write to the same places, so one takes the other's
place.  The camera looks at the numbers when it sets up its viewfinder: that happens when the app sends the resolution
once more, in the photo modes when it goes to video and back, and the picture is gone for about half a second.  Films and
photos have numbers of their own.
"""
import struct
import patches as P

SHAPES = {"16:9": ((432, 240), (864, 480), (1280, 720)), "17:9": ((448, 240), (896, 480), (1344, 720)), "4:3": ((320, 240), (640, 480), (960, 720))}
# viewfinder modes.  0x35 is for 720p60, 0x32 for photos and films with 1440 lines, 0x34 for photos that are not in use here.  Which one goes with which
# recording mode: FINDER
MODES = {0x2C: "16:9", 0x2D: "17:9", 0x30: "16:9", 0x31: "16:9", 0x32: "4:3", 0x33: "4:3", 0x34: "4:3", 0x35: "16:9"}
SIZES = (0xC0626568, 0xC06269A0)                         # 60 and 50 Hz, 20 bytes a mode: 1, width, height, shape, rate
SMALL = (0xC0626DD8, 0xC0626F88)                         # once more, 8 bytes a mode: width, height, 1, rate in 16 bits each
SENSOR = 0xC031F6FC                                      # a jump for each mode, to where the way is chosen in which the sensor is read
FINDER = 0xC0429E7C                                      # a jump for each recording mode, to where its viewfinder mode is chosen
# Read the sensor as a recording mode does that has the same view.  At 120 a second there is none for 720p60; with 4:3 it is 48 or 100 a second
QUICK = {60: {0x30: 1, 0x31: 1, 0x2C: 1, 0x2D: 1, 0x35: 7, 0x32: 42, 0x33: 42}, 120: {0x30: 31, 0x31: 31, 0x2C: 31, 0x2D: 31, 0x35: 7, 0x32: 30, 0x33: 30}}
AS_1440P48 = (30, 37)                                    # 960p100 and 1440p30 take the viewfinder of 1440p48

GROUP = (0xC0624144, 0xC0624148)                         # pictures from one that needs no other to the next one
# Pictures that need no other are many times as big and hold up those behind them: each of them was a stumble on a phone.  So they are rare, and the
# coder keeps them small: a mode for how it spends its bits and the size of the buffer it reckons with.  They are coarse then, and the app does not show them.  Only the entry of the live picture has this mode, films are coded as ever
SPEND, SPEND_MODE = 0xC062413C, 2
BUFFER = (0xC03B8518, 0xC03B851C, 0xC03B8520)            # mov r1, #size in bits; orr r0, r0, #0x1e0000; orr r0, r0, #0x01000000
EVERY = 240                                              # it keeps this number in one byte
# The camera packs the live picture into files as well, a new one with each picture that needs no other, and has 512 kB of room for one.  When there is
# more, because much moves in the picture, it takes that for a broken card, stops filming and begins again: the picture was gone for half a second, every
# four seconds.  The app does not need these files, so they are cut off there instead.  Two instructions of what writes them: the line for the log, and
# how much it says it has written.  All of it now: mov r0, r4 in place of mov r0, r5
FULL = {0xC02B0C10: 0xE1A00000, 0xC02B0C28: 0xE1A00004}
#         lines, a second, Mbit/s, the same for photos, buffer
LEVELS = {1: (0, 60, 0.7, 0.5, 0x18000), 2: (1, 60, 1.2, 0.9, 0x20000), 3: (2, 60, 2.0, 1.6, 0x40000), 4: (1, 120, 1.1, 0.9, 0x20000), 5: (1, 60, 0.7, 0.5, 0x18000)}


def _word(stock, addr):
    return struct.unpack("<I", stock.bytes(addr, 4))[0]


def _immediate(v):
    """a number as an ARM instruction holds it: 8 bits, turned"""
    for turn in range(16):
        low = (v << 2 * turn | v >> 32 - 2 * turn) & 0xFFFFFFFF if turn else v
        if low < 256:
            return turn << 8 | low
    raise ValueError(hex(v))


def numbers(stock, level):
    """{address: 32 bits}"""
    if not level:
        return {a: _word(stock, a) for a in numbers(stock, 2)}
    size, pace, rate, slow, room = LEVELS[level]
    out = {}
    for mode, shape in MODES.items():
        w, h = SHAPES[shape][size]
        film = QUICK[pace].get(mode)
        for sizes, small in zip(SIZES, SMALL):
            out[sizes + 20 * mode + 4], out[sizes + 20 * mode + 8] = w, h
            out[small + 8 * mode] = w | h << 16
            if film:
                out[sizes + 20 * mode + 16], out[small + 8 * mode + 4] = _word(stock, sizes + 20 * film + 16), _word(stock, small + 8 * film + 4)
        for slot in range(4):
            out[P.BITRATE + 0x40 * mode + 0x10 * slot + 4] = struct.unpack("<I", struct.pack("<f", rate if film else slow))[0]
        if film:
            out[SENSOR + 4 * mode] = _word(stock, SENSOR + 4 * film)
    out.update({FINDER + 4 * m: _word(stock, FINDER + 4 * 42) for m in AS_1440P48})
    out.update({a: EVERY for a in GROUP})
    return out | dict(zip(BUFFER, (0xE3A01000 | _immediate(room), 0xE380081E, 0xE3800401))) | {SPEND: SPEND_MODE} | FULL


def files(stock):
    """{name on the card: text}"""
    return {f"view{n}.ash": "".join(f"writel 0x{a:08X} 0x{v:08X}\n" for a, v in numbers(stock, n).items()) for n in (0, *LEVELS)}
