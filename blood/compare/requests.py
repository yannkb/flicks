#!/usr/bin/env python3
"""requests.py RUST BLOOD WORK [SEED N]: two servers, `crates/server/examples/server.rs` and `compare/server.blood`, each
with a folder of its own under WORK, get the same requests. What they answer has to be the same, but for keys, times and
numbers made at random. Needs a Python with TLS 1.3, which the one of macOS lacks."""
import atexit, base64, hashlib, hmac, json, os, random, re, shutil, socket, sqlite3, ssl, struct, subprocess, sys, time

# ---------------------------------------------------------------- P-256, enough to sign
P = 2**256 - 2**224 + 2**192 + 2**96 - 1; N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296, 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)
def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0: return None
        m = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, P) % P
    else: m = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P
def mul(k, p=G):
    r = None
    while k:
        if k & 1: r = add(r, p)
        p = add(p, p); k >>= 1
    return r
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def unb64(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def lp(b): return struct.pack(">I", len(b)) + b

class Key:
    def __init__(self, secret): self.d = int.from_bytes(secret, "big"); x, y = mul(self.d); self.public = bytes([2 + y % 2]) + x.to_bytes(32, "big")
    def sign(self, message):
        e = int.from_bytes(hashlib.sha256(message).digest(), "big"); k = random.randrange(1, N)
        r = mul(k)[0] % N; s = pow(k, -1, N) * (e + r * self.d) % N
        return r.to_bytes(32, "big") + s.to_bytes(32, "big")

class Server:
    def __init__(self, program, folder, port, web=None):
        os.makedirs(folder, exist_ok=True); self.folder, self.port = folder, port
        self.log = open(folder + ".log", "a"); self.program = program; self.web = web; self.start()
    def start(self):
        env = dict(os.environ); env.pop("FLICKS_TMDB_KEY", None)
        self.p = subprocess.Popen([self.program, self.folder, str(self.port)] + ([self.web] if self.web else []), stdout=subprocess.PIPE, stderr=self.log, env=env)
        atexit.register(self.p.kill)
        assert self.p.stdout.readline() == b"ready\n", "didn't start"
        self.key = Key(open(self.folder + "/server.key", "rb").read())
    def stop(self): self.p.kill(); self.p.wait()
    def connect(self, timeout=20):
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); c.check_hostname = False; c.verify_mode = ssl.CERT_NONE; c.minimum_version = ssl.TLSVersion.TLSv1_3
        s = c.wrap_socket(socket.create_connection(("127.0.0.1", self.port), timeout=timeout)); return s
    def signed(self, key, method, path, body=b"", span=b"", at=0, nonce=None):
        when = int(time.time()) + at; nonce = nonce or os.urandom(16)
        m = b"flicks-req-v1\0" + lp(self.key.public) + lp(method.encode()) + lp(path.encode()) + lp(span) + hashlib.sha256(body).digest() + struct.pack(">Q", when) + nonce
        return f"Flicks {b64(key.public)} {when} {b64(nonce)} {b64(key.sign(m))}"
    def ask(self, method, path, body=b"", key=None, span=None, headers=(), at=0, nonce=None):
        key = key or self.key; lines = [f"{method} {path} HTTP/1.1", "host: x", "connection: close"]
        lines.append("authorization: " + self.signed(key, method, path, body, (span or "").encode(), at, nonce))
        if span is not None: lines.append("range: " + span)
        if body: lines.append(f"content-length: {len(body)}")
        return self.raw(("\r\n".join(lines + list(headers)) + "\r\n\r\n").encode() + body)
    def raw(self, data, wait=None):
        s = self.connect(); out = b""
        try:
            for piece in data if isinstance(data, list) else [data]: s.sendall(piece); time.sleep(wait or 0)
        except OSError: pass
        try:
            while True:
                d = s.recv(1 << 20)
                if not d: break
                out += d
        except (OSError, ssl.SSLError) as e: out += b"" if isinstance(e, (ssl.SSLEOFError, ConnectionResetError)) else b"<%s>" % type(e).__name__.encode()
        s.close(); return out

def parse(raw):
    """All answers of a connection: status, headers by name, body."""
    out = []
    while raw:
        head, mark, rest = raw.partition(b"\r\n\r\n")
        if not mark: out.append(raw); break
        lines = head.decode("latin1").split("\r\n"); h = sorted((l.split(": ", 1)[0].lower(), l.split(": ", 1)[1]) for l in lines[1:] if l)
        n = int(dict(h).get("content-length", 0)); body = rest[:n]; raw = rest[n:]
        out.append((lines[0], [(k, "-" if k == "date" else v) for k, v in h], body))
    return out

class Two:
    def __init__(self, rust, blood, work, web=None):
        shutil.rmtree(work, ignore_errors=True); os.makedirs(work); work = os.path.realpath(work); base = random.randrange(20000, 50000)
        self.both = [Server(rust, work + "/a", base, web), Server(blood, work + "/b", base + 1, web)]; self.n = self.bad = 0; self.seen = {}
        self.swap = []  # what each says in its own words
    def clean(self, i, answers):
        out = []
        for a in answers:
            if isinstance(a, bytes): out.append(a); continue
            line, h, body = a
            for x in self.swap: body = body.replace(x[i], b"<same>")
            if dict(h).get("content-type") == "application/json" and body:
                try:
                    v = json.loads(body); body = json.dumps(self.hide(v), sort_keys=True).encode()
                except ValueError: pass
            if b"<" in body or b'"#' in body: h = [(k, "-" if k == "content-length" else v) for k, v in h]
            out.append((line, h, body))
        return out
    def hide(self, v):
        if isinstance(v, dict): return {k: "#" if k in ("signature", "link", "port", "expires_in", "created_at", "added_at", "key", "upload_id") and x is not None or k == "pairing" and x else self.hide(x) for k, x in v.items()}
        return [self.hide(x) for x in v] if isinstance(v, list) else v
    def same(self, name, ask):
        raw = [ask(s) for s in self.both]; got = [self.clean(i, parse(r)) for i, r in enumerate(raw)]; self.n += 1
        for a in got[0]: self.seen[a[0] if not isinstance(a, bytes) else "junk"] = self.seen.get(a[0] if not isinstance(a, bytes) else "junk", 0) + 1
        if got[0] != got[1]: self.bad += 1; print(f"DIFF {name}\n  rust  {str(got[0])[:700]}\n  blood {str(got[1])[:700]}")
        return [parse(r) for r in raw]
    def end(self):
        alive = [s.p.poll() for s in self.both]
        for s in self.both: s.stop()
        print(f"{self.n} requests, {self.bad} different, stopped: {alive}, {self.seen}"); return self.bad or any(a is not None for a in alive)
