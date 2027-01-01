#!/usr/bin/env python3
"""streams.py make SERVER DIR      makes films, lets a Flicks server (`compare/server.blood`) cut them, and keeps the parts
streams.py cases RUST BLOOD FILE  adds to `../player/answers.txt`, after `plays.py cases`, streams of its two films
streams.py long SERVER DIR      the same for one film of 220 s at 11 Mbit/s
streams.py watch DIR PROGRAM..  plays that by the clock over a network that gives 20, 8, 3, 8 and 20 Mbit/s, each for 35 s
streams.py run DIR RUST BLOOD N SEED [whole|broken]
Plays them from a server that gives both halves of `player` the same parts, damaged in the same way. Needs a Python with
TLS 1.3, which the one of macOS lacks, and `openssl`."""
import base64, json, os, random, re, shutil, socket, ssl, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plays, requests

def make(program, d, long=False):
    shutil.rmtree(d, ignore_errors=True); films = d + "/films"; os.makedirs(films)
    v = lambda s, r=24: ["-f", "lavfi", "-i", f"testsrc2=size={s}:rate={r},noise=alls=12:allf=t"]
    a = lambda f=440, r=48000: ["-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate={r}"]
    x264 = ["-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k", "-x264-params", "keyint=96:min-keyint=96:scenecut=0:bframes=2"]
    both = {
        "One.2001.mp4": v("1920x1080") + a() + x264 + ["-b:v", "6000k"] + ["-c:a", "aac", "-ac", "2"],
        "Two.2002.mkv": v("1280x720", 25) + a() + a(880, 44100) + ["-map", "0", "-map", "1", "-map", "2", "-metadata:s:a:0", "language=fre", "-metadata:s:a:1", "title=Other", "-disposition:a:0", "0", "-disposition:a:1", "default"] + x264 + ["-c:a:0", "ac3", "-c:a:1", "aac"],
        "Open.2003.mp4": v("1280x720") + a() + ["-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k", "-x264-params", "keyint=96:min-keyint=96:scenecut=0:bframes=3:open-gop=1", "-c:a", "aac", "-ac", "2"],
        "Silent.2004.mp4": v("1280x720") + ["-c:v", "libx265", "-preset", "ultrafast", "-b:v", "2000k", "-tag:v", "hvc1", "-x265-params", "keyint=96:min-keyint=96:scenecut=0:open-gop=0:log-level=error"],
    }
    if long: both = {"Long.2005.mp4": v("1920x1080") + a() + ["-c:v", "libx264", "-preset", "veryfast", "-b:v", "11M", "-maxrate", "13M", "-bufsize", "13M", "-x264-params", "keyint=96:min-keyint=96:scenecut=0:bframes=2", "-c:a", "aac", "-ac", "2"]}
    for name, args in both.items(): subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-t", "220" if long else "42", f"{films}/{name}"], check=True)
    sizes = {os.path.getsize(f"{films}/{n}"): n for n in both}
    s = requests.Server(program, d + "/server", random.randrange(20000, 50000))
    ask = lambda method, path, body=b"": requests.parse(s.ask(method, path, body))[0]
    print(ask("POST", "/admin/folders", json.dumps({"path": films}).encode())[0])
    while True:
        items = json.loads(ask("GET", "/items?limit=200&offset=0")[2])
        if len(items) == len(both): break
        time.sleep(0.3)
    for e in items:
        e = e.get("item", e); out = f"{d}/{e['id']}"; os.makedirs(out)
        def get(name):
            for _ in range(20):
                line, _, body = ask("GET", f"/hls/{e['id']}/{name}")
                if "200" in str(line): break
                time.sleep(1)
            else: raise SystemExit(f"{name}: {line}")
            os.makedirs(os.path.dirname(f"{out}/{name}") or out, exist_ok=True); open(f"{out}/{name}", "wb").write(body); return body.decode(errors="replace")
        for l in get("master.m3u8").split("\n"):
            m = re.search(r'URI="(a\d+)\.m3u8"', l) or re.fullmatch(r"(v?\d+)\.m3u8", l)
            if not m: continue
            for p in get(m[1] + ".m3u8").split("\n"):
                q = re.search(r'URI="(.*?)"', p)
                if q: get(q[1])
                elif p.endswith(".m4s"): get(p)
        name = sizes[e["size"]]; os.link(f"{films}/{name}", f"{out}/film")
        print(name, e["id"], sorted(os.listdir(out)))
    s.stop()

SECRET = bytes(range(1, 33))

