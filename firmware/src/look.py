"""Colour looks: the camera loads its colour tables from the card instead of from its own memory.

The camera describes colour with cubes of 16 x 16 x 16 entries (0x4480 bytes each) and reads them by name from its
read-only memory.  The scripts below point those names to files on the card and let the camera read them again.  Nothing
is flashed.  The app calculates the files (app/index.html) from the camera's own cubes, which `live` saves to the card.

live.ash   at every start: saves the camera's cubes as new and newh, listens for the app (see RECEIVER), and lets it know the
           battery level in percent (see BATTERY).  app/api.sh makes base and baseh of the two when they are complete
own.ash    use the cubes t0 t1 t3 th from the card
stock.ash  use the camera's cubes again
fine.txt   every level of the fine tuning as commands, `base`: save the camera's cubes once more, and `md5` of the right ones
look.ash   put together on the camera by app/api.sh: own or stock, the chosen lines of fine.txt, and what was chosen
todo.ash   what the app wants to have done at once, e.g. look.ash; its last line tells app/api.sh that it was done
"""
import struct

FOLDER = "d:\\h3b\\"
CUBE = 0x4480
CUBES, CUBES_HIGH_ISO = 0xC0A8C980, 0xC0AA2000          # five each, as the camera keeps them in memory

LOADED = (0xC07BE2F0, 0xC07BE2F4)                        # number of the set in memory; NOTHING: read the files again
NOTHING = 0x3FFF
FORMAT = 0xC0424010                                      # "%c:\%s" with 'Z' and the name.  In front of "%.*s" the letter becomes
OWN_FORMAT = b"%.*s\0\0\0\0"                             # the greatest length (90) and the name can be a whole path.  8 bytes, not
NAMES = 0xC05FA77C                                       # one more: the text behind it is the camera's error message for a missing file
NAME_SPACE, NAME_SIZE = 60, 12                           # names of two cubes that belong to picture modes this camera does not have
CARD_CUBES = ("t0", "t1", "t3", "th")
MD5 = "66b493b3eda865707c6f27241333e7f6"                 # of base and baseh, one behind the other, in every camera with this firmware
POINTERS = {                                             # cube 2 is a copy of 1, and 4 of 3
    0xC05D58AC: "t0", 0xC05D58B0: "t1", 0xC05D58B4: "t1", 0xC05D58B8: "t3", 0xC05D58BC: "t3",
    0xC05D58C4: "th", 0xC05D58C8: "th",                  # photos at high ISO; the other three there only smooth colour noise
}

# Fine tuning.  The middle level is what the camera does by itself
LIGHT = (92, 101, 110, 119, 128, 142, 156, 170, 184)     # how much the camera brightens dark parts of a picture; 92: not at all, 188: its limit
SHARP = ((24, 64), (32, 64), (40, 64), (48, 64), (64, 64), (96, 64), (128, 64), (112, 72), (128, 72))      # strength and limit, films only:
NOISE = (-0x400, -0x200, 0, 0x400, 0x800)                # for photos the camera sets them itself.  Noise: filter as at this much more ISO, 0x400 = one stop
LIGHT_AT, SHARP_AT = 0xC07F8782, (0xC07F8934, 0xC07F8932)
RECALCULATE = (0xC07F8771, 0xC07F8928)                   # bytes; 3 makes the camera calculate the colours / the filters again
ISO_AT = {0xC0512B88: 9, 0xC05129C0: 6}                  # films, photos: three instructions that could force another ISO, and its register

