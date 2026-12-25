"""Reads and writes GoPro's HD3.03-firmware.bin: sections with a 0x100-byte header, aligned to 0x800."""
import hashlib
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

MAGIC, HEADER, ALIGN = 0xA324EB90, 0x100, 0x800
UPDATE_SHA1 = "0a909f8a6b777fdaef82260b01443253f20727a2"
MAIN_CRC = 0x08246FE3
NAME = "HD3.03-firmware.bin"
UPDATE_CMD = b"# Camera upgrade rules file\r\nOPTIONS:10\r\n\r\n# Load sequence\r\nCAMERA:1\r\n"


@dataclass
class Section:
    offset: int
    crc: int
    length: int
    address: int

    @property
    def body(self):
        return self.offset + HEADER


def sections(data):
    out, o = [], data.find(struct.pack("<I", MAGIC)) - 0x18
    while 0 <= o < len(data) - HEADER:
        crc, _, _, length, address, _, magic = struct.unpack_from("<7I", data, o)
        if magic != MAGIC:
            o += ALIGN
            continue
        out.append(Section(o, crc, length, address))
        o += (HEADER + length + ALIGN - 1) // ALIGN * ALIGN
    return out


def main_section(data):
    found = [s for s in sections(data) if s.address == 0xC0100000]
    if len(found) != 1:
        raise ValueError("main image not found")
    return found[0]


def load_stock(zip_path):
    raw = Path(zip_path).read_bytes()
    if hashlib.sha1(raw).hexdigest() != UPDATE_SHA1:
        raise ValueError("UPDATE.zip is not GoPro's HD3.03.03.00 package")
    with zipfile.ZipFile(zip_path) as z:
        data = z.read(next(n for n in z.namelist() if n.endswith(NAME)))
    bad = [s for s in sections(data) if zlib.crc32(data[s.body:s.body + s.length]) != s.crc]
    if bad or main_section(data).crc != MAIN_CRC:
        raise ValueError("stock firmware failed its own checksums")
    return data


def replace_main(data, body):
    s = main_section(data)
    if len(body) != s.length:
        raise ValueError("main image must keep its size")
    out = bytearray(data)
    out[s.body:s.body + s.length] = body
    struct.pack_into("<I", out, s.offset, zlib.crc32(body))
    return bytes(out)
