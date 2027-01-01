#!/usr/bin/env python3
"""record.py SERVER FILMS WORK > server/answers.txt: what the server in Rust (`crates/server/examples/server.rs`) answers to
a list of requests, one JSON object a line, for `server/tests.blood` to ask again. FILMS has a.mkv, b.mp4, c.mp4, d.mkv,
e.mkv and e.mp4, small films made for this. Needs a Python with TLS 1.3, which the one of macOS lacks."""
import base64, hashlib, hmac, json, os, re, shutil, sys, time
sys.dont_write_bytecode = True
from requests import Key, Server, b64, lp, parse, unb64

rust, films, work = sys.argv[1:]
shutil.rmtree(work, ignore_errors=True); os.makedirs(work + "/lib"); os.makedirs(work + "/web"); work = os.path.realpath(work)
open(work + "/web/index.html", "w").write("<index.html>")
os.environ["FLICKS_NO_STILLS"] = "1"
s = Server(rust, work + "/data", 20000 + os.getpid() % 20000, work + "/web")
who = {"root": s.key, "ana": Key(b"\5" * 32), "bo": Key(b"\6" * 32), "cy": Key(b"\7" * 32)}
kept, last, steps, ANSWER = {}, b"", [], [b""]

HIDDEN = ["key", "signature", "link", "port", "created_at", "added_at", "expires_in", "upload_id", "url", "expires", "still", "backdrop"]

# What every answer says.
USUAL = [("access-control-allow-origin", "*"), ("access-control-expose-headers", "Content-Range, Content-Length, Accept-Ranges"), ("date", "-")]

def fill(text):
    for name, value in {"lib": work + "/lib", "data": s.folder, "web": work + "/web", "port": str(s.port), **kept}.items(): text = text.replace("{" + name + "}", value)
    return text

def hide(text):
    for name in HIDDEN: text = re.sub(r'"%s":("[^"]*"|\d+)' % name, '"%s":#' % name, text)
    text = re.sub(r'token=[^"\n]+', "token=#", re.sub(r'"pairing":\d+', '"pairing":#', text))
    return text.replace(work + "/lib", "{lib}").replace(s.folder, "{data}").replace(work + "/web", "{web}")

def shown(raw, encoded):
    """Every answer: its status, its headers in order, and its body, or what stands for it."""
    out = []
    for a in parse(raw):
        if isinstance(a, bytes): out.append("junk " + a.decode("latin1")); continue
        line, heads, body = a
        lines = [line.split(" ", 1)[1]] + ["%s: %s" % x for x in heads if x not in USUAL and x != ("content-length", str(len(body)))] + ["no " + x[0] for x in USUAL if x not in heads]
        try: text = body.decode()
        except UnicodeDecodeError: text = None
        # Names in order, as they needn't come in the same one.
        try: text = json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"), ensure_ascii=False) if ("content-type", "application/json") in heads else text
        except ValueError: pass
        if text is not None: text = hide(text)
        if encoded and line[9:12] == "200": text = "~"
        elif text is None or len(text) > 60000 or "\0" in text: text = "#%s %d" % (hashlib.sha256(body).hexdigest()[:16], len(body))
        out.append("\n".join(lines) + "\n\n" + text)
    return "\n---\n".join(out)

def hk(salt, ikm): return hmac.new(hmac.new(salt, ikm, hashlib.sha256).digest(), b"\1", hashlib.sha256).digest()

def redeem(step):
    """The request of a device that wants in, with one field changed."""
    device = who[step["who"]]; code = unb64(kept["link"].split("code=")[1].split("&")[0]); tr = b"flicks-pair-v1\0" + lp(s.key.public) + lp(device.public) + lp(step["path"].encode())
    proof = hmac.new(hk(b"flicks pair v1" + s.key.public, code), tr, hashlib.sha256).digest()
    r = {"key": b64(device.public), "name": step["path"], "proof": b64(proof), "signature": b64(device.sign(b"flicks-pair-req-v1\0" + lp(tr) + proof))}
    if step.get("to"): r[step["to"]] = step["body"]
    b = json.dumps(r).encode(); return b"POST /pair/redeem HTTP/1.1\r\ncontent-length: %d\r\nconnection: close\r\n\r\n" % len(b) + b

