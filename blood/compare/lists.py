#!/usr/bin/env python3
"""lists.py cases RUST FILE: adds lists and networks to `../player/answers.txt`, with the answers of Rust.
lists.py DIR RUST BLOOD N SEED: playlists of a server, as `streams.py make` keeps them in DIR, changed by chance, and
made-up networks for the choice of a size. Both halves of `player` have to say the same."""
import base64, glob, os, random, re, subprocess, sys, tempfile

def change(r, b):
    for _ in range(r.choice((0, 1, 1, 1, 2, 4))):
        ls = b.split(b"\n"); i = r.randrange(len(ls)); k = r.randrange(12)
        if k == 0: ls.pop(i)
        elif k == 1: ls.insert(i, r.choice(ls))
        elif k == 2: ls.insert(i, r.choice((b"", b"# word", b"#", b"#EXT", b"#EXT-X-VERSION:7", b"#EXT-X-VERSION:6", b"#EXT-X-KEY:METHOD=NONE", b"#EXT-X-DISCONTINUITY", b"\t", b"x", b"\xff", "é".encode(), b"#\x7f", "#\u0085".encode(), b"#" + b"y" * r.choice((2046, 2047, 2048)), b"#EXT-X-ENDLIST")))
        elif k == 3: ls[i] = re.sub(rb"\d+", lambda m: r.choice((m[0], m[0], b"0", b"+" + m[0], b"-" + m[0], b"++1", b"+", b"99999999999999999999", b"0" + m[0], b"%d" % r.randrange(1 << r.randrange(1, 40)))), ls[i])
        elif k == 4: ls[i] = re.sub(rb"[,=\"]", lambda m: r.choice((m[0], m[0], m[0], b",,", b"", b"=", b" ,", b'"')), ls[i])
        elif k == 5 and b"RESOLUTION" in ls[i]: ls[i] = re.sub(rb"RESOLUTION=\d+x\d+", r.choice((b"RESOLUTION=1x1", b"RESOLUTION=0x1", b"RESOLUTION=1x0", b"RESOLUTION=0x0", b"RESOLUTION=1x65535")), ls[i])
        elif k == 5: ls[i] = ls[i].replace(r.choice((b"EXTINF:", b"DURATION:", b"US-", b"WIDTH=")), b"", 1)
        elif k == 6: j = r.randrange(len(ls)); ls[i], ls[j] = ls[j], ls[i]
        elif k == 7 and b:
            x = bytearray(b); x[r.randrange(len(x))] ^= 1 << r.randrange(8); b = bytes(x); continue
        elif k == 8: b = b[: r.randrange(len(b) + 1)]; continue
        elif k == 9: b = b.replace(b"\n", b"\r\n") if r.random() < 0.5 else b + r.choice((b"\r", b"\n\n", b"x", b"\n#EXT-X-ENDLIST\n")); continue
        elif k == 10: ls[i] = re.sub(rb"[\d.]+,$", lambda m: r.choice((b"4,", b"4.,", b".5,", b".,", b"3.9994,", b"3.9996,", b"32,", b"32.0001,", b"0.0005,", b"0.001,", b"1e1,", b"nan,", b"4.0.0,", b"00004.000,", b"4.0000000000000000000000000000001,", b"4", b",", b"5,5,")), ls[i])
        else:
            a = re.split(rb",(?=[A-Z])", ls[i]); a.insert(r.randrange(len(a) + 1), r.choice(a) if r.random() < 0.3 else r.choice((b"A=1", b'B="x,y"', b"c=1", b"D", b'E="', b"=3", b"F-G=", b'AUDIO="other"', b'AUDIO="stereo"', b"RESOLUTION=854x480", b"RESOLUTION=0x5", b"RESOLUTION=65536x1", b"RESOLUTION=65535x1", b"AVERAGE-BANDWIDTH=0", b"AVERAGE-BANDWIDTH=10000000000", b"AVERAGE-BANDWIDTH=10000000001", b"AVERAGE-BANDWIDTH=1", b",".join(b"%c=1" % (65 + i) for i in range(r.randrange(17, 25)))))); r.random() < 0.5 and r.shuffle(a); ls[i] = b",".join(a)
        b = b"\n".join(ls)
    return b

