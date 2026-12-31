#!/usr/bin/env python3
"""Records for `compare.subtitle` and its Rust half: `cues.py SEED N OUT [FILE...]`, with files in SRT or WebVTT. Gives each
as it is, damaged and in other encodings, made-up files, and texts as containers have them."""
import random, struct, sys

r = random.Random(int(sys.argv[1]))
n, out, files = int(sys.argv[2]), sys.argv[3], sys.argv[4:]
o = open(out, "wb")


def put(kind, d):
    o.write(struct.pack(">I", len(d) + 1) + bytes([kind]) + d)


def stamp():
    ms = r.choice([0, 1000, r.randrange(10_000), r.randrange(10_000_000)])
    h, m, s, f = ms // 3_600_000, ms // 60_000 % 60, ms // 1000 % 60, ms % 1000
    return r.choice([f"{h:02}:{m:02}:{s:02},{f:03}"] * 6 + [f"{m:02}:{s:02}.{f:03}", f"{h}:{m}:{s}.{f}", f"{h:06}:{m:02}:{s:02},{f:03}9", f"{h:07}:{m:02}:{s:02}", f"{m}:{s}", f"{h:02}:{m:02}:{s:02},", f"{m:02}:60,1", f"60:{s:02}", f"{s}", f"1:{h}:{m}:{s}", f"{h}:{m:03}:{s}", f" {m}:{s},{f}", f"{m}:{s},{f}x", f"+{m}:{s}", f"{m}:-{s}", f":{m}:{s}", ""])


PIECES = ["Hello", " ", "  ", "you", "<i>", "</i>", "<b>", "</b>", "<u>", "</u>", "<I>", "<i.x>", "<ib>", "</i x>", "<v Bob>", "<c.red>", "</c>", "<", ">", "< i>", "</>", "<>", "<00:01.000>",
          '<font color="#fff">', "<" + "x" * 127 + ">", "<" + "x" * 128 + ">", "<" + "x" * 129 + ">", "{\\an8}", "{\\" + "p" * 61 + "}", "{\\" + "p" * 62 + "}", "{an8}", "{", "}", "{\\", "&amp;", "&lt;", "&gt;", "&quot;",
          "&apos;", "&nbsp;", "&lrm;", "&rlm;", "&#65;", "&#x42;", "&#X1F600;", "&#+65;", "&#x+41;", "&#xd800;", "&#x110000;", "&#0;", "&#9;", "&#10;", "&#13;", "&#133;", "&#;", "&#x;", "&#-1;", "&#00000065;", "&#000000065;", "&#99999999;", "&#4294967361;",
          "&bogus;", "&", ";", "&AMP;", "é", "日本", "\U0001f600", "\u00a0", "\u3000", "\u2028", "\u0085", "\x0b", "\x0c", "\x1b", "\0", "\x7f", "\t", "-->", "->", "42", "7\u00a0", "NOTE", "'", "\\"]


def text():
    lines = ["".join(r.choice(PIECES) if r.random() < 0.6 else r.choice(["Hello", "you", " "]) for _ in range(r.choice([0, 1, 2, 3, 6, 12]))) for _ in range(r.choice([1, 1, 2, 3, 5, 20]))]
    if r.random() < 0.02:
        lines.append("long " * r.choice([1637, 1638, 1639, 2000]))
        lines.append("after")
    return lines


def made():
    lines = []
    vtt = r.random() < 0.5
    if vtt:
        lines += [r.choice(["WEBVTT"] * 6 + ["WEBVTT - x", "WEBVTTX", "WEBVTT\tx", "WEBVTT 00:01.000 --> 00:02.000", "WEBVTT\t1:2-->1:3", "webvtt", " WEBVTT", ""])] + r.choice([[""], [], ["X: y", ""]])
    for i in range(r.choice([0, 1, 2, 4, 8])):
        if r.random() < 0.15:
            lines += [r.choice(["NOTE", "NOTE x", "NOTES", "STYLE", "REGION\tx", "STYLES", "note"])] + text() + [""]
        if r.random() < 0.7:
            lines.append(r.choice([str(i + 1), str(i + 1), "name", " 7 ", "٣"]))
        a, b = stamp(), stamp()
        lines.append(a + r.choice([" --> "] * 6 + ["-->", " -->  ", " -- > ", "\t-->\u00a0", " --> --> "]) + b + r.choice(["", "", "", " align:start", " X1:1", "x", "\u3000y"]))
        lines += text()
        if r.random() < 0.8:
            lines += [r.choice(["", "", "", " ", "\t", "\u00a0", "\0"])]
    end = r.choice(["\n", "\n", "\r\n", "\r"])
    return (1 if vtt else 0), end.join(lines)


def encoded(s):
    how = r.randrange(10)
    if how == 0:
        return b"\xff\xfe" + s.encode("utf-16-le")
    if how == 1:
        return b"\xfe\xff" + s.encode("utf-16-be")
    if how == 2:
        return b"\xef\xbb\xbf" + s.encode()
    return s.encode()


def damage(d):
    d = bytearray(d)
    for _ in range(r.choice([1, 1, 3, 9])):
        at = r.randrange(len(d) + 1)
        how = r.randrange(6)
        if how == 0 and d:
            d[at % len(d)] ^= 1 << r.randrange(8)
        elif how == 1:
            del d[at:at + r.choice([1, 1, 2, 9])]
        elif how == 2:
            d[at:at] = r.choice([b"\n", b"\r", b" ", b"<", b">", b"&", b";", b"{", b"}", b"\xff", b"\xe2\x80", b"\xf0\x9f", b"\xd8\x00", b"0", b":", b"-->", b"\0"])
        elif how == 3:
            d[at:at] = d[at:at + r.randrange(40)]
        elif how == 4 and r.random() < 0.3:
            del d[at:]
    return bytes(d)


for f in files:
    d = open(f, "rb").read()
    kind = 1 if d.lstrip(b"\xef\xbb\xbf").startswith(b"WEBVTT") else 0
    put(kind, d)
    put(kind, damage(d))
    s = d.decode("utf-8", "replace")
    put(kind, b"\xff\xfe" + s.encode("utf-16-le"))
    put(1, b"WEBVTT\n\n" + d)
for _ in range(n):
    kind, s = made()
    d = encoded(s)
    put(kind, d)
    put(kind, damage(d))
    d = r.choice(["\n", "\r\n", "\r"]).join(text()).encode()
    if r.random() < 0.3:
        d = damage(d)
    put(2, bytes([r.choice([0, 0, 0, 5]), r.choice([9, 9, 9, 5, 0])]) + d)