def request(step):
    method, path, body, span = step.get("method", "GET"), fill(step["path"]), fill(step.get("body", "")).encode("latin1" if step.get("bytes") else "utf8"), step.get("range")
    auth = s.signed(who[step["who"]], method, path, body, (span or "").encode(), step.get("at", 0))
    if step.get("raw"): return fill(step["raw"]).replace("{auth}", auth).encode("latin1")
    lines = [f"{method} {path} HTTP/1.1", "host: x", "connection: close", "authorization: " + auth]
    if span is not None: lines.append("range: " + span)
    if body: lines.append(f"content-length: {len(body)}")
    return "\r\n".join(lines + ["", ""]).encode() + body

def do(what, **step):
    global last
    step = {"what": what, **step}; path = fill(step.get("path", ""))
    if what == "film":
        data = open(f"{films}/{step['body']}", "rb").read(); n = step.get("pad", 0); os.makedirs(os.path.dirname(path), exist_ok=True)
        for x in step.get("swap", []): a, b = map(bytes.fromhex, x.split(">")); assert len(a) == len(b) and data.count(a) == 1, x; data = data.replace(a, b)
        # Room that holds nothing: a box of MP4 or an element of Matroska.
        if n: data += (n.to_bytes(4, "big") + b"free" if step["body"].endswith("4") else b"\xec" + (n | 1 << 56).to_bytes(8, "big") + b"\0" * 8)  + b"\0" * (n - 8)
        open(path, "wb").write(data)
    elif what == "write": os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "w").write(step["body"])
    elif what == "move": os.rename(path, fill(step["to"]))
    elif what == "link": os.symlink(fill(step["to"]), path)
    elif what == "remove": os.remove(path)
    elif what == "token": kept["token"] = kept["url"].split("?")[1]
    elif what == "sql":
        import sqlite3
        c = sqlite3.connect(s.folder + "/flicks.db", timeout=10); c.execute(step["body"]); c.commit(); c.close()
    elif what == "files": step["answer"] = "\n".join(sorted(f"{re.sub('^[.]flicks-upload-.*', 'an upload', os.path.relpath(os.path.join(a, f), work + '/lib'))} {os.lstat(os.path.join(a, f)).st_size}" for a, _, c in os.walk(work + "/lib") for f in c))
    else:
        if what != "again": last = redeem(step) if what == "redeem" else fill(step["body"]).encode("latin1") if what == "raw" else request(step)
        time.sleep(3 if step.get("settle") else .11)
        raw = ANSWER[0] = s.raw(last); step["answer"] = shown(raw, re.search(r"/v\d+/|/a\d+/\d+\.m4s", path))
        for name in step.get("keep", []): kept[name.split(">")[-1]] = str(json.loads(parse(raw)[0][2])[name.split(">")[0]])
    steps.append(step); return step.get("answer", "")

def ask(path, method="GET", who="root", body="", **more): return do("ask", who=who, method=method, path=path, body=body if isinstance(body, str) else json.dumps(body, ensure_ascii=False), **more)

G = b"GET /info?probe=AAAAAAAAAAAAAAAAAAAAAA HTTP/1.1\r\nhost: x\r\n"; C = b"connection: close\r\n\r\n"

