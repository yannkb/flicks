#!/usr/bin/env python3
"""Records for `compare.client` and its Rust half: `answers.py text SEED N OUT` for texts, catalogs and messages,
`answers.py http SEED N OUT` for whole answers of a server, good and damaged, `answers.py large N OUT` to time merging."""
import base64, json, random, struct, sys

r = random.Random()
P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b


def b64(d):
    return base64.urlsafe_b64encode(d).rstrip(b"=").decode()


# Without what is known to differ (see README.md): a capital sigma at the end of a word, half a surrogate pair in JSON, and
# keys that start with 5.
def key_bytes(n):
    d = r.randbytes(n)
    return b"\6" + d[1:] if d[:1] == b"\5" else d


def point():
    while True:
        x = r.randrange(P)
        y2 = (x**3 - 3 * x + B) % P
        y = pow(y2, (P + 1) // 4, P)
        if y * y % P == y2:
            return bytes([2 + (y & 1)]) + x.to_bytes(32, "big")


def damage(d):
    d = bytearray(d)
    for _ in range(r.choice([1, 1, 1, 2, 5])):
        at = r.randrange(len(d) + 1)
        how = r.randrange(5)
        if how == 0 and d:
            d[at % len(d)] = r.randrange(256)
        elif how == 1:
            del d[at:at + r.choice([1, 1, 2, 9])]
        elif how == 2:
            d[at:at] = r.choice([b"\r", b"\n", b" ", b"\0", b":", b"\t", b"\x7f", b"\xff", b",", b"0", b"9", b"\r\n"])
        elif how == 3:
            d[at:at] = d[at:at + r.randrange(40)]
        else:
            del d[at:]
    return bytes(d)


CHARS = "abcXYZ019 -_.:/&=#?'\"\\[]%\t\n\0\x7f\x85\u00a0\u2003\u3000éİıßσςǅǆﬁ日本語١²Ⅷ\U0001d400\U0001f600\u0307"


def word(n):
    return "".join(r.choice(CHARS) for _ in range(r.randrange(n)))


def name():
    return r.choice([word(8), word(80), " a", "a ", "a", "é" * r.randrange(30, 35), "x" * r.randrange(60, 68), "Yann's Mac"])


def host():
    return r.choice(["127.0.0.1", "[::1]", "[fe80::1]", "[::ffff:1.2.3.4]", "::1", "[]", "[", "", "a.example", "[a]", "[1.2.3.4]",
                     "[fe80::1%en0]", "[::1", "x" * r.randrange(245, 256), "1.2.3", word(12), "[" + word(10) + "]", "[1:2:3:4:5:6:7:8]", "[1::2::3]", "[01234::]"])


def addr():
    port = r.choice(["80", "443", "0", "65535", "65536", "+80", "-1", "", "00080", " 80", "99999999999999999999", "8_0", word(4), str(r.randrange(70000))])
    return r.choice([host() + ":" + port, host() + ":" + port, host(), port, "", word(20)])


def link():
    key = b64(r.choice([point(), point(), point(), key_bytes(33), key_bytes(r.randrange(40)), bytes(33)]))
    code = b64(r.randbytes(r.choice([16, 16, 16, 16, 15, 17, 0])))
    parts = ["key=" + key, "code=" + code] + ["addr=" + r.choice([addr(), "10.0.0.1:80", "[::1]:9"]) for _ in range(r.choice([0, 1, 1, 1, 2, 3, 70]))]
    if r.random() < .3:
        r.shuffle(parts)
    if r.random() < .3:
        parts.insert(r.randrange(len(parts) + 1), r.choice(["", "x=1", "x", "addr", "key=", "code=", "=", "addr=a=b:80", parts[0], parts[1]]))
    out = r.choice(["flicks://pair?"] * 9 + ["Flicks://pair?", "flicks://pair", ""]) + "&".join(parts)
    return damage(out.encode()).decode("utf-8", "replace") if r.random() < .2 else out


TITLES = ["Arrival", "Vision Quest", "VisionQuest", "vision-quest", "İstanbul", "istanbul", "ΟΔΟ", "Οδος", "日本", "!!", "", "Dune", "DUNE", "dune 2", "²", "É", "é"]


def maybe(x, p=.5):
    return x if r.random() < p else None


def progress(now):
    return maybe({"position": r.randrange(10), "played": r.random() < .5, "updated_at": r.choice([r.randrange(5), now + r.choice([10**9, -10**6]), 2**63 - 1, -5])})


def item():
    i = {"id": r.randrange(1, 9), "title": r.choice(TITLES + [word(6)]), "year": maybe(r.choice([2020, 2021])), "season": maybe(r.randrange(2), .3), "episode": maybe(r.randrange(3), .3),
         "tmdb_id": maybe(r.randrange(4)), "tmdb_media": maybe(r.choice(["movie", "tv"])), "added_at": r.randrange(100), "size": r.choice([5, 6, 2**64 - 1]), "oshash": "0123",
         "container": r.choice(["mkv", "mp4"]), "width": maybe(r.choice([1920, 1280, 2**32 - 1])), "height": maybe(r.choice([1080, 720, 2**32 - 1])), "overview": maybe(word(30), .2)}
    for k, v in [("category", "x"), ("tags", ["a", "b\n"]), ("manual_override", True), ("media_type", "film"), ("folder_id", 3), ("episode_end", 4), ("edition", "Cut"), ("poster", "p.jpg"),
                 ("backdrop", "b"), ("still", "s"), ("logo", "l"), ("episode_title", "e"), ("episode_overview", "o"), ("duration_ms", 2**63), ("video_codec", "h264"), ("hdr", "hlg"), ("unknown", {"a": [1, 2.5]})]:
        if r.random() < .3:
            i[k] = v
    drop = [k for k in i if i[k] is None and r.random() < .5]
    for k in drop:
        del i[k]
    return i


def catalogs(n, now=1_700_000_000_000):
    keys = r.sample("abcdef", r.randrange(1, 5))
    return {"servers": [{"key": k, "name": k.upper(), "addrs": ["x:1"], "user": "u", "admin": False} for k in keys],
            "catalogs": {k: [{"item": item(), "progress": progress(now * 2)} for _ in range(r.randrange(n))] for k in keys + ["z"] if r.random() < .9},
            "latencies": {k: r.randrange(3) for k in keys if r.random() < .7}}


def entries():
    text = json.dumps([{"item": item(), "progress": progress(10**12)} for _ in range(r.randrange(4))], ensure_ascii=r.random() < .5, indent=maybe(1))
    if r.random() < .5:
        old = r.choice(["1", '"id"', "true", "null", "{", "}", "2020", '"size"', ",", "[", '"mkv"'])
        text = text.replace(old, r.choice(["1.0", "1e2", "-1", "70000", "null", '"x"', "18446744073709551616", "[]", "{}", "tru", "01", '"\\u12"', '"\\ud83d\\ude00"', "", " "]), 1)
    return text


def texts(n):
    for _ in range(n):
        yield 0, name().encode()
        yield 1, addr().encode()
        yield 2, link().encode()
        label = lambda: r.choice(["a", "1", "a-b", "-a", "a-", "a_b", "_", "é", "", "a b", "x" * r.choice([62, 63, 64]), "x1", "1x", "A", "0"])
        yield 10, r.choice([".".join(label() for _ in range(r.randrange(1, 5))) + r.choice(["", "", "", "."]), ".".join(["x" * 49] * 5) + "x" * r.randrange(2, 7) + r.choice(["", "."]), host()]).encode()
        t = b64(r.randbytes(r.choice([0, 1, 2, 3, 16, 33, 62, 63, 64, 65, 66])))
        yield 3, r.choice([t, t + "=", t[:-1], t + "A", t[:-1] + r.choice("ABCDwxyz-_+/ é")]).encode()
        yield 4, entries().encode()
        yield 5, json.dumps(catalogs(r.choice([4, 9, 30]))).encode()
        yield 6, r.choice([r.randbytes(32), bytes(32), b"\xff" * 32, r.randbytes(31), bytes(31) + b"\1"])
        p = point()
        yield 7, r.choice([p, key_bytes(33), p[:32], p + b"\0", b"\4" + p[1:], b"\0", b"", b"\2" + b"\xff" * 32])
        f = [r.choice([p, r.randbytes(r.randrange(40))]), word(9).encode(), word(30).encode(), word(9).encode(), r.randbytes(r.randrange(100)), struct.pack(">Q", r.randrange(2**64)), r.randbytes(16)]
        yield 9, b"".join(struct.pack(">I", len(x)) + x for x in f)


def chunked(body):
    out, at = b"", 0
    while at < len(body):
        n = r.randrange(1, 2000)
        part = body[at:at + n]
        size = r.choice(["%x", "%X", "0%x", "%x ", "%x;a=b", "%x;a=\"b;\"", "%x\t"]) % len(part)
        out += size.encode() + b"\r\n" + part + b"\r\n"
        at += n
    return out + r.choice([b"0", b"0", b"000", b"0;x"]) + b"\r\n" + r.choice([b"", b"", b"a: b\r\n", b"a: b\r\nc: d\r\n", b"a: " + b"x" * 17000 + b"\r\n"]) + b"\r\n"


def field():
    if r.random() < .9:
        return r.choice([b"server: x", b"Date: today", b"x:y", b"x: \t y \t", b"x:", b"x: \xff\x80", b"connection: close"])
    return r.choice([b"server: x", b"Date: today", b"x:y", b"x: \t y \t", b"x:", b"x : y", b"x: \xff\x80", b" folded", b"x", b": y", b"content-type: application/json", b"Connection: keep-alive",
                     b"connection: close", b"x: " + b"y" * r.choice([10, 9000]), b"!#$%&'*+-.^_`|~: 1", b"a b: c", b"a\"b: c", b"x: a\x01b", b"x: a\x7f"])


def answer():
    body = bytes(r.randbytes(r.choice([0, 1, 5, 700, 3000, 70000])))
    status = r.choice([200] * 30 + [206, 201, 204, 304, 404, 503, 100, 101, 199, 299, 600, 999, 99, 1000, 0])
    first = r.choice([b"HTTP/1.1"] * 30 + [b"HTTP/1.0", b"HTTP/2.0", b"http/1.1", b"HTTP/1.2"]) + b" %d" % status + r.choice([b" OK", b" OK", b" OK", b"", b" ", b" \xe9", b"  x", b" a\tb"])
    fields = [field() for _ in range(r.choice([0, 1, 1, 2, 3, 20]) if r.random() < .97 else r.randrange(95, 105))]
    how = r.randrange(12)
    n = b"%d" % len(body)
    payload = body
    if how < 5:
        fields.append(r.choice([b"content-length: ", b"Content-Length:", b"CONTENT-LENGTH: \t"]) + n)
    elif how < 9:
        fields.append(r.choice([b"transfer-encoding: chunked", b"Transfer-Encoding: Chunked", b"transfer-encoding: gzip, chunked", b"transfer-encoding: chunked, gzip", b"transfer-encoding: gzip"]) if r.random() < .3 else b"transfer-encoding: chunked")
        payload = chunked(body)
        if r.random() < .1:
            fields.append(b"content-length: " + n)
    elif how == 9:
        fields.append(b"content-length: " + r.choice([n + b", " + n, b"+" + n, b"-1", b"", b"1x", b"99999999999999999999", b"16777217", b"16777216", b"0" + n, n + b" " + n, n + b"," + n + b"1"]))
        if r.random() < .5:
            fields.append(b"content-length: " + n)
    r.shuffle(fields)
    line = r.choice([b"\r\n"] * 6 + [b"\n"])
    before = r.choice([b""] * 30 + [b"\r\n", b"\n", b"HTTP/1.1 100 Continue\r\n\r\n", b"HTTP/1.1 103 Early Hints\r\nlink: x\r\n\r\n", b" "])
    out = before + line.join([first] + fields) + line + line + payload
    if r.random() < .1:
        out += r.randbytes(r.randrange(20))
    if r.random() < .35:
        cut = out.find(payload[:20]) + 60 if r.random() < .7 else len(out)
        out = damage(out[:cut]) + out[cut:]
    return bytes([r.choice([0, 0, 0, 1, 7, 200]) if len(out) < 5000 else r.choice([0, 0, 200]), r.random() < .2]) + out


def large(n):
    keys = "abc"
    words = ["Night", "River", "Stone", "Glass", "Winter", "Paper", "Iron", "Quiet", "Golden", "Last"]
    films = [(i, f"{r.choice(words)} {r.choice(words)} {i}", r.randrange(1950, 2027)) for i in range(n)]
    lists = {}
    for k in keys:
        lists[k] = [{"item": {"id": i + 1, "title": t, "year": y, "tmdb_id": i if k != "c" else None, "tmdb_media": "movie", "added_at": i, "size": 10**9 + i, "oshash": "0" * 16, "container": "mkv", "width": 1920, "height": 1080,
                              "overview": "x" * 300}, "progress": None} for i, t, y in films]
    return {"servers": [{"key": k, "name": k, "addrs": ["x:1"], "user": "u", "admin": False} for k in keys], "catalogs": lists, "latencies": {"a": 1, "b": 2}}


def main():
    what, out = sys.argv[1], sys.argv[-1]
    if what == "large":
        records = [b"\5" + json.dumps(large(int(sys.argv[2]))).encode()]
    else:
        r.seed(int(sys.argv[2]))
        n = int(sys.argv[3])
        records = [bytes([k]) + d for k, d in texts(n)] if what == "text" else [answer() for _ in range(n)]
    with open(out, "wb") as f:
        for d in records:
            f.write(struct.pack(">I", len(d)) + d)


main()