class Fake:
    """Serves the films of a folder. The number of a file says which film it is, and how it is damaged."""
    def __init__(self, d, broken):
        self.d, self.broken = d, broken; self.ids = sorted(n for n in os.listdir(d) if n.isdigit()); self.key = requests.Key(SECRET); self.plans = {}; self.log = {}
        t = tempfile.mkdtemp(); x = requests.mul(self.key.d); point = b"\4" + x[0].to_bytes(32, "big") + x[1].to_bytes(32, "big")
        der = bytes.fromhex("30770201010420") + SECRET + bytes.fromhex("a00a06082a8648ce3d030107a144034200") + point
        open(t + "/k", "w").write("-----BEGIN EC PRIVATE KEY-----\n" + base64.encodebytes(der).decode() + "-----END EC PRIVATE KEY-----\n")
        subprocess.run(["openssl", "req", "-x509", "-key", t + "/k", "-out", t + "/c", "-days", "30", "-subj", "/CN=flicks", "-addext", "subjectAltName=DNS:flicks"], check=True, capture_output=True)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.tls.minimum_version = ssl.TLSVersion.TLSv1_3; self.tls.load_cert_chain(t + "/c", t + "/k"); shutil.rmtree(t)
        self.l = socket.create_server(("127.0.0.1", 0), backlog=500); self.port = self.l.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()
    def film(self, n): return f"{self.d}/{self.ids[n % len(self.ids)]}"
    def plan(self, n):
        if n in self.plans: return self.plans[n]
        r = random.Random(n); f = self.film(n); names = [os.path.relpath(os.path.join(p, x), f) for p, _, xs in os.walk(f) for x in xs]
        out = {}
        if self.broken and r.random() < 0.95:
            # The start and the lists matter more than one of the many parts.
            for _ in range(r.choice((1, 1, 2, 6))):
                few = [x for x in names if not x.endswith("m4s")]; x = r.choice(few if r.random() < 0.45 else sorted(names))
                out[x] = (r.choice(("status", "status", "damage", "damage", "damage", "text", "swap", "short", "drop")), r.randrange(1 << 30))
            if r.random() < 0.2: out[r.choice(("v480", "v720", "v1080", "0"))] = ("status", r.randrange(1 << 30))
        self.plans[n] = out; return out
    def body(self, n, name):
        f = self.film(n)
        try: b = open(f"{f}/{name}", "rb").read()
        except OSError: return 404, b"{}"
        what = self.plan(n).get(name) or self.plan(n).get(name.split("/")[0].split(".")[0])
        if not what: return 200, b
        r = random.Random(what[1]); k = what[0]
        if k == "status": return r.choice((404, 422, 503, 500, 401, 403)), b'{"error":"no"}'
        if k == "drop": return 0, b""
        if k == "short": return 200, b[: r.randrange(len(b))]
        if k == "swap":
            d = os.path.dirname(f"{f}/{name}"); other = r.choice(sorted(x for x in os.listdir(d) if os.path.isfile(d + "/" + x) and x != "film")); return 200, open(f"{d}/{other}", "rb").read()
        if k == "text" and (name.endswith("m3u8")):
            t = b.decode(); ls = t.split("\n"); i = r.randrange(len(ls))
            c = r.randrange(7)
            if c == 0: ls.pop(i)
            elif c == 1: ls.insert(i, r.choice(ls))
            elif c == 2: ls.insert(i, r.choice(("", "# a word", "#EXT-X-KEY:METHOD=NONE", "#EXT-X-DISCONTINUITY", "\t", "x")))
            elif c == 3: ls[i] = re.sub(r"\d+", lambda m: r.choice((m[0], "0", "+" + m[0], "99999999999999999999", "0" + m[0], str(r.randrange(1 << r.randrange(1, 40))))), ls[i])
            elif c == 4: ls[i] = ls[i].replace(",", r.choice((",,", "", ";", " ,")), 1)
            elif c == 5: ls[i] = ls[i].replace('"', "", 1)
            else: j = r.randrange(len(ls)); ls[i], ls[j] = ls[j], ls[i]
            return 200, r.choice(("\n", "\n", "\r\n")).join(ls).encode()
        return 200, bytes(plays.damage(r, b))
    def send(self, s, data): s.sendall(data)
    def run(self):
        while True:
            try: c, _ = self.l.accept()
            except OSError: return
            threading.Thread(target=self.one, args=(c,), daemon=True).start()
    def one(self, c):
        try:
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); c.settimeout(30); s = self.tls.wrap_socket(c, server_side=True); head = b""
            while b"\r\n\r\n" not in head:
                d = s.recv(65536)
                if not d: return
                head += d
            path = head.split(b" ")[1].decode(); parts = path.split("/"); n = int(parts[2]); more = ""
            if parts[1] == "files":
                a, b = map(int, re.search(rb"range: bytes=(\d+)-(\d+)", head, re.I).groups())
                with open(self.film(n) + "/film", "rb") as f: f.seek(a); body = f.read(b - a + 1)
                code = 206
                size = os.path.getsize(self.film(n) + "/film"); more = f"content-range: bytes {a}-{a + len(body) - 1}/{size}\r\n"
                if self.broken and random.Random(n * 1000 + a).random() < 0.02: body = body[:-1]; code = random.Random(a).choice((206, 404, 500))
            else: code, body = self.body(n, "/".join(parts[3:]))
            if code == 0: return
            self.send(s, f"HTTP/1.1 {code} X\r\ncontent-type: x\r\n{more}content-length: {len(body)}\r\n\r\n".encode() + body)
            s.unwrap()
        except (OSError, ssl.SSLError, ValueError, AttributeError): pass
        finally: c.close()

