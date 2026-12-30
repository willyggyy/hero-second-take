"""HERO3 工具，電腦版：和相機裡的 App 同一個頁面，多了「後製」分頁。

python pc/bridge.py        會自己打開瀏覽器，關掉這個視窗就結束

The page asks the same questions as on the camera; this program passes them on to 10.5.5.9.
It listens on this computer only and wants its key with every request that does something.
"""
import argparse
import asyncio
import ctypes
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import quote
import aiohttp
from aiohttp import web
from yarl import URL

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pc"))
TOOL = ROOT / "pc" / "gopro.py"
CARD = ROOT / "sdcard"
HOME = Path.home() / "Videos" / "HERO3"
START = "/gp/gpExec?p=../../../../bin/sh&a=%22/tmp/fuse_d/app/start.sh%22&c=run"
LINKS = "/gp/gpExec?p=../../../../bin/ln&a=%22-s%20.%20/tmp/live/x;ln%20-s%20.%20/tmp/live/y%22&c=run"      # the same as in app/index.html
HELPER = re.compile(r"use=\w+|job=[\d,]*|look=[\w.,-]+|view=\d|names|dates(=[\w./,]+)?")      # questions for the program on the card, app/api.sh
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {}
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}      # for the file window, which somebody is waiting for
TAGS = {"steady": "steady", "lapse": "lapse", "night": "night", "straight": "linear", "join": "joined"}
OPTIONS = {
    "steady": {"view": ("wide", "linear", "superview"), "strength": ("light", "standard", "boost"), "aspect": ("16:9", "4:3", "9:16", "1:1"),
               "denoise": ("off", "light", "medium", "strong"), "sharpen": ("off", "light", "medium", "strong"),
               "speed": (1, 60), "slow": (1, 8), "start": (0, 1e6), "length": (0, 1e6), "height": (240, 2160), "level": True},
    "lapse": {"fps": (1, 60), "steady": True}, "night": {"brighten": (0.5, 4)}, "straight": {}, "join": {},
}


class Refused(Exception):
    """something the person at the screen should read"""


def arguments(do, options):
    """only known options with sensible values reach the command line"""
    out = []
    for name, value in options.items():
        rule = OPTIONS[do].get(name)
        if rule is None:
            raise Refused("不認得的選項：%s" % name)
        if rule is True:
            out += ["--" + name] if value else []
        elif isinstance(rule[0], str):
            if value not in rule:
                raise Refused("%s 不能是 %s" % (name, value))
            out += ["--" + name, value]
        else:
            if not isinstance(value, (int, float)) or not rule[0] <= value <= rule[1]:
                raise Refused("%s 不能是 %s" % (name, value))
            out += ["--" + name, "%g" % value]
    return out


def removable(path):
    return os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(Path(path).anchor) == 2


def result_name(src, tag, ext, home):
    """next to the source, or in Videos\\HERO3 when that is a memory card; never over an existing file"""
    folder = home if removable(src) else src.parent
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        p = folder / ("%s_%s%s%s" % (src.stem, tag, "_%d" % n if n > 1 else "", ext))
        if not p.exists():
            return p
        n += 1


def drives():
    """memory cards in this computer"""
    out = []
    if os.name != "nt":
        return out
    k = ctypes.windll.kernel32
    k.SetErrorMode(1)
    mask = k.GetLogicalDrives()
    for i in range(26):
        root = "%s:\\" % chr(65 + i)
        if not mask >> i & 1 or k.GetDriveTypeW(root) != 2:
            continue
        label = ctypes.create_unicode_buffer(261)
        if not k.GetVolumeInformationW(root, label, 261, None, None, None, None, 0):
            continue
        out.append(describe(Path(root), label.value))
    return out


def describe(root, label=""):
    use = shutil.disk_usage(root)
    auto = root / "autoexec.ash"
    text = auto.read_text(encoding="latin1") if auto.is_file() else ""
    ours = re.search(r"^# profile (\w+)", text, re.M)
    return {"root": str(root), "label": label, "free": use.free, "total": use.total, "dcim": (root / "DCIM").is_dir(), "app": (root / "app" / "index.html").is_file(),
            "profile": ours[1] if ours else "", "foreign": bool(text) and not ours, "flash": (root / "update.cmd").is_file()}