raws={
 'info':G+C,'two':G+b'\r\n'+G+C,'old':b'GET /info HTTP/1.0\r\n\r\n','old keep':b'GET /info HTTP/1.0\r\nconnection: keep-alive\r\n\r\nGET /info HTTP/1.0\r\n\r\n',
 'short probe':b'GET /info?probe=AAAA HTTP/1.1\r\n'+C,'no probe':b'GET /info HTTP/1.1\r\n'+C,'second':b'GET /info?x=1&probe=AAAAAAAAAAAAAAAAAAAAAA HTTP/1.1\r\n'+C,'two probes':b'GET /info?probe=A&probe=AAAAAAAAAAAAAAAAAAAAAA HTTP/1.1\r\n'+C,
 'head':b'HEAD /info?probe=AAAAAAAAAAAAAAAAAAAAAA HTTP/1.1\r\n'+C,'options':b'OPTIONS /x HTTP/1.1\r\n'+C,'options *':b'OPTIONS * HTTP/1.1\r\n'+C,
 'none':b'GET /nothing HTTP/1.1\r\n'+C,'post':b'POST /pair/redeem HTTP/1.1\r\ncontent-length: 2\r\nconnection: close\r\n\r\n{}',
 'junk':b'hello\r\n\r\n','h2':b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n','v':b'GET / HTTP/1.2\r\n\r\n','v9':b'GET /\r\n\r\n','lf':b'GET /info HTTP/1.1\nconnection: close\n\n','blank first':b'\r\n\r\n'+b'GET /info HTTP/1.1\r\n'+C,
 'method':b'G(T / HTTP/1.1\r\n'+C,'space':b'GET  / HTTP/1.1\r\n'+C,'hname':b'GET /info HTTP/1.1\r\na b: c\r\n'+C,'hspace':b'GET /info HTTP/1.1\r\na : c\r\n'+C,'fold':b'GET /info HTTP/1.1\r\na: c\r\n d\r\n'+C,'nocolon':b'GET /info HTTP/1.1\r\nabc\r\n'+C,
 'ctl':b'GET /info HTTP/1.1\r\na: \x01\r\n'+C,'tab':b'GET /info HTTP/1.1\r\na:\tx\t\r\n'+C,'high':b'GET /info HTTP/1.1\r\na: \xff\xe9\r\n'+C,'empty':b'GET /info HTTP/1.1\r\na:\r\n'+C,
 '100 h':b'GET /info HTTP/1.1\r\n'+b'a: b\r\n'*99+C,'101 h':b'GET /info HTTP/1.1\r\n'+b'a: b\r\n'*100+C,
 'abs':b'GET http://a.b/info?probe=AAAAAAAAAAAAAAAAAAAAAA HTTP/1.1\r\n'+C,'abs bare':b'GET http://a.b HTTP/1.1\r\n'+C,'auth form':b'CONNECT a.b:1 HTTP/1.1\r\n'+C,'rel':b'GET info HTTP/1.1\r\n'+C,
 'cl bad':b'POST /x HTTP/1.1\r\ncontent-length: -1\r\n'+C,'cl plus':b'POST /x HTTP/1.1\r\ncontent-length: +1\r\n'+C,'cl two':b'POST /x HTTP/1.1\r\ncontent-length: 1\r\ncontent-length: 2\r\n'+C,'cl same':b'POST /x HTTP/1.1\r\ncontent-length: 1\r\ncontent-length: 1\r\n'+C+b'x','te cl':b'POST /x HTTP/1.1\r\ncontent-length: 1\r\ntransfer-encoding: chunked\r\n\r\n0\r\n\r\n'+G+C,'te gzip':b'POST /x HTTP/1.1\r\ntransfer-encoding: gzip\r\n'+C,'te both':b'POST /x HTTP/1.1\r\ntransfer-encoding: gzip, chunked\r\nconnection: close\r\n\r\n0\r\n\r\n','te old':b'POST /x HTTP/1.0\r\ntransfer-encoding: chunked\r\n\r\n0\r\n\r\n',
 'unread then next':b'POST /x HTTP/1.1\r\ncontent-length: 5\r\n\r\nhello'+G+C,'ka':b'GET /nothing HTTP/1.1\r\nconnection: Keep-Alive, x\r\n\r\n'+G+C,'close wins':b'GET /nothing HTTP/1.1\r\nconnection: close\r\nconnection: keep-alive\r\n\r\n'+G+C,
}
for c in b'\x00\x01 "#%<>[]\\^`{|}~\x7f\x80\xc3\xa9?&=+':
    raws['path %r'%bytes([c])]=b'GET /in'+bytes([c])+b'fo HTTP/1.1\r\n'+C; raws['query %r'%bytes([c])]=b'GET /info?a'+bytes([c])+b'b HTTP/1.1\r\n'+C
raws['utf8']='GET /é?é HTTP/1.1\r\n'.encode()+C
for v in raws.values(): do("raw", body=v.decode("latin1"))
for n in ("a.js", "b.wasm", "c.css", "d.json", "e.png", "f.svg", "g.txt", "sub/x.js", "noext"): do("write", path="{web}/" + n, body=f"<{n}>")
do("link", path="{web}/link.js", to="a.js")
for p in ["/", "/a.js", "/b.wasm", "/c.css", "/d.json", "/e.png", "/f.svg", "/g.txt", "/sub/x.js", "/sub", "/sub/", "/noext", "/link.js", "/.x", "/a..js", "/a%2ejs", "/../w/a.js", "/a.js?x", "/none.js"]: do("raw", body=f"GET {p} HTTP/1.1\r\nconnection: close\r\n\r\n")
do("raw", body="HEAD /a.js HTTP/1.1\r\nconnection: close\r\n\r\n"); ask("/a.js")

