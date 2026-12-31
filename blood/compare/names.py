#!/usr/bin/env python3
"""Records for `compare.metadata` and its Rust half: `names.py SEED N OUT [FILE...]`, with files of paths, one per line or
before the first tab. Gives every path as it is and damaged, made-up names, answers of TMDB and paths of pictures."""
import json, random, struct, sys

seed, n, out, files = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:]
r = random.Random(seed)
records = []


def put(kind, d):
    records.append(bytes([kind]) + d)


WORDS = """The Dune Heat Part Two 1917 2001 1984 2012 2036 1899 Blade Runner É Shōgun Amélie İstanbul ǅ STRASSE ß Œuvre æon 日本 5 12 100 1000 &
- – — S01 s1 S01E02 s01e02e03 S01E02-E04 S1E1-3 S1E1- S01E S001E001 S0001 S01E0001 1x05 10x12 100x1 1x 1x005 e05 ep05 E1 EP005 05 05v2 5v 5v12 Season season Episode EP ep 1 2
Specials special 1080p 720p 2160P 1080i 480 4k UHD BluRay blu-ray WEB web DL dl Rip DLRip WEB-DL h H 264 265 264-GRP x264 x265-GRP H.264 HEVC AV1 VP9 DDP5 DD5.1 AAC2.0 AC3 CD1 Disc2 disk disc EAC35
Extended Edition Extended Cut Director's Cut Directors’ Final IMAX Unrated Theatrical Remastered Special Edition Ultimate Collector's Criterion {edition-IMAX} {edition- } {Edition-Director's Cut} {edition-
(2010) [2010] {2010} (1999) (2035) (2036) [Group] [1080p] (Extended) {tmdb-42} [tmdbid-73223] ( ) [ ] { } HDR10+ Proper REPACK multi VOSTFR FRENCH Remux ' ’ + ++""".split()
EXT = [".mkv", ".mp4", ".MKV", ".avi", ".srt", "", ".", ".ts", ".m4v", ".webm", ".mov"]
SEP = [" ", " ", " ", ".", ".", "_", ",", "\t", "  ", "", "-", " - "]


def name():
    s = ""
    sep = r.choice(SEP)
    for _ in range(r.choice([0, 1, 2, 3, 4, 5, 6, 8, 12])):
        s += r.choice(WORDS) + (sep if r.random() < 0.8 else r.choice(SEP))
    return s


def path():
    parts = [name() for _ in range(r.choice([1, 1, 2, 2, 3, 4]))]
    if r.random() < 0.4 and len(parts) > 1:
        parts[-2] = r.choice(["Season 01", "Season 2", "S03", "Specials", "season 1 (2010)", "Saison 1", "Season", "Season 1000", "S01 1080p"])
    if r.random() < 0.3 and len(parts) > 1:
        parts[-1] = r.choice(parts[:-1]) + " " + parts[-1]
    return r.choice(["/", "/", "/", "\\", "//", "/./"]).join(parts) + r.choice(EXT)


def damage(d):
    d = bytearray(d)
    for _ in range(r.choice([1, 1, 2, 4])):
        at = r.randrange(len(d) + 1)
        how = r.randrange(6)
        if how == 0 and d:
            d[at % len(d)] ^= 1 << r.randrange(8)
        elif how == 1:
            del d[at:at + r.choice([1, 1, 2, 9])]
        elif how == 2:
            d[at:at] = r.choice([b" ", b".", b"-", b"(", b")", b"[", b"]", b"{", b"}", b"0", b"9", b"'", b"\\", b"/", b"\xff", b"\0", b'"', b",", b":"])
        elif how == 3:
            d[at:at] = d[at:at + r.randrange(40)]
        elif how == 4:
            del d[at:]
        else:
            d[at:at + 1] = bytes(d[at:at + 1]).swapcase()
    return bytes(d)


def one_line(d):
    return d.replace(b"\n", b" ").replace(b"\r", b" ")


paths = [p.encode() for _ in range(n) for p in [path()]]
for f in files:
    paths += [line.split(b"\t")[0] for line in open(f, "rb").read().split(b"\n") if line]
