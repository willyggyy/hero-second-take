"""Colour looks: the camera colours its pictures with tables from the app instead of its own.

The camera describes colour with cubes of 16 x 16 x 16 entries (0x4480 bytes each), which it reads by name from its
read-only memory.  The app calculates others from them (app/index.html).  They get into the camera in two ways:

while it runs   app/live, a program in its Linux, writes them into its memory (firmware/src/live.c).  The next picture has
                the new colours
at its start    the scripts below point the names to files on the card, and the camera reads those

Nothing is flashed.  While the camera runs no script may do it: when its start script is done, the camera's own shell waits
for keys on the serial port, and there is room for one to wait there.  A script begun after that finds the place taken and
asks again for ever without a pause: Linux and with it the Wi-Fi never get a turn, and after some seconds the camera
restarts itself.  1.2 and 1.3 did this (firmware/tests/test_start.py, TooLate).

live.ash   at every start: lets the app know the battery level in percent (see BATTERY), and that no look is in use yet; and what
           a camera does that hangs (see HANG)
own.ash    use the cubes t0 t1 t3 from the card
fine.txt   every level of the fine tuning as commands, and `md5` of the right cubes
look.on    put together on the camera by app/api.sh: own, the chosen lines of fine.txt, and what was chosen
look.ash   the same, but it begins by taking itself away: should a camera not bear it, the start after that is without it.
           At its end it writes good.ash
good.ash   comes last, half a minute later: makes look.on the new look.ash, or does nothing
"""
import struct

FOLDER = "d:\\h3b\\"
CUBE = 0x4480
CUBES = 0xC0A8C980                                       # the five that films, and photos up to a certain ISO, are coloured with

LOADED = 0xC07BE2F0                                      # number of the set in memory; NOTHING: read the files again
NOTHING = 0x3FFF
LETTER, LETTER_CODE = 0xC0423EEC, 0xE3A02064             # the drive these five are read from: ldrb r2, [sp, #8], which is 'Z', becomes mov r2, #'d'
NAMES = 0xC05FA77C                                       # room for our names: those of two cubes that belong to picture modes this camera does not have
NAME_SPACE, NAME_SIZE = 60, 8
CARD_CUBES = ("t0", "t1", "t3")
MD5 = "9ad6889f2fcdc3726f61d07ad17a1588"                 # of base, in every camera with this firmware
SETS, SET_SIZE = 0xC05D5894, 0x40                        # a set: number, names of five cubes for films (not used), five for all, five for photos at high ISO
FIVE = ("t0", "t1", "t1", "t3", "t3"), ("t0", "t1", "t1", "t3", "t3"), ("t3",) * 5      # which of the camera's own is which, in the sets 0 to 2: it has only three
POINTERS = {SETS + SET_SIZE * n + 0x18 + 4 * i: name for n, five in enumerate(FIVE) for i, name in enumerate(five)}
# The cubes for photos at high ISO stay the camera's: in most sets they hold brightness and colour difference and only smooth the noise

# Fine tuning.  The middle level is what the camera does by itself
LIGHT = (92, 101, 110, 119, None, 142, 156, 170, 184)    # how much the camera brightens dark parts of a picture; 92: not at all, 188: its limit
SHARP = ((24, 64), (32, 64), (40, 64), (48, 64), (64, 64), (96, 64), (128, 64), (112, 72), (128, 72))      # strength and limit, films only:
NOISE = (-0x400, -0x200, 0, 0x400, 0x800)                # for photos the camera sets them itself.  Noise: filter as at this much more ISO, 0x400 = one stop
LIGHT_AT = 0xC050AB54                                    # For every picture it calculates this anew (C050AA70), usually 128, unless another number is
LIGHT_CODE = 0xE3A01000                                  # to be used instead: ldrsh r1, [ip, #0x1c] reads that one, mov r1, #level says it
SHARP_AT = (0xC07F8934, 0xC07F8932)
RECALCULATE = (0xC07F8771, 0xC07F8928)                   # bytes; 3 makes the camera calculate the colours / the filters again
ISO_AT = {0xC0512B88: 9, 0xC05129C0: 6}                  # films, photos: three instructions that could force another ISO, and its register

