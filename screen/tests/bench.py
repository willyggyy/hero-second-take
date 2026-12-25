"""A test bench: the module's program in the emulator, the simulated camera of the app beside it, and everything
in between played by Python. python screen/tests/bench.py FOLDER writes pictures of all pages."""
import asyncio
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "app" / "tests")]
import fakecam  # noqa: E402
import rv32  # noqa: E402

SRC = HERE.parent / "hero3_screen"
SOURCES = [HERE / "module.cpp"] + [SRC / (n + ".cpp") for n in ("module", "ui", "camera", "gyro", "h264")]


def free(n):
    s = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [x.getsockname()[1] for x in s]
    for x in s:
        x.close()
    return ports


class Sensor:
    """MPU6050: registers and the memory in which it collects samples. motion(t) -> turning in degrees per second,
    acceleration in g, both along x y z of the sensor"""

    def __init__(self, motion, clock=1.0):
        self.motion, self.rate, self.reg, self.fifo, self.on, self.lost, self.made = motion, clock, {0x75: 0x68}, bytearray(), False, False, 0

    def fill(self, now):
        """collects what has happened until now, by its own clock"""
        if not self.on:
            return
        step = (1 + self.reg.get(0x19, 0)) / 1000 / self.rate
        while self.start + (self.made + 1) * step <= now:
            self.made += 1
            w, a = self.motion(self.start + self.made * step)
            v = np.concatenate([np.asarray(a) * 4096, np.asarray(w) * 32.8]).round().clip(-32768, 32767).astype(">i2")
            self.fifo += v.tobytes()
            if len(self.fifo) > 1024:
                self.lost = True
                del self.fifo[:len(self.fifo) - 1024]

    def write(self, reg, value, now):
        self.fill(now)
        self.reg[reg] = value
        if reg == 0x6A:
            if value & 4:
                self.fifo.clear()
            self.on = bool(value & 0x40)
            self.start, self.made = now, 0
            if self.on:
                assert (self.reg.get(0x23), self.reg.get(0x1B), self.reg.get(0x1C), self.reg.get(0x6B)) == (0x78, 0x10, 0x10, 1)
        return 1

    def read(self, reg, n, now):
        self.fill(now)
        if reg == 0x74:
            d = bytes(self.fifo[:n])
            del self.fifo[:n]
            return d.ljust(n, b"\0")
        if reg == 0x72:
            return len(self.fifo).to_bytes(2, "big")
        if reg == 0x3A:
            v, self.lost = 0x10 if self.lost else 0, False
            return bytes([v])
        return bytes([self.reg.get(reg, 0)])