# ---- who asks
ask("/admin/status"); do("again"); ask("/nope"); ask("/admin/nope"); ask("/admin/status", who="cy")
for at in (-62, -58, 58, 62): ask("/admin/status", at=at)
ask("/admin/status", range="bytes=0-1")
A = "GET /admin/status HTTP/1.1\r\nauthorization: {auth}%s\r\nconnection: close\r\n\r\n"
for x in ["", "\r\nrange: a\r\nrange: b", "\r\nauthorization: {auth}", " x", "x", "\r\nrange: bytes=0-1"]: ask("/admin/status", raw=A % x)
for a, b in [("GET /admin/status", "GET /admin/folders"), ("GET ", "DELETE "), ("status HTTP", "status?x=1 HTTP"), ("{auth}", "Basic x"), ("{auth}", "Flicks"), ("authorization", "AUTHORIZATION"), ("connection: close", "content-length: 2\r\nconnection: close")]: ask("/admin/status", raw=A.replace("%s", "").replace(a, b) + ("{}" if "length" in b else ""))

# ---- users and folders
for x in [{"name": "ana", "admin": False}, {"name": "ana", "admin": True}, {"name": ""}, {"name": " x", "admin": True}, {"name": "é" * 32, "admin": True}, {"name": "é" * 33, "admin": True}, {"name": "bo"}, "{", "", {"name": "zed", "admin": 1}, {"name": "zed", "admin": True, "more": [1, {}]}, '{"name":"q","name":"r","admin":true}', ' {"name":"sp","admin":true} ', '{"name":"sp2","admin":true}x']: ask("/admin/users", "POST", body=x)
ask("/admin/users", "POST", body="\x07", bytes=True); ask("/admin/users", "PUT"); ask("/admin/users")
do("film", path="{lib}/Movies/Arrival (2016).mkv", body="a.mkv", pad=2000000)
do("film", path="{lib}/Show/Show.S01E02.mp4", body="b.mp4", pad=1200000)
do("film", path="{lib}/Show/Show.S01E03E04.mp4", body="c.mp4")
do("film", path="{lib}/home.mp4", body="c.mp4", pad=900000)
do("write", path="{lib}/broken.mkv", body="not a film"); do("write", path="{lib}/note.txt", body="x"); do("write", path="{lib}/.hidden.mkv", body="x")
do("link", path="{lib}/Show/linked.mp4", to="Show.S01E02.mp4")
for p in ["{lib}/Movies/Arrival (2016).mkv", "{lib}/none", "/", "/etc", "/usr/bin", "/System/Library", "relative", "", "{data}", "{data}/artwork", "/Users"]: ask("/admin/folders", "POST", body={"path": p})
ask("/admin/folders", "POST", body={"x": 1}); ask("/libraries"); ask("/items"); ask("/home", who="root"); ask("/admin/folders", "POST", body={"path": "{lib}"}); ask("/admin/folders", "POST", body={"path": "{lib}/"}); ask("/admin/folders")
for d in ["folders/99", "folders/x", "folders/+7", "folders/-1", "folders", "folders/", "users/1", "devices/5", "folders/2/3", "folders/9223372036854775808"]: ask("/admin/" + d, "DELETE")
ask("/admin/folders")