BATTERY = 0xC01386A8                                     # in the answer to camera/sx (C01381C4).  The camera measures the voltage every five
BATTERY_CODE = (                                         # seconds and knows the level in percent, but tells only 0 to 3, or 4 while charging
    0xE1C402BA,   # strh r0, [r4, #0x2a]          percent, from C0336214 just before: byte 20, which is always 0 otherwise
    0xEB00F0C1,   # bl   C01749B8                 the coarse level
    0xE1C402B8,   # strh r0, [r4, #0x28]          byte 19, as ever
    0xE3A00001,   # mov  r0, #1                   for the call that follows
)

HANG = 0xC02A0DDC                                        # When its main program has not answered for 60 seconds, the camera ends the film, blinks seven times and switches
HANG_CODE = 0xEBF9F6E6                                   # itself and its Wi-Fi off (C02A0D24): bl C01ACBA4.  bl C011E97C lets its other watchdog, a clock in the chip that
#                                                          resets it, run out after 1 ms (r0) instead.  Switched on with its button it then starts again by itself; woken over
#                                                          Wi-Fi it waits to be woken again (C01ACCCC)


def _words(addr, data):
    data += bytes(-len(data) % 4)
    return [f"writel 0x{addr + i:08X} 0x{int.from_bytes(data[i:i + 4], 'little'):08X}" for i in range(0, len(data), 4)]


def _read_again():
    return [f"writel 0x{LOADED:08X} 0x{NOTHING:08X}", "t cal -de 0"]


def live_script():
    out = [f"writel 0x{BATTERY + 4 * i:08X} 0x{BATTERY_CODE[i]:08X}" for i in (3, 2, 1, 0)]      # right after every single step
    out += _words(HANG, struct.pack("<I", HANG_CODE))
    return "\n".join(out + [f"echo none > {FOLDER}now.txt", f"echo sleep 0 > {FOLDER}good.ash"]) + "\n"


def own_script():
    place = {n: NAMES + NAME_SIZE * i for i, n in enumerate(CARD_CUBES)}
    out = []
    for n, a in place.items():
        text = ("h3b\\" + n).encode() + b"\0"
        assert len(text) <= NAME_SIZE
        out += _words(a, text)
    assert NAME_SIZE * len(place) <= NAME_SPACE
    out += [f"writel 0x{a:08X} 0x{place[n]:08X}" for a, n in POINTERS.items()] + [f"writel 0x{LETTER:08X} 0x{LETTER_CODE:08X}"]
    return "\n".join(out + _read_again()) + "\n"


def _iso(stock, at, reg, more):
    """`if (forced > -1) iso = forced` becomes `iso += more`, not below 0.  In this order the picture goes on undisturbed in between; back to
    the original it is the other way round, because its second instruction decides about the third"""
    code = (0xE2800C00 if more > 0 else 0xE2400C00) | reg << 16 | reg << 12 | abs(more) >> 8, 0xE6F00010 | reg << 12 | reg, 0xE1A00000      # add or sub; usat 16 bit; nop
    if not more:
        code = struct.unpack("<3I", stock.bytes(at, 12))
    return [w for i in ((2, 1, 0) if more else (0, 1, 2)) for w in _words(at + 4 * i, struct.pack("<I", code[i]))]


def fine(stock):
    """lines of `NAME LEVEL command`; app/api.sh and the app take the chosen ones out.  The middle levels write the original again, because
    another level may be in use"""
    out = {"own": [f"{FOLDER}own.ash"]}
    out.update({f"light{i}": _words(LIGHT_AT, stock.bytes(LIGHT_AT, 4) if v is None else struct.pack("<I", LIGHT_CODE | v)) for i, v in enumerate(LIGHT)})
    out.update({f"sharp{i}": [f"writew 0x{a:08X} {v}" for a, v in zip(SHARP_AT, pair)] for i, pair in enumerate(SHARP)})
    out.update({f"noise{i}": [w for at, reg in ISO_AT.items() for w in _iso(stock, at, reg, more)] for i, more in enumerate(NOISE)})
    out["end"] = [f"writeb 0x{a:08X} 3" for a in RECALCULATE]
    out["md5"] = [MD5]
    return "".join(f"{k} {c}\n" for k, lines in out.items() for c in lines)


def files(stock):
    """{name on the card: text}"""
    return {"live.ash": live_script(), "own.ash": own_script(), "fine.txt": fine(stock)}