def script(r, length=42, wait=700):
    t, out = 0, ["tracks", f"wait {wait}", "next 0"]
    def steps(n, ns):
        nonlocal t
        for _ in range(n): t += int(ns); out.append(f"next {t}")
    for _ in range(r.randrange(2, 5)):
        k = r.randrange(7)
        if k < 3: out.append("play")
        elif k < 5: out.append(f"seek {r.choice((0, r.uniform(0, length), r.randrange(length + 1), length - 0.1))}"); out.append(f"wait {wait}")
        elif k == 5: out.append(f"audio {r.choice(('-', 0, 1, 2))}"); out.append(f"wait {wait}")
        else: out.append(f"pause {t}")
        steps(r.randrange(40, 150), r.choice((1e9 / 24, 5e7, 1e8)))
    return "\n".join(out) + "\n"

def one(job):
    fake, rust, blood, n = job
    r = random.Random(n); ranges = r.random() < 0.25
    size = os.path.getsize(fake.film(n) + "/film") if ranges else 0
    with tempfile.TemporaryDirectory() as t:
        open(t + "/s", "w").write(script(r)); got = []
        for p in (rust, blood):
            try: x = subprocess.run([p, "net", f"127.0.0.1:{fake.port}", requests.b64(fake.key.public), str(n), str(size), t + "/s", "here"], capture_output=True, timeout=200, env={**os.environ, "THREADS": "1"})
            except subprocess.TimeoutExpired: got.append(("timeout", "")); continue
            got.append((x.returncode, x.stdout.decode(errors="replace").replace("connection closed before the answer was whole", "connection error") + ("" if x.returncode == 0 else x.stderr.decode(errors="replace")[:300])))
    a, b = got; kind = ("ranges " if ranges else "stream ") + ("opened" if a[1][:1] == "[" else "refused")
    if a == b: return n, kind, None, a[1]
    la, lb = a[1].split("\n"), b[1].split("\n"); i = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), min(len(la), len(lb)))
    return n, kind, f"{fake.plan(n)} {a[0]} {b[0]} line {i}\n  R {(la + [''])[i][:300]}\n  B {(lb + [''])[i][:300]}", a[1]

class Slow(Fake):
    """As fast as a network whose speed changes."""
    start = None; free = 0
    def send(self, s, data):
        self.start = self.start or time.time()
        for i in range(0, len(data), 8192):
            at = max(self.free, time.time() - 0.004); self.free = at + min(8192, len(data) - i) * 8 / (20e6, 8e6, 3e6, 8e6, 20e6)[min(4, int((at - self.start) / 35))]
            time.sleep(max(0, self.free - time.time())); s.sendall(data[i : i + 8192])

def watch(d, program):
    fake = Slow(d, False)
    return f"{program}\n" + subprocess.run([program, "watch", f"127.0.0.1:{fake.port}", requests.b64(fake.key.public), "1", "200"], capture_output=True, text=True).stdout

class Given(Fake):
    """One stream, with the changes that `plan` names: a status, 0 to hang up, or bytes."""
    def film(self, n): return f"{self.d}/1"
    def body(self, n, name):
        try: b = bytearray(open(f"{self.d}/1/{name}", "rb").read())
        except OSError: return 404, b"{}"
        what = self.now.get(name)
        if isinstance(what, int): return what, b""
        for at, x in what or []: b[at] = x
        return 200, bytes(b)