# ---- pairing
for x in [{"user": "", "admin": True}, {"user": "ana", "admin": True, "addrs": ["x"]}, {"user": "ana", "admin": True, "addrs": ["a:1"] * 17}, {"user": "ana"}]: ask("/admin/pair", "POST", body=x)
ask("/admin/pair", "POST", body={"user": "ana", "admin": False, "addrs": ["nas.ts.net:7686", "[::1]:5"]}, keep=["link"]); ask("/admin/status")
for who_, name, field, value in [("ana", "Mac", "proof", b64(b"\0" * 32)), ("ana", "Mac", "proof", b64(b"\0" * 31)), ("ana", "Mac", "name", "PC"), ("ana", " Mac", "", ""), ("ana", "Mac", "signature", b64(b"\1" * 64)), ("ana", "Mac", "key", b64(b"\2" * 33)), ("ana", "Mac", "", ""), ("ana", "Mac", "", ""), ("bo", "Mac", "", "")]: do("redeem", who=who_, path=name, to=field, body=value)
for b in ["zz\r\n", "1\nx\n0\n\n", "fffff\r\n", "1\r\nxy\r\n", "2;a=b\r\n{}\r\n0\r\nx: y\r\n\r\n"]: do("raw", body="POST /pair/redeem HTTP/1.1\r\ntransfer-encoding: chunked\r\nconnection: close\r\n\r\n" + b)
do("raw", body="POST /pair/redeem HTTP/1.1\r\nexpect: 100-continue\r\ncontent-length: 2\r\nconnection: close\r\n\r\n{}")
ask("/admin/pair", "POST", body={"user": "bo", "admin": False}, keep=["link"]); do("redeem", who="bo", path="TV", to="", body=""); ask("/admin/pair", "POST", body={"user": "ann", "admin": True}, keep=["link"]); do("redeem", who="cy", path="Phone", to="", body="")
ask("/admin/devices", who="cy"); ask("/admin/status", who="bo"); ask("/admin/users", who="bo"); ask("/nope", who="bo"); ask("/admin/status")

# ---- the library
ask("/items", who="ana", settle=True); do("sql", body="update library_files set added_at=id*10"); ids = [1, 2, 3, 4]
for p in ["/items", "/home", "/search?q=e", "/search?q=", "/search", "/search?q=ARR", "/search?q=a+r", "/search?q=%73how", "/search?q=%", "/search?q=%ff", "/search?q=2016", "/progress", "/libraries", "/items?limit=2", "/items?limit=0", "/items?limit=201", "/items?limit=x", "/items?offset=1", "/items?library=1", "/items?library=9", "/items?library=x", "/items?sort=title", "/items?sort=added", "/items?sort=x", "/items?media_type=tv", "/items?limit=1&limit=2", "/home?limit=1", "/home?library=1", "/items/1", "/items/0", "/items/99", "/items/x", "/items/+1", "/items/1/", "/play/1", "/play/2", "/play/3", "/play/4", "/play/99", "/files/99", "/artwork/x.jpg"]:
    for w in ("root", "ana"): ask(p, who=w)
ask("/items", "POST"); ask("/items/1", "DELETE")
for r in [None, "bytes=0-0", "bytes=7-", "bytes=0-99", "bytes=-5", "bytes=-0", "bytes=-9999999", "bytes=5-2", "bytes=1-2,4-5", "bytes= 1-2", "Bytes=1-2", "bytes=+1-2", "bytes=a-b", "", "bytes=-", "bytes=23110-99999", "bytes=23111-", "bytes=18446744073709551616-", "items=0-1"]: ask("/files/4", who="ana", **({} if r is None else {"range": r}))
ask("/files/4", "HEAD", who="ana"); ask("/files/4", "PUT", who="ana")
P = lambda position, played, at: {"position": position, "played": played, "updated_at": at}
for i, w, b in [(1, "ana", P(5000, False, 1700000000000)), (1, "ana", P(6000, False, 1600000000000)), (1, "ana", P(7000, False, 1700000000001)), (2, "ana", P(0, True, 1700000000005)), (3, "ana", P(900, False, 1700000000009)), (1, "bo", P(10**12, False, 5)), (1, "root", P(1, True, 1)), (99, "ana", P(1, True, 1)), (1, "ana", "{}"), (1, "ana", "[1,2]"), (1, "ana", P(-1, True, 1)), (1, "ana", P(1, True, -1)), (1, "ana", P(1, True, 99999999999999)), (1, "ana", P(1, 1, 1)), (1, "ana", P(1.0, True, 1))]: ask(f"/progress/{i}", "PUT", who=w, body=b)
for w in ("ana", "bo"):
    for p in ["/home", "/progress", "/items", "/progress/1", "/progress/4", "/items/1", "/play/3", "/progress?library=1"]: ask(p, who=w)
ask("/progress/1", "DELETE", who="ana"); ask("/progress/1", "POST", who="ana")
do("write", path="{data}/artwork/one.jpg", body="a picture"); do("write", path="{data}/artwork/one.txt", body="x"); do("write", path="{data}/secret.jpg", body="x")
for p in ["one.jpg", "one.txt", "../secret.jpg", "%6fne.jpg", "none.jpg", "", ".jpg"]: ask("/artwork/" + p, who="ana"); do("raw", body=f"GET /artwork/{p} HTTP/1.1\r\nconnection: close\r\n\r\n")