def prepare_card(root):
    """copies the app and the picture profiles; pictures stay, somebody else's autoexec.ash is kept as h3b/last.ash"""
    root = Path(root)
    if not CARD.is_dir():
        raise Refused("找不到 sdcard 資料夾，先執行 python firmware/build.py")
    before = describe(root)
    files = {p.relative_to(CARD): p.read_bytes() for p in CARD.rglob("*") if p.is_file()}
    (root / "h3b").mkdir(exist_ok=True)
    if before["foreign"]:
        os.replace(root / "autoexec.ash", root / "h3b" / "last.ash")
    chosen = Path("h3b") / (before["profile"] + ".ash")
    if before["profile"] and chosen in files:
        files[Path("autoexec.ash")] = files[chosen]
    for name in ("stock.ash", "todo.ash", "done.txt", "tries.txt", "newh", "baseh", "view.ash", "viewb.ash", "size.txt"):         # of 1.2 to 1.4, nothing uses them any more
        (root / "h3b" / name).unlink(missing_ok=True)
    for name, data in files.items():
        p = root / name
        p.parent.mkdir(exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    bad = [str(n) for n, data in files.items() if (root / n).read_bytes() != data]
    if bad:
        raise Refused("寫進去的內容不一致：" + bad[0])
    return describe(root)


def dialog(kind, folder):
    """runs in a process of its own, prints the chosen paths"""
    import tkinter
    from tkinter import filedialog
    ctypes.windll.shcore.SetProcessDpiAwareness(1) if os.name == "nt" else None
    top = tkinter.Tk()
    top.withdraw()
    top.attributes("-topmost", True)
    at = {"parent": top, "initialdir": folder or None}
    if kind == "videos":
        got = filedialog.askopenfilenames(title="選影片", filetypes=[("影片", "*.mp4 *.mov *.m4v *.mkv"), ("所有檔案", "*.*")], **at)
    else:
        got = filedialog.askopenfilenames(title="選照片（可以一次選很多張）", filetypes=[("照片", "*.jpg *.jpeg *.png"), ("所有檔案", "*.*")], **at)
    sys.stdout.buffer.write(json.dumps(list(got)).encode())


def look(path):
    """what the page wants to know about a chosen file"""
    p = Path(path)
    out = {"path": str(p), "name": p.name, "size": p.stat().st_size}
    if p.suffix.lower() in (".mp4", ".mov", ".m4v", ".mkv"):
        from steady import extras, media
        i = media.Info(str(p))
        out.update(width=i.width, height=i.height, fps=round(float(i.fps), 2), seconds=float(i.frames / i.fps), parts=len(extras.chapters(str(p))))
    return out


class Bridge:
    def __init__(self, wifi="http://10.5.5.9", site="http://10.5.5.9:8080", live="http://10.5.5.9:8554", port=8533, home=HOME, picked=None):
        self.wifi, self.site, self.live, self.port, self.home, self.picked = wifi, site, live, port, Path(home), picked
        self.key, self.password, self.helper = secrets.token_hex(8), None, None
        self.jobs, self.known, self.folder = {}, set(), ""
        self.radio, self.line, self.bench = asyncio.Lock(), asyncio.Lock(), asyncio.Lock()
        self.tasks = set()

    # ---- the camera
    async def fetch(self, url, seconds=8):
        limit = aiohttp.ClientTimeout(total=seconds, sock_connect=2.5)
        async with self.http.get(URL(url, encoded=True), timeout=limit) as r:
            r.raise_for_status()
            return await r.read()

    async def hello(self):
        out = {"h3b": 1, "pc": 1, "key": self.key, "use": "", "job": "", "now": 0}
        self.password = helper = None                                # the old key is good until the new one is known: the live picture may come by meanwhile
        try:
            await self.fetch(self.wifi + "/bacpac/sd", 4)
            for again in (1, 1, 0):                                  # with the first live picture the camera starts its web server anew
                try:
                    await self.fetch(self.site + "/videos/app/start.sh", 5)      # without it the camera's own list program would answer, after a long time
                    await self.fetch(self.site + START, 15)
                    got = json.loads(await self.fetch(self.site + "/gp/hd2medialist?h3b", 10))
                    break
                except (aiohttp.ClientError, OSError) as e:
                    if not again or getattr(e, "status", 0) == 404:
                        raise
                    await asyncio.sleep(1)
            if got.get("h3b"):
                helper = got["key"]
                out.update({k: got[k] for k in ("h3b", "card", "use", "job", "now", "look", "live", "base", "view", "push") if k in got}, boot=got["key"])      # boot: another one after each start of the camera
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            pass                                                     # no camera, or a card without the app: the page finds out itself
        self.helper = helper
        return out

    async def ask(self, what):
        if HELPER.fullmatch(what):
            if not self.helper:
                raise Refused("記憶卡裡沒有 App 的檔案")
            url = "%s/gp/hd2medialist?h3b=%s&%s" % (self.site, self.helper, what)
            if what.startswith(("look=", "dates", "names")):          # onto the card, or a long list: neither keeps the buttons waiting
                return await self.fetch(url, 28)
            async with self.radio:
                return await self.fetch(url, 12)
        async with self.radio:
            m = re.fullmatch(r"(camera|bacpac)/(\w\w)(?:=([\w%./-]*))?", what)
            if not m:
                raise Refused("request")
            if self.password is None:
                b = await self.fetch(self.wifi + "/bacpac/sd", 5)
                self.password = quote(b[2:2 + b[1]].decode("latin1"), safe="")
            url = "%s/%s/%s?t=%s" % (self.wifi, m[1], m[2], self.password)
            return await self.fetch(url + ("&p=" + m[3] if m[3] is not None else ""))

    async def helper_or_camera(self, q):
        query = q.rel_url.raw_query_string
        if query == "h3b":
            return web.json_response(await self.hello())
        m = re.match(r"h3b=(\w*)&(.*)", query)
        if not m:
            return await self.forward(q)
        if m[1] != self.key:
            return web.Response(status=403, text="key")
        try:
            return web.Response(body=await self.ask(m[2]), headers={"Cache-Control": "no-store"})
        except Refused as e:
            return web.Response(status=400, text=str(e))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:      # the helper's own refusals mean something to the page
            return web.Response(status=getattr(e, "status", 504) if HELPER.fullmatch(m[2]) else 504)

    async def command(self, q):
        """the page starts the card's helper with it, which is not needed here, and makes the links for the live picture, which are"""
        return await (self.forward(q) if q.rel_url.raw_path_qs == LINKS else self.ping(q))

    async def forward(self, q):
        """pictures, clips and the live view go straight through"""
        ask = {k: q.headers[k] for k in ("Range", "If-Range") if k in q.headers}
        limit, out = aiohttp.ClientTimeout(total=None, sock_connect=3, sock_read=130 if q.path == "/gp/gpMediaList" else 30), None      # the list program may take that long
        try:
            async with self.http.request(q.method, URL(self.site + q.rel_url.raw_path_qs, encoded=True), headers=ask, timeout=limit) as r:
                out = web.StreamResponse(status=r.status, headers={k: r.headers[k] for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified") if k in r.headers})
                await out.prepare(q)
                async for part in r.content.iter_chunked(1 << 16):
                    await out.write(part)
                await out.write_eof()
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            if out is None:
                return web.Response(status=504)
            if q.transport:
                q.transport.close()                                  # or the page would wait for the rest
        return out

    async def push(self, q):
        """the live picture as it comes, and colour looks: from and to the program on the card"""
        key, _, rest = q.match_info["rest"].partition("/")
        if key != self.key or not self.helper:
            return web.Response(status=403, text="key")
        url, out = URL("%s/%s%s" % (self.live, self.helper, "/" + rest if rest else ""), encoded=True), None
        try:
            async with self.http.request(q.method, url, data=await q.read() if q.method == "POST" else None, timeout=aiohttp.ClientTimeout(total=None, sock_connect=3, sock_read=8)) as r:
                out = web.StreamResponse(status=r.status, headers={"Content-Type": "application/octet-stream", "Cache-Control": "no-store"})
                await out.prepare(q)
                async for part in r.content.iter_any():
                    await out.write(part)
                await out.write_eof()
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            if out is None:
                return web.Response(status=504)
            if q.transport:
                q.transport.close()
        return out

    # ---- files and work on this computer
    async def pick(self, q):
        kind = "videos" if q.query.get("what") == "videos" else "photos"
        if self.picked:
            got = [p.as_posix() for p in self.picked if (p.suffix.lower() == ".jpg") == (kind == "photos")]
        else:
            p = await asyncio.create_subprocess_exec(sys.executable, str(Path(__file__).resolve()), "--dialog", kind, self.folder, stdout=subprocess.PIPE, **HIDDEN)
            got = json.loads((await p.communicate())[0] or b"[]")
        got = [str(Path(p)) for p in got]                             # the window writes C:/a/b, the page gets and sends C:\a\b
        if got:
            self.folder = str(Path(got[0]).parent)
            self.known.update(got)
        try:
            return web.json_response([await asyncio.to_thread(look, p) for p in (got if kind == "photos" else sorted(got))])
        except Exception as e:
            raise Refused("這個檔案打不開：%s" % e)

    async def download(self, job, folder, names):
        """clips from the camera to Videos\\HERO3; an interrupted one goes on where it stopped"""
        to = self.home / folder
        to.mkdir(parents=True, exist_ok=True)
        out = []
        for i, name in enumerate(names):
            url, dst = URL("%s/videos/DCIM/%s/%s" % (self.site, folder, name), encoded=True), to / name
            part = dst.with_name(name + ".part")
            for tries in range(6):
                have = part.stat().st_size if part.exists() else 0
                try:
                    async with self.http.get(url, headers={"Range": "bytes=%d-" % have} if have else {}, timeout=aiohttp.ClientTimeout(total=None, sock_connect=5, sock_read=20)) as r:
                        if r.status == 200:
                            have = 0
                        elif r.status not in (206, 416):
                            raise Refused("相機裡找不到 " + name)
                        size = have + (r.content_length or 0) if r.status != 416 else have
                        if dst.exists() and dst.stat().st_size == size:
                            break
                        if r.status != 416:
                            with open(part, "ab" if have else "wb") as f:
                                async for data in r.content.iter_chunked(1 << 18):
                                    if job.get("state", "run") != "run":
                                        return []
                                    f.write(data)
                                    have += len(data)
                                    job.update(step="從相機下載", part=(i + have / max(1, size)) / len(names))
                    if have >= size:
                        os.replace(part, dst)
                        break
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    job.update(step="連線斷了，重新接上")
                    await asyncio.sleep(3)
            else:
                raise Refused("下載一直中斷。離相機近一點，或直接把記憶卡插進電腦")
            out.append(str(dst))
        return out

    async def run(self, job, do, files, extra, dst):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "files.txt").write_text("\n".join(files), encoding="utf-8")     # a time-lapse may have a thousand photos
            await self.tool(job, do, "@" + str(Path(d) / "files.txt"), extra, dst)

    async def tool(self, job, do, files, extra, dst):
        p = job["proc"] = await asyncio.create_subprocess_exec(sys.executable, "-u", str(TOOL), do, files, "-o", str(dst), *extra, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **QUIET)
        seen = ""
        while data := await p.stdout.read(4096):
            seen = (seen + data.decode("utf-8", "replace"))[-6000:]
            m = re.findall(r"(分析晃動|輸出影片|處理中)\s+([\d.]+)%", seen)
            if m:
                job.update(step=m[-1][0], part=float(m[-1][1]) / 100)
        await p.wait()
        job["proc"] = None
        if p.returncode and job["state"] == "run":
            say = re.findall(r"錯誤：(.*)", seen)
            raise Refused(say[-1].strip() if say else "處理失敗：" + (seen.strip().splitlines() or ["沒有訊息"])[-1][-300:])

    async def work(self, job, do, files, camera, extra):
        try:
            if camera:
                async with self.line:
                    if job["state"] != "run":
                        return
                    files = await self.download(job, *camera)
                if job["state"] != "run":
                    return
                self.known.update(files)
                job["files"] = files
            job.update(step="排隊中", part=0)
            async with self.bench:
                if job["state"] != "run":
                    return
                ext = {"night": ".jpg", "straight": ".jpg"}.get(do, ".mp4")
                for i, group in enumerate([[f] for f in files] if do == "straight" else [files]):
                    dst = result_name(Path(group[0]), "timewarp" if "--speed" in extra and extra[extra.index("--speed") + 1] != "1" else TAGS[do], ext, self.home)
                    job["making"] = str(dst)
                    await self.run(job, do, group, extra, dst)
                    if job["state"] != "run":
                        break
                    job["out"].append(str(dst))
                    job["part"] = (i + 1) / len(files)
            if job["state"] == "run":
                job.update(state="done", part=1, step="完成")
        except Refused as e:
            job.update(state="fail", step=str(e))
        except Exception as e:
            job.update(state="fail", step="沒有完成：%s" % e)
        finally:
            job["ended"] = time.time()
            if job["state"] != "done" and job.get("making") and job["making"] not in job["out"]:
                await self.sweep(Path(job["making"]))

    @staticmethod
    async def sweep(p):
        """what an unfinished job leaves behind: its result and that name with .part.mp4 and so on"""
        for tries in range(25):
            left = [f for f in p.parent.iterdir() if f.name == p.name or f.name.startswith(p.name + ".")] if p.parent.is_dir() else []
            for f in left:
                try:
                    f.unlink()
                except OSError:                                      # its program is still closing
                    pass
            if not left:
                break
            await asyncio.sleep(0.2)

    async def start(self, q):
        s = await q.json()
        do = s.get("do")
        if do not in TAGS:
            raise Refused("do")
        extra, camera, files = arguments(do, s.get("options") or {}), None, []
        if "camera" in s:
            folder, names = s["camera"]["d"], s["camera"]["names"]
            if not re.fullmatch(r"\w{8}", folder) or not names or not all(re.fullmatch(r"\w{8}\.\w{3}", n) for n in names):
                raise Refused("檔名不對")
            camera = (folder, names)
        else:
            files = s.get("files") or []
            if not files or not all(f in self.known for f in files):
                raise Refused("先選檔案")
            gone = [Path(f).name for f in files if not Path(f).is_file()]
            if gone:
                raise Refused("找不到 %s。檔案搬走了，或是記憶卡拔掉了" % gone[0])
        ident = str(len(self.jobs) + 1)
        job = self.jobs[ident] = {"id": ident, "do": do, "name": (camera[1] if camera else [Path(files[0]).name])[0], "count": len(camera[1]) if camera else len(files), "options": s.get("options") or {},
                                  "files": files, "out": [], "state": "run", "step": "準備中", "part": 0, "began": time.time(), "ended": 0, "proc": None}
        t = asyncio.create_task(self.work(job, do, files, camera, extra))
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return web.json_response(self.show(job))

    @staticmethod
    def show(job):
        return {k: v for k, v in job.items() if k not in ("proc", "making")} | {"seconds": round((job["ended"] or time.time()) - job["began"])}

    async def list_jobs(self, q):
        return web.json_response([self.show(j) for j in reversed(self.jobs.values())])

    def job(self, q):
        j = self.jobs.get(q.query.get("id", ""))
        if not j:
            raise web.HTTPNotFound()
        return j

    async def stop(self, q):
        j = self.job(q)
        if j["state"] == "run":
            j.update(state="stop", step="已取消")
            if j["proc"]:
                if os.name == "nt":                                  # the job's own ffmpeg goes with it
                    await (await asyncio.create_subprocess_exec("taskkill", "/T", "/F", "/PID", str(j["proc"].pid), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET)).wait()
                else:
                    j["proc"].kill()
        else:
            self.jobs.pop(j["id"])
        return web.json_response({})

    async def file(self, q):
        j = self.job(q)
        p = j["files" if q.query.get("which") == "in" else "out"][int(q.query.get("n", 0))]
        return web.FileResponse(p)

    async def reveal(self, q):
        subprocess.Popen(["explorer", "/select,", self.job(q)["out"][0]])
        return web.json_response({})

    async def list_drives(self, q):
        return web.json_response(await asyncio.to_thread(drives))

    async def card(self, q):
        root = (await q.json()).get("root")
        if root not in [d["root"] for d in await asyncio.to_thread(drives)]:
            raise Refused("這張卡已經拔掉了")
        try:
            return web.json_response(await asyncio.to_thread(prepare_card, root))
        except OSError:
            raise Refused("寫不進這張卡。檢查卡側邊的防寫開關和剩餘空間")

    # ---- serving
    @web.middleware
    async def guard(self, q, handler):
        if q.host not in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port) or q.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            return web.Response(status=403, text="only from this computer")
        if q.path.startswith("/pc/") and q.path != "/pc/ping" and q.query.get("k") != self.key:
            return web.json_response({"error": "程式重新開過了，按 F5 重新整理這個頁面"}, status=403)
        try:
            return await handler(q)
        except Refused as e:
            return web.json_response({"error": str(e)}, status=400)

    async def page(self, q):
        return web.FileResponse(ROOT / "app" / "index.html", headers={"Cache-Control": "no-cache"})

    async def serve(self):
        self.http = aiohttp.ClientSession(auto_decompress=False)
        app = web.Application(middlewares=[self.guard], client_max_size=1 << 20)
        add = app.router.add_get
        add("/", self.page)
        add("/icon.png", self.icon)
        add("/pc/ping", self.ping)
        add("/gp/gpExec", self.command)
        add("/gp/hd2medialist", self.helper_or_camera)
        for path in ("/gp/{rest:.*}", "/videos/{rest:.*}", "/live/{rest:.*}"):
            add(path, self.forward)
        add("/push/{rest:.*}", self.push)
        app.router.add_post("/push/{rest:.*}", self.push)
        for name, fn in (("pick", self.pick), ("jobs", self.list_jobs), ("file", self.file), ("drives", self.list_drives)):
            add("/pc/" + name, fn)
        for name, fn in (("start", self.start), ("stop", self.stop), ("reveal", self.reveal), ("card", self.card)):
            app.router.add_post("/pc/" + name, fn)
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", self.port).start()

    async def ping(self, q):
        return web.json_response({"status": "ok", "h3b": "bridge"})

    async def icon(self, q):
        return web.FileResponse(ROOT / "app" / "icon.png")

    async def close(self):
        for j in self.jobs.values():
            if j["proc"]:
                j["proc"].kill()
        await self.runner.cleanup()
        await self.http.close()


def running(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/pc/ping" % port, timeout=1) as r:
            return json.load(r).get("h3b") == "bridge"
    except (OSError, ValueError):
        return False


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", type=int, default=8533)
    a.add_argument("--wifi", default="http://10.5.5.9", help="相機的 Wi-Fi 模組")
    a.add_argument("--web", default="http://10.5.5.9:8080", help="相機的網頁伺服器")
    a.add_argument("--live", default="http://10.5.5.9:8554", help="相機的即時畫面")
    a.add_argument("--no-open", action="store_true", help="不要打開瀏覽器")
    a.add_argument("--home", type=Path, default=HOME, help="從相機下載的檔案放這裡")
    a.add_argument("--pick", type=Path, nargs="+", help=argparse.SUPPRESS)        # answers the file dialog, for tests
    a.add_argument("--dialog", nargs=2, help=argparse.SUPPRESS)
    o = a.parse_args()
    if o.dialog:
        return dialog(*o.dialog)
    address = "http://127.0.0.1:%d/" % o.port
    if running(o.port):
        print("已經開著了：" + address)
        return webbrowser.open(address)

    async def go():
        b = Bridge(o.wifi, o.web, o.live, o.port, o.home, o.pick)
        await b.serve()
        print("HERO3 工具：%s\n關掉這個視窗就會結束。" % address, flush=True)
        if not o.no_open:
            webbrowser.open(address)
        try:
            await asyncio.Event().wait()
        finally:
            await b.close()
    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