SIGNAL = 0x48334C4B                                      # /usr/bin/SendToItron 0x48334C4B on the camera's Linux side
ENTRY, ENTRY_CODE = 0xC033428C, 0xEAFE3210               # first instruction of the camera's receiver for messages from Linux
RECEIVER = 0xC02C0AD4                                    # room for 157 words: the shell's `time` command
RECEIVER_CODE = (
    # void receive(message *r0, answer *r1): starts todo.ash when the message is ours, else goes on as the camera would
    0xE5903004,   # ldr   r3, [r0, #4]
    0xE59FC0B4,   # ldr   ip, kind
    0xE153000C,   # cmp   r3, ip
    0x05903008,   # ldreq r3, [r0, #8]
    0x059FC0AC,   # ldreq ip, number
    0x0153000C,   # cmpeq r3, ip
    0x0A000001,   # beq   ours
    0xE92D41F0,   # push  {r4-r8, lr}             the instruction that stood at ENTRY
    0xEA01CDE5,   # b     ENTRY + 4
    0xE92D4070,   # ours: push {r4-r6, lr}
    0xE24DD028,   # sub   sp, sp, #0x28
    0xE3A03000,   # mov   r3, #0
    0xE5813104,   # str   r3, [r1, #0x104]        no answer
    0xE28F5080,   # adr   r5, job
    0xE5954000,   # ldr   r4, [r5]
    0xE3540000,   # cmp   r4, #0
    0x0A000008,   # beq   fresh
    0xE2846902,   # add   r6, r4, #0x8000
    0xE1D600F0,   # ldrsh r0, [r6]                task number of the last job
    0xE1A0100D,   # mov   r1, sp
    0xEBF92BC3,   # bl    0xC010BA38              what is it doing?
    0xE1DD00B0,   # ldrh  r0, [sp]
    0xE3500010,   # cmp   r0, #0x10               0x10: ended
    0x1A000013,   # bne   out                     still busy: leave it alone
    0xE1A00004,   # mov   r0, r4
    0xEBFDC043,   # bl    0xC0230C4C              give its memory back
    0xE3A00000,   # fresh: mov r0, #0
    0xE5850000,   # str   r0, [r5]
    0xE3A01000,   # mov   r1, #0
    0xEBFDC7FF,   # bl    0xC0232B4C              a new shell job, as the camera makes one for autoexec.ash (C0233A24)
    0xE1B04000,   # movs  r4, r0
    0x0A00000B,   # beq   out                     no memory left
    0xE5854000,   # str   r4, [r5]
    0xE2846902,   # add   r6, r4, #0x8000
    0xE3A00001,   # mov   r0, #1
    0xE5860C18,   # str   r0, [r6, #0xC18]        one word:
    0xE5960C1C,   # ldr   r0, [r6, #0xC1C]
    0xE28F1030,   # adr   r1, name
    0xFAFD24A7,   # blx   0xC0209E10              strcpy
    0xE2840B2B,   # add   r0, r4, #0xAC00
    0xE59F1020,   # ldr   r1, drive
    0xE5801088,   # str   r1, [r0, #0x88]
    0xE1D600F0,   # ldrsh r0, [r6]
    0xEBF965C7,   # bl    0xC011A2A4              start it; nobody waits for it
    0xE3A00000,   # out:  mov r0, #0
    0xE28DD028,   # add   sp, sp, #0x28
    0xE8BD8070,   # pop   {r4-r6, pc}
    0x00000000,   # job
    0xFFFFABC0,   # kind: a message with one number
    SIGNAL,       # number
    0x005C3A64,   # drive "d:\"
    0x685C3A64, 0x745C6233, 0x2E6F646F, 0x00687361,      # name "d:\h3b\todo.ash"
)


BATTERY = 0xC01386A8                                     # in the answer to camera/sx (C01381C4).  The camera measures the voltage every five
BATTERY_CODE = (                                         # seconds and knows the level in percent, but tells only 0 to 3, or 4 while charging
    0xE1C402BA,   # strh r0, [r4, #0x2a]          percent, from C0336214 just before: byte 20, which is always 0 otherwise
    0xEB00F0C1,   # bl   C01749B8                 the coarse level
    0xE1C402B8,   # strh r0, [r4, #0x28]          byte 19, as ever
    0xE3A00001,   # mov  r0, #1                   for the call that follows
)