def aimed(d):
    """Parts with one thing wrong each: a picture that needs the one before, and samples of another length or size."""
    def at(x, b): i = x.index(b"trun") + 4; flags = int.from_bytes(x[i + 1 : i + 4], "big"); n = int.from_bytes(x[i + 4 : i + 8], "big"); return i + 8 + 4 * bool(flags & 1) + 4 * bool(flags & 4), [4 * bool(flags & f) for f in (256, 512, 1024, 2048)], n
    def put(i, v): return [(i + k, x) for k, x in enumerate(v.to_bytes(4, "big"))]
    for k in (0, 3, 7):
        x = open(f"{d}/0/{k}.m4s", "rb").read(); i = x.index(b"mdat"); yield {f"0/{k}.m4s": [(x.index(b"\x65", i), 0x41)]}
        x = open(f"{d}/v480/{k}.m4s", "rb").read(); i = x.index(b"mdat"); yield {f"v480/{k}.m4s": [(x.index(b"\x65", i), 0x41)]}
    for name, row in (("0/2.m4s", -1), ("0/2.m4s", -2), ("0/7.m4s", -1), ("a1/2.m4s", 3), ("a1/2.m4s", -1)):
        x = open(f"{d}/{name}", "rb").read(); i, wide, n = at(x, x); i += sum(wide) * (row % n)
        if wide[0]:
            for v in (1, int.from_bytes(x[i : i + 4], "big") - 1, int.from_bytes(x[i : i + 4], "big") * 3): yield {name: put(i, v)}
        if wide[3]: yield {name: put(i + sum(wide[:3]), 1)}

def cases(rust, blood, out):
    text = open(out).read(); text = text[: text.index("\nstream ") + 1] if "\nstream " in text else text
    parts = {l.split(" ")[1]: base64.b64decode(l.split(" ")[2]) for l in text.split("\n") if l.startswith("part ")}
    r = random.Random(3); said = []
    with tempfile.TemporaryDirectory() as t:
        for n, b in parts.items(): open(f"{t}/{n}", "wb").write(b)
        os.makedirs(t + "/d/1"); subprocess.run([blood, "cut", t + "/small", t + "/large", t + "/d/1"], check=True); shutil.copy(t + "/large", t + "/d/1/film")
        fake = Given(t + "/d", False); names = sorted(os.path.relpath(os.path.join(p, x), t + "/d/1") for p, _, xs in os.walk(t + "/d/1") for x in xs); names.remove("film")
        plans = [{}] * 8 + [{"master.m3u8": x} for x in (404, 404, 404, 422, 503)] + [{"0.m3u8": 404}, {"0.m3u8": 500}, {"0/init.mp4": 422}, {"0/init.mp4": 0}, {"0/3.m4s": 503}, {"0/3.m4s": 500}, {"0/3.m4s": 0}, {"v480.m3u8": 422}, {"v480/init.mp4": 401}, {"v480/0.m4s": 503}, {"a1/2.m4s": 404}, {"a1.m3u8": 0}, {"master.m3u8": 500}] + [{"master.m3u8": [(open(t + "/d/1/master.m3u8", "rb").read().index(b"flicks"), 120)]}] * 3
        for i in range(20):
            x = r.choice(names); size = os.path.getsize(f"{t}/d/1/{x}")
            plans.append({x: [(r.randrange(min(size, 1200)), r.randrange(256)) for _ in range(r.choice((1, 3, 20)))]})
        plans += aimed(t + "/d/1")
        for i, plan in enumerate(plans):
            fake.now = plan; size = len(parts["large"]) if plan.get("master.m3u8") in (404, 422, 503) else 0; lines = script(r, 30, 250); open(t + "/s", "w").write(lines)
            x = subprocess.run([rust, "net", f"127.0.0.1:{fake.port}", requests.b64(fake.key.public), "1", str(size), t + "/s", "here"], capture_output=True, env={**os.environ, "THREADS": "1"}, check=True).stdout.decode().replace("connection error", "connection closed before the answer was whole")
            told = lambda w: str(w) if isinstance(w, int) else ",".join(f"{a}:{b}" for a, b in w)
            said.append(f"stream {size} {' '.join(f'{k}={told(w)}' for k, w in plan.items())}\n" + plays.told(lines, x))
    open(out, "w").write(text + "".join(said))

if __name__ == "__main__":
    if sys.argv[1] == "make": make(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "long": make(sys.argv[2], sys.argv[3], True)
    elif sys.argv[1] == "watch":
        with ThreadPoolExecutor(8) as pool: print("".join(pool.map(lambda p: watch(sys.argv[2], p), sys.argv[3:])))
    elif sys.argv[1] == "cases": cases(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        d, rust, blood, n, seed = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]); fake = Fake(d, "broken" in sys.argv); count = {}
        with ThreadPoolExecutor(int(os.environ.get("JOBS", "4"))) as pool:
            for s, kind, diff, _ in pool.map(one, [(fake, rust, blood, seed + i) for i in range(n)]):
                count[kind] = count.get(kind, 0) + 1
                if diff: print(f"DIFF {s} {kind}: {diff}", flush=True); count["different"] = count.get("different", 0) + 1
        print(count)