for p in paths:
    put(0, one_line(p))
    for _ in range(3):
        put(0, one_line(damage(p)))

TITLES = ["Dune", "dune!", "Amélie", "Amelie", "Heat", "Heat & Co", "Heat and Co", "", " ", "İ", "日本", "1917"]
STRINGS = TITLES + ["/a.jpg", "/b.png", "/c.svg", ".png", "\u00a0", "\u3000", "\\n", "é\"\\", "\U0001f600"]
DATES = ["2010-01-01", "2011-05-05", "2009", "2008-01-01", "201", "", "+201-1", "+2010", "20é0-01", "65536-1", "9999", "-201", "0000-1", "2010-13-45", "é010"]
NUMBERS = [42, 42, 42, 42, 7, 0, -1, 42.0, 1e3, 2**63 - 1, 2**63, 2**64 - 1, 2**64, 10**30, True, None, "42", 4.2]


def value():
    return r.choice([None, True, 1, "", "x", [], {}, [1], {"a": 1}])


def field(o, k, choices, often=0.85):
    if r.random() < often:
        o[k] = r.choice(choices) if r.random() < 0.95 else value()


def row():
    o = {}
    items = [("title", TITLES), ("name", TITLES), ("original_title", TITLES), ("original_name", TITLES), ("release_date", DATES),
             ("first_air_date", DATES), ("id", NUMBERS), ("poster_path", STRINGS), ("backdrop_path", STRINGS), ("overview", STRINGS),
             ("still_path", STRINGS), ("media_type", ["movie", "tv", "person", "Movie"])]
    r.shuffle(items)
    for k, c in items:
        field(o, k, c)
    return o if r.random() < 0.97 else value()


def answer():
    o = row()
    if not isinstance(o, dict):
        return o
    if r.random() < 0.8:
        o["id"] = 42
    if r.random() < 0.85:
        o["results"] = [row() for _ in range(r.choice([0, 1, 2, 5, 18, 19, 20, 21, 25, 40]))]
    logo = lambda: {"file_path": r.choice(STRINGS), **({"iso_639_1": r.choice(["en", "en", "fr", None, "", 1])} if r.random() < 0.9 else {})}
    logos = [logo() if r.random() < 0.95 else value() for _ in range(r.choice([0, 1, 3, 6, 98, 101, 104]))]
    if len(logos) > 90 and r.random() < 0.7:
        logos = [{"file_path": "/x.svg"}] * (len(logos) - r.choice([1, 2, 3])) + logos[-3:]
    o["images"] = {"logos": logos} if r.random() < 0.95 else value()
    return o


for i in range(n):
    d = json.dumps(answer(), ensure_ascii=r.random() < 0.5, indent=r.choice([None, None, 1])).encode()
    # Not where half of a pair could be left, which is known to differ (see README.md).
    if r.random() < 0.3 and b"\\ud" not in d:
        d = damage(d)
    if r.random() < 0.02:
        deep = r.randrange(120, 135)
        d = b'{"overview":"deep","a":' + b"[" * deep + b"]" * deep + b"}"
    title = r.choice(TITLES + ["a/b?c&d=e~f_g.h-i%", "日本 é"]).encode()
    put(1, struct.pack(">HB", r.choice([0, 0, 2010, 2010, 2011]), len(title)) + title + d)

IMAGES = ["/abc123.jpg", "/abc123.png", "/a.jpg", "/.jpg", "/.png", "", "/", "a.jpg", "/a b.jpg", "/../x.jpg", "/a/b.png", "/ab.JPG", "/é.jpg", "/ajpg", "/apng", "/" + "a" * 64 + ".jpg", "/" + "a" * 65 + ".jpg", "/" + "b" * 64 + ".png", "/" + "b" * 65 + ".png"]
for p in IMAGES:
    put(2, p.encode())
    for _ in range(20):
        put(2, one_line(damage(p.encode())))
open(out, "wb").write(b"".join(struct.pack(">I", len(d)) + d for d in records))
print(len(records), "records")