def _words(addr, data):
    data += bytes(-len(data) % 4)
    return [f"writel 0x{addr + i:08X} 0x{int.from_bytes(data[i:i + 4], 'little'):08X}" for i in range(0, len(data), 4)]


def _read_again():
    return [f"writel 0x{a:08X} 0x{NOTHING:08X}" for a in LOADED] + ["t cal -de 0"]


def _save():
    return [f"savebin {FOLDER}new 0x{CUBES:08X} l 0x{5 * CUBE:X}", f"savebin {FOLDER}newh 0x{CUBES_HIGH_ISO + CUBE:08X} l 0x{CUBE:X}"]


def live_script():
    """The camera may be slower than its card: the script has already run before the cubes were in memory, and saved zeros.
    So it has them read first"""
    out = _read_again() + _save() + _words(RECEIVER, struct.pack(f"<{len(RECEIVER_CODE)}I", *RECEIVER_CODE))
    out += [f"writel 0x{ENTRY:08X} 0x{ENTRY_CODE:08X}"]
    out += [f"writel 0x{BATTERY + 4 * i:08X} 0x{BATTERY_CODE[i]:08X}" for i in (3, 2, 1, 0)]      # right after every single step
    return "\n".join(out + [f"echo none > {FOLDER}now.txt"]) + "\n"


def own_script():
    place = {n: NAMES + NAME_SIZE * i for i, n in enumerate(CARD_CUBES)}
    out = []
    for n, a in place.items():
        text = (FOLDER + n).encode() + b"\0"
        assert len(text) <= NAME_SIZE
        out += _words(a, text)
    assert NAME_SIZE * len(place) <= NAME_SPACE
    out += _words(FORMAT, OWN_FORMAT) + [f"writel 0x{a:08X} 0x{place[n]:08X}" for a, n in POINTERS.items()]
    return "\n".join(out + _read_again()) + "\n"


def stock_script(stock):
    out = _words(FORMAT, stock.bytes(FORMAT, 8)) + [w for a in POINTERS for w in _words(a, stock.bytes(a, 4))]
    return "\n".join(out + _read_again()) + "\n"


def _iso(stock, at, reg, more):
    """`if (forced > -1) iso = forced` becomes `iso += more`, not below 0.  In this order the film goes on undisturbed in between"""
    if not more:
        return [w for i in range(3) for w in _words(at + 4 * i, stock.bytes(at + 4 * i, 4))]
    code = (0xE2800C00 if more > 0 else 0xE2400C00) | reg << 16 | reg << 12 | abs(more) >> 8, 0xE6F00010 | reg << 12 | reg, 0xE1A00000      # add or sub; usat 16 bit; nop
    return [w for i in (2, 1, 0) for w in _words(at + 4 * i, struct.pack("<I", code[i]))]


def fine(stock):
    """lines of `NAME LEVEL command`; app/api.sh takes the chosen ones out"""
    out = {"own": [f"{FOLDER}own.ash"], "stock": [f"{FOLDER}stock.ash"]}
    out.update({f"light{i}": [f"writew 0x{LIGHT_AT:08X} {v}"] for i, v in enumerate(LIGHT)})
    out.update({f"sharp{i}": [f"writew 0x{a:08X} {v}" for a, v in zip(SHARP_AT, pair)] for i, pair in enumerate(SHARP)})
    out.update({f"noise{i}": [w for at, reg in ISO_AT.items() for w in _iso(stock, at, reg, more)] for i, more in enumerate(NOISE)})
    out["end"] = [f"writeb 0x{a:08X} 3" for a in RECALCULATE]
    out["base"] = [f"{FOLDER}stock.ash", *_save()]
    out["md5"] = [MD5]
    return "".join(f"{k} {c}\n" for k, lines in out.items() for c in lines)


def files(stock):
    """{name on the card: text}"""
    return {"live.ash": live_script(), "own.ash": own_script(), "stock.ash": stock_script(stock), "fine.txt": fine(stock)}