def made(r):
    """Some with many sizes or tracks."""
    out = [b"#EXTM3U"]; sound = r.random() < 0.7
    for i in range(r.choice((0, 1, 2, 33)) if sound else 0): out.append(b'#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="%s",NAME="N%d",DEFAULT=%s,LANGUAGE="x",URI="%s%d.m3u8"' % (r.choice((b"stereo", b"stereo", b"stereo", b"audio")), i, r.choice((b"YES", b"NO")), r.choice((b"a", b"a", b"a", b"")), i))
    for n in r.sample(["v480", "v720", "v1080", "0", "12", "4294967295", "4294967296", "00"], r.randrange(1, 5)):
        out.append(b"#EXT-X-STREAM-INF:BANDWIDTH=%d,RESOLUTION=%dx%d%s" % (r.choice((1000, 2000, 3000)), r.randrange(1, 900), r.randrange(1, 900), b',AUDIO="stereo"' if sound else b"")); out.append(n.encode() + b".m3u8")
    return b"\n".join(out)

def networks(r, n):
    out, base = "", [1392000, 3192000, 8192000, 11000000]
    for _ in range(n):
        k = r.random()
        if k < 0.1: out += "new\n"
        # Just enough for a size, or nearly.
        elif k < 0.3: out += f"saw {1 << 24} {round((1 << 27) / (r.choice(base) / 0.7 * r.choice((0.99, 1, 1.01, 1.2))) * 1e9)}\n"
        elif k < 0.5: out += f"saw {r.choice((16383, 16384, r.randrange(1 << r.randrange(1, 27))))} {r.choice((0, 999999, 10**6, r.randrange(1, 10**r.randrange(1, 11))))}\n"
        else: out += f"choose {r.choice((0, 5.999, 6, 9.999, 10, round(r.uniform(0, 30), 3)))} {' '.join(map(str, base[: r.randrange(1, 5)]))}\n"
    return out

MASTER = b"""#EXTM3U
#EXT-X-VERSION:7
#EXT-X-SESSION-DATA:DATA-ID="org.flicks.presentation-delay-us",VALUE="83333"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Audio 1",DEFAULT=YES,LANGUAGE="und",URI="1.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="stereo",NAME="Audio, 1",DEFAULT=YES,LANGUAGE="und",URI="a1.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="stereo",NAME="Audio 2",DEFAULT=NO,LANGUAGE="fra",URI="a2.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=12538514,AVERAGE-BANDWIDTH=6269257,RESOLUTION=1920x1080,AUDIO="audio"
0.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=4022000,AVERAGE-BANDWIDTH=3192000,CODECS="avc1.64002a,mp4a.40.2",RESOLUTION=1280x720,AUDIO="stereo"
v720.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1772000,RESOLUTION=854x480,AUDIO="stereo"
v480.m3u8
"""
PARTS = b"""#EXTM3U
#EXT-X-VERSION:7
#EXT-X-TARGETDURATION:5
#EXT-X-PLAYLIST-TYPE:VOD
#EXT-X-MEDIA-SEQUENCE:0
#EXT-X-MAP:URI="v480/init.mp4"
#EXTINF:4.000000,
v480/0.m4s
#EXTINF:4.504500,
v480/1.m4s
#EXTINF:1.250000,
v480/2.m4s
#EXT-X-ENDLIST
"""
ONE = PARTS[: PARTS.index(b"#EXTINF:4.504500")] + b"#EXT-X-ENDLIST\n"

