"""Makes the files for the memory card of a HERO+ LCD (firmware HD3.21.02.00 only) out of GoPro's own firmware file:
    python hero-plus-lcd/build.py
Needs firmware-stock/hero-plus-lcd/download/UPDATE.zip, see README.md. The card files stand in hero-plus-lcd/card afterwards.
card-arrows is the spare version: arrows instead of swiping, no switch for the stabiliser and no filters."""
import hashlib, json, os, shutil, struct, subprocess, sys, zipfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; STOCK = HERE.parent / 'firmware-stock' / 'hero-plus-lcd'; UN = STOCK / 'unpacked'; ZIP = STOCK / 'download' / 'UPDATE.zip'; STAB = HERE / 'stabiliser-card' / 'card'
URL = 'https://device-firmware.gp-static.com/15/HD3.21/camera_fw/02.00/UPDATE.zip'; SHA = '46e53f426e9b5fe65fec2193ae521f5e4e8c783baaa433ee8ac79fd6fec015cd'
MAIN, ROM = (0x54100, 7233540), (0xB44900, 6535168); MARK = b'\x76\xab\x87\x23'


def unpack():
    """the main program, the camera's built-in files and the list of their names"""
    if not ZIP.exists(): sys.exit('Missing: %s\nDownload it from %s (do not unpack it).' % (ZIP, URL))
    if hashlib.sha256(ZIP.read_bytes()).hexdigest() != SHA: sys.exit('%s is not the firmware HD3.21.02.00 of the HERO+ LCD, or the download is damaged.' % ZIP)
    UN.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP) as z: whole = z.read('HD3.21-firmware.bin')
    main, rom = (whole[a:a + n] for a, n in (MAIN, ROM)); at = rom.find(b'RP240p302524_h.bin'); names = {}
    while at >= 132 and rom[at - 4:at] == MARK and rom[at - 132:at - 128] == MARK: at -= 128
    while rom[at + 124:at + 128] == MARK: names[rom[at:at + 116].split(b'\0')[0].decode('latin1')] = struct.unpack_from('<II', rom, at + 116); at += 128
    for name, data in (('HD3.21-firmware.bin', whole), ('main.bin', main), ('rom.bin', rom), ('romfiles.json', json.dumps(names).encode())): (UN / name).write_bytes(data)


def lines(folder): return [l for l in (folder / 'autoexec.ash').read_text(encoding='ascii').splitlines() if l.strip() and not l.startswith('#')]


def join(menu, out):
    """the stabiliser and the menu on one card: all files of both, the two scripts one after the other"""
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(menu, out)
    for f in ('stab1.bin', 'stab2.bin'): shutil.copyfile(STAB / f, out / f)
    (out / 'autoexec.ash').write_bytes(('\n'.join(['# HERO+ LCD (HD3.21.02.00 only): own stabiliser, then new menu'] + lines(STAB) + lines(menu)) + '\n').encode())


if __name__ == '__main__':
    unpack()
    for name, arrows in (('card', ''), ('card-arrows', '1')):
        env = dict(os.environ, PYTHONUTF8='1'); env.pop('MENU_ARROWS', None); env.update(MENU_ARROWS=arrows) if arrows else None
        subprocess.run([sys.executable, str(HERE / 'menu' / 'card.py')], check=True, env=env)
        join(HERE / 'menu' / name, HERE / name); print(HERE / name, sum(f.stat().st_size for f in (HERE / name).rglob('*') if f.is_file()), 'bytes')