# ---- streams
for i in ids:
    tracks = re.findall(r'^(?:.*URI=")?([av]?\d+)\.m3u8', ask(f"/hls/{i}/master.m3u8", who="ana"), re.M)
    for t in dict.fromkeys(tracks + ["0", "1", "a1", "v480"]):
        n = ask(f"/hls/{i}/{t}.m3u8", who="ana").count("#EXTINF"); ask(f"/hls/{i}/{t}/init.mp4", who="ana")
        for k in range(n + 1): ask(f"/hls/{i}/{t}/{k}.m4s", who="ana")
for p in ["/hls/", "/hls/1", "/hls/1/", "/hls/x/master.m3u8", "/hls/999/master.m3u8", "/hls/0/a", "/hls/1/x.m3u8", "/hls/1/+0.m3u8", "/hls/1/00.m3u8", "/hls/1/a+1.m3u8", "/hls/1/v0720.m3u8", "/hls/1/v.m3u8", "/hls/1/.m3u8", "/hls/1/0/init.mp4/", "/hls/1/0/x", "/hls/1/0/.m4s", "/hls/1/0/+0.m4s", "/hls/1/0/-1.m4s", "/hls/1/9.m3u8", "/hls/1/a0.m3u8", "/hls/1/master.m3u8"]:
    for m in ("GET", "POST", "HEAD"): ask(p, m, who="ana")
    do("raw", body=f"GET {p} HTTP/1.1\r\nhost: x\r\nconnection: close\r\n\r\n")
ask("/hls/1/master.m3u8", who="ana", range="bytes=0-"); ask("/hls/1/token", "POST"); ask("/hls/999/token", "POST", who="ana"); ask("/hls/1/token", who="ana"); ask("/hls/2/token", "POST", who="bo", keep=["url"]); ask("/hls/1/token", "POST", who="ana", keep=["url"])
def un(url, method="GET", more=""): do("raw", body=f"{method} {url} HTTP/1.1\r\nhost: x\r\n{more}connection: close\r\n\r\n")
un("{url}"); un("{url}", "HEAD"); un("{url}", "POST"); un("{url}", more="authorization: x\r\n"); un("{url}&x=1"); un("{url}."); un("{url}A")
do("token")
for p in ["/hls/1/0.m3u8", "/hls/1/v480.m3u8", "/hls/1/0/init.mp4", "/hls/1/0/0.m4s", "/hls/1/0/9.m4s", "/hls/2/master.m3u8", "/hls/1/token", "/files/1", "/hls/1/x", "/items"]: un(p + "?{token}")
un("/hls/1/master.m3u8?"); un("/hls/1/master.m3u8?token="); un("/hls/1/master.m3u8?token=1.2.3.4")

# ---- edits
E = lambda i, x, **k: ask(f"/admin/items/{i}", "PATCH", body=x, **k)
for x in [{"title": "New"}, {"title": " "}, {"title": ""}, {"title": "é" * 5}, {"title": None}, {"title": 5}, {"title": " x "}, {"year": 1999}, {"year": None}, {"year": 65536}, {"year": -1}, {"year": 1.5}, {"media_type": "tv"}, {"media_type": "other"}, {"media_type": "Movie"}, {"season": 1}, {"season": 1, "episode": 3}, {"media_type": "tv", "season": 2, "episode": 4}, {"media_type": "movie"}, {"category": "kids"}, {"category": None}, {"category": ""}, {"tags": ["a", "b \"c\""]}, {"tags": []}, {"tags": [1]}, {"tags": "a"}, {"reset_override": False}, {"zzz": 1}, {}, {"tmdb_id": 5}, {"tmdb_id": 0}, {"tmdb_id": "1"}, {"tmdb_media": "x"}, {"tmdb_id": 5, "tmdb_media": "movie"}, {"title": "Mine", "year": 2001, "tags": ["z"]}, {"title": "a", "reset_override": True}, "", "{", "null", '{"title":"a","title":"b"}', '{"year":1e3}', '{"year":-0}', '{"title":"\\u00e9"}', '{"tags":null}', ' {"title":"z"} ', '{"title":"z"}x', '{"tmdb_id":null}', '{"tmdb_media":null}']: E(1, x); ask("/items/1")
E(99, {"title": "x"}); E("x", {"title": "x"}); E(1, {"title": "x"}, **{"range": "a"}); ask("/admin/items/1", "PATCH", who="ana", body={"title": "x"}); E(2, {"title": "Named", "season": 7}); E(1, {"reset_override": True}); ask("/items", settle=True)
for p in ["/admin/items/", "/admin/items/0", "/admin/items/1/2", "/admin/tmdb/search?q=a", "/admin/tmdb/search", "/admin/tmdb/x"]:
    for m in ("GET", "PATCH", "POST"): ask(p, m)