def edges():
    """Lists and networks at the limits of each rule."""
    size, rate = b"RESOLUTION=854x480", b"BANDWIDTH=1772000"
    for x in (b"0x480", b"854x0", b"1x480", b"854x1", b"1x1", b"65535x65535", b"65536x480"): yield "master", MASTER.replace(size, b"RESOLUTION=" + x)
    for x in (b"0", b"1", b"10000000000", b"10000000001"): yield "master", MASTER.replace(rate, b"BANDWIDTH=" + x)
    for n in (20, 21, 22): yield "master", MASTER.replace(rate, rate + b"".join(b",%s=1" % (b"Q" * (i + 1)) for i in range(n)))
    for x in (b"0.0005", b"0.001", b"0.0009999", b"32", b"32.001", b"33", b"1000"): yield "v480", PARTS.replace(b"1.250000", x)
    for x in (b"0", b"1", b"2", b"32", b"33"): yield "v480", PARTS.replace(b"DURATION:5", b"DURATION:" + x)
    for x in (b"3.9994", b"3.9995", b"3.9996"): yield "v480", PARTS.replace(b"4.504500", x)
    yield "v480", PARTS[: PARTS.index(b"#EXTINF:4.0")] + b"#EXT-X-ENDLIST\n"
    yield "v480", PARTS.replace(b"#EXT-X-ENDLIST\n", b"")

# 570,000 bytes in a second are just enough for the second size.
EDGES = """new
saw 570000 1000000000
choose 10 B
choose 10 B
choose 9.999 B
choose 6 B
choose 5.999 B
choose 10 B
choose 9.999 B
choose 10 B
choose 10 B
new
saw 569999 1000000000
choose 10 B
choose 10 B
new
saw 570000 1000000000
choose 10 B
choose 10 B
saw 16384 10000000000
choose 12 B
saw 1000000 1000000000
choose 12 B
choose 12 B
new
saw 570000 1000000000
saw 16383 10000000000
choose 12 B
choose 12 B
new
choose 12 B
choose 12 B
""".replace("B\n", "1392000 3192000 8192000 11000000\n")

def cases(rust, out):
    text = open(out).read(); text = text[: text.index("\nlist ") + 1] if "\nlist " in text else text; r = random.Random(7); good = 0
    with tempfile.TemporaryDirectory() as t:
        ask = lambda *a: subprocess.run([rust, *a], capture_output=True, check=True).stdout.decode()
        for i in range(260):
            name, b = r.choice((("master", MASTER), ("master", MASTER), ("v480", PARTS), ("v480", ONE))); b = b if i < 6 else change(r, made(r) if name == "master" and r.random() < 0.2 else b)
            open(t + "/l", "wb").write(b); said = ask("playlist", name, t + "/l").rstrip("\n"); good += "invalid" not in said
            text += f"list {name} {base64.b64encode(b).decode()}\n= {said}\n"
        for name, b in edges():
            open(t + "/l", "wb").write(b); text += f"list {name} {base64.b64encode(b).decode()}\n= {ask('playlist', name, t + '/l').rstrip(chr(10))}\n"
        x = networks(r, 300) + EDGES; open(t + "/r", "w").write(x); text += "".join(f"net {a}\n= {b}\n" for a, b in zip(x.splitlines(), ask("rates", t + "/r").splitlines()))
    open(out, "w").write(text); print(good, "good")

def main():
    if sys.argv[1] == "cases": return cases(sys.argv[2], sys.argv[3])
    d, rust, blood, n, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]); r = random.Random(seed)
    lists = [(os.path.basename(p)[:-5], open(p, "rb").read()) for p in sorted(glob.glob(d + "/[0-9]*/*.m3u8"))]; bad = good = 0
    with tempfile.TemporaryDirectory() as t:
        ask = lambda *a: [subprocess.run([p, *a], capture_output=True, check=True).stdout.decode().split("\n") for p in (rust, blood)]
        for _ in range(n // 200):
            name, b = r.choice(lists) if r.random() < 0.5 else r.choice([x for x in lists if x[0] == "master"]); paths = []
            for i in range(200): paths.append(f"{t}/{i}"); open(paths[-1], "wb").write(change(r, made(r) if name == "master" and r.random() < 0.3 else b))
            for p, x, y in zip(paths, *ask("playlist", name, *paths)):
                good += "invalid" not in x
                if x != y: bad += 1; print(f"DIFF {name}\n  R {x[:300]}\n  B {y[:300]}"); os.rename(p, f"/tmp/list{bad}") if bad < 3 else None
        open(t + "/r", "w").write(networks(r, n))
        x, y = ask("rates", t + "/r"); bad += x != y; print("rates", len(x), "different" if x != y else "same")
    print(f"{n} lists, {good} good, {bad} different")
main()