class Bench:
    def __init__(self, folder, size=(320, 240), touch=True, camera=True, motion=None, card=True, clock=1.0, sample=False):
        self.dir = Path(folder)
        self.w, self.h = size
        self.touch, self.finger, self.button, self.radio, self.percent = touch, None, False, 2 if camera else 0, 100
        self.image = np.zeros((self.h, self.w), np.uint16)
        self.box, self.at, self.sent = (0, 0, self.w, self.h), 0, 0
        self.sensor = Sensor(motion, clock) if motion else None
        self.files, self.writing, self.has_card = {}, None, card
        self.sock, self.requests, self.error = None, [], None
        self.start = time.perf_counter()
        self.camera, self.ports = None, free(2)
        if camera:
            c = self.dir / "card"
            c.mkdir(parents=True)
            fakecam.sample(c, clips=sample)
            self.camera = fakecam.Camera(c, self.ports[0], root=self.dir / "linux")
            self.camera.boot()
            self.loop = asyncio.new_event_loop()
            ready = threading.Event()

            async def serve():
                await self.camera.serve(*self.ports)
                ready.set()
            threading.Thread(target=lambda: (self.loop.create_task(serve()), self.loop.run_forever()), daemon=True).start()
            ready.wait(20)
        elf = rv32.build(SOURCES, self.dir / "module.elf", "-std=gnu++11")
        c = {n: getattr(self, "_" + k) for n, k in enumerate("now wait window pixels light finger button radio open write read close sensor_write sensor_read file_open file_write file_close setup".split(), 20)}
        self.m = rv32.Machine(elf, c, heap=150 << 10)
        self.stopping = False
        self.start = time.perf_counter()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        try:
            self.m.go(stop=lambda: self.stopping)
        except BaseException as e:                                    # shown by the test that waits
            self.error = e

    def close(self):
        self.stopping = True
        self.thread.join(20)
        if self.camera:
            self.camera.stream(False)

            async def end():
                for r in self.camera.runners:
                    await r.cleanup()
                self.loop.stop()
            asyncio.run_coroutine_threadsafe(end(), self.loop)

    # ---- the calls of module.cpp
    def time(self):
        return time.perf_counter() - self.start

    def _now(self, m, fine, *_):
        return int(self.time() * (100000 if fine == 1 else 1000))

    def _wait(self, m, ms, *_):
        time.sleep(ms / 1000)
        return 0

    def _setup(self, m, what, *_):
        return (self.w, self.h, int(self.touch))[what]

    def _window(self, m, x, y, w, h, *_):
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= self.w and y + h <= self.h, (x, y, w, h)
        self.box, self.at = (x, y, w, h), 0
        return 0

    def _pixels(self, m, p, n, *_):
        x, y, w, h = self.box
        d = np.frombuffer(m.data(p, 2 * n).tobytes(), "<u2")
        assert self.at + n <= w * h, "more pixels than the window has"
        i = np.arange(self.at, self.at + n)
        self.image[y + i // w, x + i % w] = d
        self.at += n
        self.sent += n
        return 0

    def _light(self, m, percent, *_):
        self.percent = percent
        return 0

    def _finger(self, m, x, y, *_):
        f = self.finger
        if f:
            m.m[x:x + 4], m.m[y:y + 4] = np.frombuffer(np.int32(f[0]).tobytes(), np.uint8), np.frombuffer(np.int32(f[1]).tobytes(), np.uint8)
        return int(f is not None)

    def _button(self, m, *_):
        return int(self.button)

    def _radio(self, m, *_):
        return self.radio

    def _open(self, m, port, ms, *_):
        assert self.sock is None, "two connections at once"
        try:
            self.sock = socket.create_connection(("127.0.0.1", self.ports[port != 80]), ms / 1000)
        except OSError:
            return 0
        return 1

    def _write(self, m, p, n, *_):
        d = bytes(m.data(p, n))
        self.requests.append(d.split(b" ")[1].decode())
        self.sock.sendall(d)
        return 1

    def _read(self, m, p, n, ms, *_):
        self.sock.settimeout(max(ms, 1) / 1000)
        try:
            d = self.sock.recv(n)
        except OSError:
            return 0
        m.m[p:p + len(d)] = np.frombuffer(d, np.uint8)
        return len(d)

    def _close(self, m, *_):
        self.sock.close()
        self.sock = None
        return 0

    def _sensor_write(self, m, reg, value, *_):
        return self.sensor.write(reg, value, self.time()) if self.sensor else 0

    def _sensor_read(self, m, reg, p, n, *_):
        if not self.sensor:
            return 0
        assert n <= 120
        m.m[p:p + n] = np.frombuffer(self.sensor.read(reg, n, self.time()), np.uint8)
        return 1

    def _file_open(self, m, name, *_):
        if not self.has_card:
            return 0
        assert self.writing is None
        self.writing = bytearray()
        return 1

    def _file_write(self, m, p, n, *_):
        if not self.has_card:
            return 0
        self.writing += bytes(m.data(p, n))
        return 1

    def _file_close(self, m, name, *_):
        self.files[m.text(name) or "unnamed"] = bytes(self.writing).decode()
        self.writing = None
        return 0

    # ---- for the tests
    def until(self, test, seconds=10, what=""):
        end = time.time() + seconds
        while True:
            if self.error:
                raise self.error
            if test():
                return
            if time.time() > end:
                self.save(self.dir / "failed.png")
                raise AssertionError("not reached: %s (picture: %s)" % (what or test, self.dir / "failed.png"))
            time.sleep(0.02)

    def tap(self, x, y, seconds=0.12):
        self.finger = (x, y)
        time.sleep(seconds)
        self.finger = None
        time.sleep(0.12)

    def push(self, seconds=0.12):
        self.button = True
        time.sleep(seconds)
        self.button = False
        time.sleep(0.12)

    def rgb(self):
        p = self.image.astype(np.uint32)
        r, g, b = p >> 11, p >> 5 & 63, p & 31
        return np.stack([r * 255 // 31, g * 255 // 63, b * 255 // 31], -1).astype(np.uint8)

    def save(self, path, scale=2):
        from PIL import Image
        Image.fromarray(self.rgb()).resize((self.w * scale, self.h * scale), Image.NEAREST).save(path)

    def status(self):
        return self.camera.rtos.command("sx", b"", lambda c, p: True)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bench", ignore_cleanup_errors=True) as tmp:
        b = Bench(Path(tmp), motion=lambda t: ((0, 0, 0), (0, 0, 1)))
        try:
            b.radio = 0
            time.sleep(1.5)
            b.save(out / "1_search.png")
            b.radio = 2
            b.until(lambda: any(r.endswith(".ts") for r in b.requests), 15, "live view")
            time.sleep(2)
            b.save(out / "2_live.png")
            b.tap(160, 208)
            time.sleep(0.6)
            b.save(out / "3_settings.png")
            b.tap(260, 20)
            time.sleep(4)
            b.save(out / "4_more.png")
            b.tap(290, 70)
            time.sleep(0.5)
            b.save(out / "5_profile.png")
            b.tap(30, 20)
            time.sleep(2.5)
            b.tap(280, 208)
            time.sleep(4)
            b.save(out / "6_recording.png")
            b.tap(280, 208)
            time.sleep(4)
            b.save(out / "7_after.png")
            print("\n".join(b.requests[:6]), len(b.requests), "requests, memory", b.m.peak, "files", {k: len(v) for k, v in b.files.items()}, b.error)
        finally:
            b.close()


if __name__ == "__main__":
    main()