for q in ["?delete_file=maybe", "?", "?x", "?delete_file=false&x", "?delete_file=true&delete_file=true"]: ask("/admin/items/4" + q, "DELETE")
ask("/admin/items/4", "DELETE", who="ana"); ask("/admin/items/99", "DELETE"); ask("/items", settle=True); do("files")

# ---- uploads
B = lambda d, **k: ask("/admin/uploads", "POST", body=d, **k)
def begin(name, to="upload_id", **d):
    if not B({"folder_id": 1, "filename": name, "size": 10, **d}).startswith("200"): return False
    steps[-1]["keep"] = ["upload_id>" + to]; kept[to] = json.loads(parse(ANSWER[0])[0][2])["upload_id"]; return True
def up(method, rest="", body="", **k): return ask("/admin/uploads/{upload_id}" + rest, method, body=body, **k)
for name in ["a.mkv", "A.MKV", ".a.mkv", "a.txt", "a", "", "a..mkv", "a/b.mkv", "a\\b.mkv", "a:b.mkv", "con.mkv", "COM1.x.mkv", "com¹.mkv", "lpt0.mkv", "CONIN$.mkv", "a .mkv", "a.mkv ", "a.mkv.", "x" * 251 + ".mkv", "x" * 252 + ".mkv", "é" * 125 + ".mkv", "a\x7f.mkv", "a\x85.mkv", "a\u200b.mkv", "a.avi", "a.webm", "a.mov", "a.m4v", "a.ts", "nul .mkv", "a|.mkv", "..mkv"]:
    if begin(name): up("DELETE")
for d in [{"size": 0}, {"size": 200 * 2**30}, {"size": 200 * 2**30 + 1}, {"size": -1}, {"size": 1.0}, {"size": "1"}, {"folder_id": 9}, {"folder_id": None}, {"x": 1}, {"title": ""}, {"title": "T", "year": 1990, "media_type": "movie"}, {"title": "T", "season": None, "media_type": "tv"}, {"title": "T", "season": 7}, {"season": 12, "episode": 4}, {"media_type": "other"}, {"title": " ..a/b: c.. "}, {"title": ".."}, {"title": "con"}, {"title": "é" * 200, "media_type": "movie"}]:
    if begin("Some.Film.2001.S01E02.mkv", **d): up("DELETE")
B({"folder_id": 1, "filename": "a.mkv", "size": 10}, who="ana"); begin("a.mkv")
for r, b in [("?offset=0", ""), ("?offset=1", "x"), ("?offset=0", "x" * 11), ("?offset=0", "abcd"), ("?offset=0", "abcd"), ("?offset=+4", "ef"), ("?offset=x", "e"), ("", "e"), ("?offset=-1", "e"), ("?offset=6&x", "e"), ("?offset=99999999999999999999", "e")]: up("PUT", r, b)
up("PUT", "?offset=6", "1", who="bo"); up("POST", "/finish"); up("POST", "/x"); up("GET"); up("PUT", "?offset=6", "1234"); up("POST", "/finish"); do("files"); up("DELETE"); up("DELETE"); up("PUT", "?offset=0", "x")
ask("/admin/uploads/x?offset=0", "PUT", body="x"); ask("/admin/uploads/?offset=0", "PUT", body="x"); ask("/admin/uploads")
ids = []
for i in range(9):
    if begin("a.mkv", f"up{i}"): ids.append(i)
for i in ids: ask(f"/admin/uploads/{{up{i}}}", "DELETE")
data = open(films + "/c.mp4", "rb").read().decode("latin1")
def send(name, **d):
    if not begin(name, size=len(data), **d): return
    for at in range(0, len(data), 12000): up("PUT", f"?offset={at}", data[at:at + 12000], bytes=True); steps[-1].update(body=f"{{c.mp4}}{at}")
    up("POST", "/finish")
