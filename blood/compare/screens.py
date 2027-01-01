#!/usr/bin/env python3
"""screens.py qr RUST BLOOD N SEED: links of every length, as QR codes.
screens.py tell RUST BLOOD N SEED: made-up libraries and people, whose every step has to show and ask for the same.
screens.py cases RUST FILE: some of both with the answers of Rust, for the tests of `screens`.
RUST and BLOOD are the two halves of `compare.screens`, see `screens.patch`."""
import json, os, random, string, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor

NAMES = ["Arrival", "ARRIVAL", "arrival 2", "VisionQuest", "Vision  Quest", "Été à Papeete", "ÉTÉ", "東京物語", "Δelta Force", "İstanbul", "Straße", "!!!", "Dr. Who", "dr who", "Wall·E", "The Quest", "A", "ǅungla"]

def chance(r, p, x): return x if r.random() < p else None

def library(r, small=False):
    servers = [{"key": k, "name": n, "addrs": [], "user": "u", "admin": k == "a"} for k, n in (("a", "Home"), ("b", "Ana's PC"), ("c", "Attic"))[: r.randrange(1, 4)]]
    catalogs, names = {}, r.sample(NAMES, r.randrange(1, 8))
    for s in servers:
        out = []
        for i in range(r.choice((0, 1, 3, 8)) if small or r.random() < 0.9 else r.choice((40, 90, 260))):
            show = r.random() < 0.6; ms = r.choice((None, 0, 1, 59_999, 60_000, 3_599_999, 3_600_000, r.randrange(10**8)))
            tv = chance(r, 0.5, "tv" if show or r.random() < 0.1 else "movie")
            item = {"id": r.randrange(-3, 400), "title": r.choice(names), "year": r.choice((None, 2016, 2016, 2026, 0)), "season": r.choice((None, 0, 1, 1, 2, 65535)) if show else None, "episode": r.choice((None, 1, 2, 3, 10)) if show else None,
                "episode_end": chance(r, 0.15, r.randrange(1, 12)) if show else None, "tmdb_id": chance(r, 0.4, r.randrange(1, 5)), "tmdb_media": tv, "added_at": r.choice((5, 5, r.randrange(-5, 2 * 10**9))), "size": r.randrange(10**9), "oshash": "0", "container": "mp4",
                "duration_ms": ms, "height": r.choice((None, 480, 999, 1000, 1080, 1999, 2000, 2160)), "width": r.choice((None, 1920)), "hdr": chance(r, 0.3, "hdr10"),
                "poster": chance(r, 0.7, f"p{r.randrange(9)}.jpg"), "backdrop": chance(r, 0.5, f"b{r.randrange(9)}.jpg"), "still": chance(r, 0.4, f"s{r.randrange(9)}.jpg")}
            p = chance(r, 0.4, {"position": r.choice((0, 1, -5, (ms or 9) // 2, (ms or 9) * 2, r.randrange(10**7))), "played": r.random() < 0.2, "updated_at": r.randrange(1, 9)})
            out.append({"item": item, "progress": p})
        catalogs[s["key"]] = out
    return json.dumps({"servers": servers, "catalogs": catalogs, "latencies": {s["key"]: r.randrange(1, 9) for s in servers if r.random() < 0.7}}, ensure_ascii=False)

OPS = ["load", "addfolder /m/x", "removefolder 1", "removefolder 2", "adduser sam true", "removedevice 2", "pair ana false"]

def lists(r):
    return json.dumps({"folders": [{"id": i, "path": f"/m/{i}"} for i in range(1, r.randrange(1, 4))], "users": [{"id": 1, "name": "admin", "admin": True}, {"id": 2, "name": "ana", "admin": False}][: r.randrange(3)],
        "devices": [{"id": i, "user": "ana", "name": f"Phone {i}", "key": r.choice(("me", "k"))} for i in range(1, r.randrange(1, 4))]})

def shown(r):
    cue = lambda: [[[r.choice(("Hello", "a word ", "– Yes.", "é")), r.random() < 0.3] for _ in range(r.randrange(1, 4))] for _ in range(r.randrange(1, 3))]
    return json.dumps({"playing": r.random() < 0.8, "buffering": r.random() < 0.2, "audio": r.choice((None, 1, 2)), "subtitle": r.choice((None, 3, 4)), "sidecar": chance(r, 0.15, "film.srt"), "cues": [cue() for _ in range(r.choice((0, 0, 1, 2)))]}, ensure_ascii=False)

def script(r, steps, small=False):
    out = [] if r.random() < 0.1 else ["connected\t1"]
    if r.random() < 0.9: out.append(f"loaded\t{r.randrange(2)}\t-\t{library(r, small)}")
    plays, mode = 0, "pages"
    for _ in range(steps):
        if r.random() < 0.12: mode = r.choice(("pages", "film", "servers"))
        word = lambda: r.choice((r.choice(NAMES), r.choice(NAMES).lower()[:3], r.choice(NAMES).upper(), "quest vision", "  ", "", "é", "zz"))
        if mode == "pages":
            out.append(r.choice((lambda: f"open\t{r.randrange(300)}", lambda: f"open\t{r.randrange(300)}", lambda: "back", lambda: "go\t" + r.choice(("home", "search", "add", "servers")), lambda: f"season\t{r.choice(('-', 0, 1, 2, 9))}",
                lambda: f"query\t{word()}", lambda: f"query\t{word()}", lambda: f"loaded\t{r.randrange(2)}\t{r.choice(('-', '-', 'no answer'))}\t{library(r, small)}", lambda: f"saved\t{library(r, small)}", lambda: r.choice(("broken\tno disk", "noservers", "connected\t0", "connected\t1", "connected\t1")),
                lambda: f"link\t{r.choice(('', ' ', ' flicks://pair?x ', 'flicks://pair?y'))}", lambda: "pair", lambda: f"paired\t{r.choice(('-', 'wrong code'))}"))())
        elif mode == "film":
            # Mostly about the play that is on.
            n = max(0, plays - (r.random() < 0.1))
            pick = r.randrange(20)
            if pick < 3 or plays == 0: out.append(f"play\t{r.randrange(300)}"); plays += 1
            elif pick < 5: out.append(f"started\t{n}")
            elif pick < 6: out.append(f"opened\t{n}\t{r.choice((0, 59.9, 3600, 5025.5))}\t{r.choice(('', 'a1English|s3French', 'a1English|a2Français|s3Français|s4SDH'))}")
            elif pick < 11: out.append(f"shown\t{n}\t{r.choice((0, 0.9, 61, 3599.99, 3600, r.uniform(0, 9999)))}\t{shown(r)}")
            elif pick < 12: out.append(r.choice((f"ended\t{n}", f"trouble\t{n}\tthe file is damaged", f"notice\t{n}\tnot subtitles", "progress\ta", "drop\t/x/film.srt")))
            elif pick < 14: out.append(f"wait\t{r.choice((100, 2400, 2500, 2501, 4000))}")
            else: out.append(r.choice(("toggle", "left", "right", "back", "stop", f"scrub\t{r.choice((-0.5, 0, 0.25, 1, 1.5))}\t{r.choice(('up', 'down'))}", "unscrub", "menu\taudio", "menu\tsubtitles", "menu\tsubtitles", "pick\taudio\t2", "pick\toff", "pick\tsubtitle\t3", "moved\t1", "moved\t0")))
        else:
            out.append(r.choice((lambda: "servers\t" + "|".join(r.sample(("aaoHome", "bvoAna's PC", "caxAttic"), r.randrange(1, 4))), lambda: f"server\t{r.choice('aaacbz')}\t{r.choice(('folders', 'users', 'devices', 'add'))}", lambda: f"server\ta\t{r.choice(('folders', 'users', 'devices', 'add'))}",
                lambda: f"answered\t{r.choice('aaac')}\t{r.choice(OPS)}\t{lists(r)}\t{r.choice(('-', 'flicks://pair?k'))}", lambda: f"answered\t{r.choice('aaac')}\t{r.choice(OPS)}\t{lists(r)}\t{r.choice(('-', 'flicks://pair?k'))}", lambda: f"answered\ta\t{r.choice(OPS)}\t!refused (403)\t-",
                lambda: f"remove\t{r.choice(('removefolder 1', 'removefolder 2', 'removedevice 2'))}", lambda: f"typed\t{r.choice(('folder', 'user', 'pair'))}\t{r.choice(('', ' ', ' ana ', '/m/y'))}", lambda: f"submit\t{r.choice(('folder', 'user', 'pair'))}", lambda: "useradmin", lambda: "pairadmin", lambda: "go\tservers"))())
    return "\n".join(out) + "\n"

def links(r, n):
    out = []
    for i in range(n):
        size = i if i < 2400 else r.randrange(80, 260)
        out.append("".join(r.choice(string.ascii_letters + string.digits + "-_:/?&=.,") for _ in range(size)))
    return "\n".join(out) + "\n"

def ask(half, what, text):
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write(text); f.flush()
        p = subprocess.run([half, what, f.name], capture_output=True, text=True)
        return p.stdout if p.returncode == 0 else f"{p.returncode} {p.stderr[-300:]}"

def one(job):
    rust, blood, seed = job
    lines = script(random.Random(seed), 60); a, b = ask(rust, "tell", lines).split("\n"), ask(blood, "tell", lines).split("\n")
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y: return seed, f"{i} {lines.split(chr(10))[i][:80]!r}\n  rust  {x[:700]}\n  blood {y[:700]}"
    return seed, None if len(a) == len(b) else f"{len(a)} and {len(b)} lines: {b[-1][:300]}"

# The most bytes of each version of a code.
MOST = [14, 26, 42, 62, 84, 106, 122, 152, 180, 213, 251, 287, 331, 362, 412, 450, 504, 560, 624, 666, 711, 779, 857, 911, 997, 1059, 1125, 1190, 1264, 1370, 1452, 1538, 1628, 1722, 1809, 1911, 1989, 2099, 2213, 2331]

def sizes(rust, out):
    """Adds to the cases the largest code of each version, as its size and the CRC-32 of its modules."""
    text = open(out).read().split("\n\nqrs\t")[0].rstrip("\n") + "\n"
    for n in MOST:
        size, dark = ask(rust, "qr", "".join(chr(97 + i * i % 26) for i in range(n)) + "\n").split()
        text += f"\nqrs\t{n}\n{size} {zlib.crc32(dark.encode())}\n" if n == MOST[0] else f"qrs\t{n}\n{size} {zlib.crc32(dark.encode())}\n"
    open(out, "w").write(text)

if __name__ == "__main__":
    kind, rust = sys.argv[1], sys.argv[2]
    if kind == "cases":
        r = random.Random(4)
        with open(sys.argv[3], "w") as f:
            for i in range(40):
                lines = script(r, 45, True); said = ask(rust, "tell", lines)
                assert said.count("\n") == lines.count("\n"), said
                for a, b in zip(lines.splitlines(), said.splitlines()): f.write(f"{a}\n{b}\n")
                f.write("\n")
            for n in (1, 14, 15, 26, 27, 106, 107, 150, 200, 700, 2331): 
                text = links(random.Random(n), 2401).split("\n")[n]; f.write(f"qr\t{text}\n{ask(rust, 'qr', text + chr(10)).strip()}\n")
        sizes(rust, sys.argv[3])
    elif kind == "sizes": sizes(rust, sys.argv[3])
    elif kind == "qr":
        text = links(random.Random(int(sys.argv[5])), int(sys.argv[4])); a, b = ask(rust, "qr", text).split("\n"), ask(sys.argv[3], "qr", text).split("\n")
        print(len(a), len(b), "different:", sum(x != y for x, y in zip(a, b)), "with a code:", sum(bool(x) for x in a), "first:", next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None))
    else:
        bad = 0; n, seed = int(sys.argv[4]), int(sys.argv[5])
        with ThreadPoolExecutor(int(os.environ.get("JOBS", "6"))) as pool:
            for s, diff in pool.map(one, [(rust, sys.argv[3], seed + i) for i in range(n)]):
                if diff:
                    bad += 1
                    if bad <= 5: print("DIFF", s, diff)
        print(n, "people of 60 steps,", bad, "different")