send("Dune.2021.mp4"); send("Dune.2021.mp4"); send("Dune.2021.mp4", title="Other", tags=["a"], category="k"); send("Show.S03E01.mp4"); send("Show.S03E02E03.mp4", title="My Show", season=4); send("beach.mp4", media_type="other")
do("files"); ask("/items", settle=True); ask("/items/7"); ask("/admin/items/7?delete_file=true", "DELETE"); ask("/admin/items/7?delete_file=true", "DELETE"); do("files")

# ---- what goes
do("remove", path="{lib}/Show/Show.S01E03E04.mp4"); ask("/files/4", who="ana", settle=True); ask("/play/4", who="ana", settle=True); ask("/hls/4/0/0.m4s", who="ana", settle=True); ask("/hls/4/0.m3u8", who="ana", settle=True)
do("move", path="{lib}/Show/Show.S01E02.mp4", to="{lib}/real.bin"); do("link", path="{lib}/Show/Show.S01E02.mp4", to="../real.bin"); ask("/files/3", who="ana", settle=True); ask("/hls/3/0/0.m4s", who="ana", settle=True); ask("/items", settle=True)
ask("/admin/devices/1", "DELETE"); ask("/items", who="ana"); un("{url}"); ask("/admin/folders/1", "DELETE"); ask("/items", settle=True); ask("/items/1"); ask("/admin/status"); ask("/home", who="bo")

# ---- films with odd heads, and sound that ends where a part does
M, T, P, R = "55b181%02x", "55ba81%02x", "55bb81%02x", "55b981%02x"
odd = [("d.mkv", []), *[("d.mkv", [f"{x % 1}>{x % n}"]) for x, ns in ((M, (2, 9)), (T, (2, 16, 18)), (P, (2, 9)), (R, (0, 2, 3))) for n in ns], ("e.mkv", []), ("e.mp4", []),
    ("e.mp4", ["7061737000000004>7061737000000000"]), ("e.mp4", ["706173700000000400000003>706173700000000400000000"]), ("e.mp4", ["000040000001400055c4>000000000001400055c4"]),
    ("e.mp4", ["000000010000000a00002000>000000010000000a00000000"]), ("e.mp4", ["000000010000009d00000600>000000010000009d00000000"])]
for i, (name, swap) in enumerate(odd): do("film", path="{lib}/odd/%02d.%s" % (i, name[2:]), body=name, swap=swap, **({"pad": 1500000} if any(x.startswith("70617370") for x in swap) else {}))
ask("/admin/folders", "POST", body={"path": "{lib}/odd"}); ask("/items", settle=True)
for i in [x["item"]["id"] for x in json.loads(ANSWER[0].split(b"\r\n\r\n", 1)[1])]:
    for t in re.findall(r'^(?:.*URI=")?(\d+)\.m3u8', ask(f"/hls/{i}/master.m3u8"), re.M):
        n = ask(f"/hls/{i}/{t}.m3u8").count("#EXTINF"); ask(f"/hls/{i}/{t}/init.mp4")
        for k in range(n): ask(f"/hls/{i}/{t}/{k}.m4s")
# ---- pictures
for n in ("w342-a.jpg", "w780-B9.jpg", "w1280-c.jpg", "logo-w500-d.png", "w500-e.jpg", "w342-a-b.jpg"): do("write", path="{data}/artwork/" + n, body=f"a picture, {n}"); ask("/artwork/" + n)
# ---- odd addresses
for x in ("a+b://x/info", "a-b.c://x/info", "+://x/info", "a_b://x/info", "://x/info"): do("raw", body=f"GET {x} HTTP/1.1\r\nconnection: close\r\n\r\n")

s.stop()
for name in ("a.mkv", "b.mp4", "c.mp4", "d.mkv", "e.mkv", "e.mp4"): print(json.dumps({"what": "data", "path": name, "body": base64.b64encode(open(f"{films}/{name}", "rb").read()).decode()}))
for x in steps: print(json.dumps({k: v for k, v in x.items() if v not in ("", [], None) or k in ("answer", "range") and v is not None}, ensure_ascii=False))
print(len(steps), "steps", file=sys.stderr)
