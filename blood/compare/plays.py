#!/usr/bin/env python3
"""plays.py films DIR            makes films of all kinds with ffmpeg (an outside tool, for tests only)
plays.py cases RUST FILE     makes the first part of `../player/answers.txt`
plays.py run DIR RUST BLOOD N SEED [whole|broken] [mac]
Plays them N times with both halves of `player`, each time with other orders, and tells where the answers differ.
`broken` damages the films first. With `mac` the Mac decodes, and what depends on its speed doesn't count."""
import os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

def films(d):
    os.makedirs(d, exist_ok=True)
    srt = f"{d}/x.srt"
    open(srt, "w").write("".join(f"{i+1}\n00:00:0{i},{i}00 --> 00:00:0{i+1},900\n<i>line {i}</i>\nmore\n\n" for i in range(5)))
    v = lambda s, r=24: ["-f", "lavfi", "-i", f"testsrc2=size={s}:rate={r}"]
    a = lambda f=440, r=48000, c="stereo": ["-f", "lavfi", "-i", f"aevalsrc=sin({f}*2*PI*t)*0.3|sin({f*2}*2*PI*t)*0.2:s={r}" if c == "stereo" else f"sine=frequency={f}:sample_rate={r}"]
    x264 = ["-c:v", "libx264", "-preset", "fast", "-x264-params", "threads=2:keyint=24:scenecut=0:bframes=3"]
    x265 = ["-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-x265-params", "pools=2:keyint=24:bframes=3:log-level=error"]
    vp9 = ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-g", "24"]
    av1 = ["-c:v", "libsvtav1", "-preset", "12", "-g", "24"]
    s51 = ["-af", "pan=5.1|FL=c0|FR=c1|FC=c0|LFE=c1|BL=c0|BR=c1"]
    make = {
        "h264aac.mp4": v("160x96") + a() + x264 + ["-c:a", "aac"],
        "h264aac.mkv": v("160x96") + a() + x264 + ["-c:a", "aac"],
        "h264front.mp4": v("160x96", 30) + a() + x264 + ["-c:a", "aac", "-movflags", "+faststart"],
        "h264frag.mp4": v("160x96", 25) + a() + x264 + ["-c:a", "aac", "-movflags", "+frag_keyframe+empty_moov"],
        "h264open.mkv": v("128x72") + a() + ["-c:v", "libx264", "-x264-params", "keyint=30:open-gop=1:bframes=4:b-pyramid=2"] + ["-c:a", "libopus"],
        "h265ac3.mkv": v("192x108") + a() + x265 + s51 + ["-c:a", "ac3"],
        "h265aac.mp4": v("192x108") + a(440, 44100) + x265 + ["-tag:v", "hvc1", "-c:a", "aac"],
        "h265pq.mkv": v("192x108") + a() + x265[:-1] + ["pools=2:keyint=24:log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc"] + ["-c:a", "eac3"],
        "vp9opus.webm": v("160x96", 30) + a() + vp9 + ["-c:a", "libopus"],
        "vp9opus51.mkv": v("160x96") + a() + vp9 + s51 + ["-c:a", "libopus", "-mapping_family", "1"],
        "vp9opus.mp4": v("160x96", 30) + a() + vp9 + ["-c:a", "libopus"],
        "av1eac3.mkv": v("160x96") + a() + av1 + s51 + ["-c:a", "eac3"],
        "av1aac.mp4": v("160x96") + a() + av1 + ["-c:a", "aac"],
        "silent.mkv": v("96x64", 50) + x264,
        "silent.mp4": v("96x64", 10) + x264,
        "mono.mkv": v("96x64") + a(300, 22050, "mono") + x264 + ["-c:a", "aac", "-ac", "1"],
        "aac51.mkv": v("96x64") + a() + x264 + s51 + ["-c:a", "aac"],
        "late.mkv": v("96x64") + ["-itsoffset", "1.3"] + a() + x264 + ["-c:a", "aac"],
        "late.mp4": v("96x64") + ["-itsoffset", "1.3"] + a() + x264 + ["-c:a", "aac"],
        "early.mp4": ["-itsoffset", "0.9"] + v("96x64") + a() + x264 + ["-c:a", "ac3"],
        "two.mkv": v("96x64") + a(440) + a(880, 44100) + ["-i", srt, "-map", "0", "-map", "1", "-map", "2", "-map", "3", "-metadata:s:a:0", "language=fre", "-metadata:s:a:1", "title=Other", "-disposition:a:0", "0", "-disposition:a:1", "default", "-disposition:s:0", "default"] + x264 + ["-c:a:0", "ac3", "-c:a:1", "aac", "-c:s", "srt"],
        "subs.mkv": v("96x64") + a(440) + ["-i", srt, "-i", srt, "-map", "0", "-map", "1", "-map", "2", "-map", "3", "-disposition:s", "0"] + x264 + ["-c:a", "aac", "-c:s:0", "srt", "-c:s:1", "ass"],
        "subs.webm": v("96x64") + a(440) + ["-i", srt, "-map", "0", "-map", "1", "-map", "2", "-disposition:s", "default"] + vp9 + ["-c:a", "libopus", "-c:s", "webvtt"],
        "two.mp4": v("96x64") + a(440) + a(880) + ["-i", srt, "-map", "0", "-map", "1", "-map", "2", "-map", "3"] + x264 + ["-c:a:0", "aac", "-c:a:1", "ac3", "-c:s", "mov_text"],
        "flac.mkv": v("96x64") + a() + x264 + ["-c:a", "flac"],
        "mp3.mkv": v("96x64") + a() + x264 + ["-c:a", "libmp3lame"],
        "mpeg4.mkv": v("96x64") + a() + ["-c:v", "mpeg4", "-c:a", "aac"],
        "odd.mkv": v("98x66") + ["-vf", "crop=97:65:0:0:exact=1", "-c:v", "libvpx-vp9", "-cpu-used", "8"] ,
        "yuv444.mkv": v("96x64") + ["-pix_fmt", "yuv444p"] + vp9,
        "sound.mkv": a() + ["-c:a", "aac"],
        "picture.mp4": v("96x64") + x264 + ["-frames:v", "1"],
    }
    for name, args in make.items():
        cut = ["-t", "4"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, *cut, f"{d}/{name}"], check=True)
    # Sound that ends long before the pictures, and the other way round.
    for name, va, aa in (("short.mp4", "3", "1"), ("short.mkv", "3", "1"), ("long.mp4", "1", "3"), ("long.mkv", "1", "3")):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", va, "-i", "testsrc2=size=96x64:rate=24", "-f", "lavfi", "-t", aa, "-i", "sine=r=48000", *x264, "-c:a", "aac", f"{d}/{name}"], check=True)
    os.remove(srt)

def script(r):
    t, out = 0, ["tracks"]
    def steps(n, ns):
        nonlocal t
        for _ in range(n):
            t += int(ns * r.choice((1, 1, 1, 0.5, 2)))
            out.append(f"next {t}")
    steps(r.randrange(3), 1e7)
    for _ in range(r.randrange(2, 9)):
        k = r.randrange(12)
        if k < 4: out.append("play")
        elif k == 4: out.append(f"pause {t + r.randrange(10**7)}")
        elif k < 7: out.append(f"seek {r.choice((0, r.uniform(0, 4.5), round(r.uniform(0, 4)), r.uniform(0, 1), 99, -1, 4))}")
        elif k == 7: out.append(f"audio {r.choice(('-', 0, 1, 2, 3, 9))}")
        elif k == 8: out.append(f"subtitle {r.choice(('-', 1, 2, 3, 9))}")
        elif k == 9: out.append("srt 1|00:00:00,500 --> 00:00:02,000|hello|you||2|00:00:01,500 --> 00:00:03,000|again|")
        elif k == 10: t += r.randrange(10**9)
        steps(r.randrange(60), r.choice((1e9 / 120, 1e9 / 60, 1e9 / 24, 1e9 / 30, 2e8)))
    if r.random() < 0.4:
        out.append("play")
        steps(300, 1e9 / 60)
    return "\n".join(out) + "\n"

def damage(r, b):
    b = bytearray(b)
    k = r.randrange(6)
    if k == 0: return b[: r.randrange(len(b))]
    lo = r.choice((0, 0, len(b) // 20, len(b) // 2)); hi = r.choice((min(1500, len(b)), len(b)))
    if lo >= hi: lo = 0
    if k == 1:
        i = r.randrange(lo, hi); n = r.randrange(1, 2000); b[i : i + n] = bytes(len(b[i : i + n]))
    elif k == 2:
        i = r.randrange(lo, hi); n = r.randrange(1, 3000); del b[i : i + n]
    elif k == 3:
        i = r.randrange(lo, hi); n = r.randrange(1, 3000); b[i:i] = b[i : i + n]
    else:
        for _ in range(r.choice((1, 2, 5, 30))): b[r.randrange(lo, hi)] = r.choice((0, 255, r.randrange(256)))
    return b

STRIP = re.compile(r" (Paused|Buffering|Playing|Ended|Failed) (\d+) (\d+) \d+ ")

def play(binary, film, lines, mac):
    try: p = subprocess.run([binary, "file", film, lines] + ([] if mac else ["here"]), capture_output=True, timeout=120, env={**os.environ, **({} if mac else {"THREADS": "1"})})
    except subprocess.TimeoutExpired: return "timeout", ""
    # The same words for what only the port's decoders refuse themselves.
    out = p.stdout.decode(errors="replace").replace("media: only 4:2:0 video supported", "decode: unsupported: only 4:2:0 video")
    # Rust writes control characters of a name as `\u{4}`.
    if "DocType" in out: out = re.sub(r"\\u\{\w+\}|[\0-\x1f]", "", out)
    if mac: out = "\n".join(STRIP.sub(r" \1 \2 \3 ", re.sub(r"^\d+:\d+ ", "", l)) for l in out.split("\n"))
    return p.returncode, out

def one(job):
    d, rust, blood, seed, broken, mac = job
    r = random.Random(seed)
    names = sorted(n for n in os.listdir(d) if not n.startswith("."))
    film = os.path.join(d, r.choice(names))
    with tempfile.TemporaryDirectory() as t:
        lines = f"{t}/s"; open(lines, "w").write(script(r))
        if broken:
            b = damage(r, open(film, "rb").read()); film = f"{t}/{os.path.basename(film)}"; open(film, "wb").write(b)
        a, b = play(rust, film, lines, mac), play(blood, film, lines, mac)
    kind = "opened" if a[1][:1] == "[" else "refused"
    if a == b: return seed, os.path.basename(film), kind, None
    la, lb = a[1].split("\n"), b[1].split("\n")
    i = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), min(len(la), len(lb)))
    return seed, os.path.basename(film), kind, f"{a[0]} {b[0]} line {i}\n  R {(la + [''])[i][:300]}\n  B {(lb + [''])[i][:300]}"

def told(lines, said):
    """Orders, with the times that follow each other in one line, and answers: the first one, then a number for each 10."""
    out, said = [], said.splitlines()
    for x in lines.splitlines():
        if x[:5] == "next " and out and out[-1][:7] == "> next ": out[-1] += x[4:]
        else: out.append("> " + x)
    out.append("= " + said[0]); sums = []
    for i in range(0, len(said), 10):
        h = 7
        for b in "\n".join(said[i : i + 10]).encode(): h = (h * 31 + b) & 0xFFFFFFFF
        sums.append(str(h))
    return "\n".join(out) + "\n= " + " ".join(sums) + "\n"

def cases(rust, out):
    """Writes what the tests of the port play, and what Rust says of it: small films in base64, changes to their bytes, the
    orders and the answers."""
    import base64
    v = lambda s, n, r=24: ["-f", "lavfi", "-t", str(n), "-i", f"testsrc2=size={s}:rate={r}"]
    a = lambda n, f=440, r=48000: ["-f", "lavfi", "-t", str(n), "-i", f"aevalsrc=sin({f}*2*PI*t)*0.3|sin({f*2}*2*PI*t)*0.2:s={r}"]
    x264 = ["-c:v", "libx264", "-crf", "40", "-x264-params", "threads=1:keyint=24:scenecut=0:bframes=3"]
    x265 = ["-c:v", "libx265", "-crf", "45", "-pix_fmt", "yuv420p10le", "-x265-params", "pools=1:keyint=24:bframes=3:log-level=error"]
    aac, s51 = ["-c:a", "aac", "-b:a", "24k"], ["-af", "pan=5.1|FL=c0|FR=c1|FC=c0|LFE=c1|BL=c0|BR=c1"]
    with tempfile.TemporaryDirectory() as t, open(out, "w") as f:
        srt = f"{t}/x.srt"; open(srt, "w").write("".join(f"{i+1}\n00:00:0{i},{i}00 --> 00:00:0{i+1},900\n<i>line {i}</i>\nmore\n\n" for i in range(3)))
        make = {
            "plain.mp4": v("96x64", 3) + a(3) + x264 + aac,
            "two.mkv": v("96x64", 3) + a(3) + a(3, 880, 44100) + ["-i", srt, "-map", "0", "-map", "1", "-map", "2", "-map", "3", "-metadata:s:a:0", "language=fre", "-metadata:s:a:1", "title=Other", "-disposition:a:0", "0", "-disposition:a:1", "default", "-disposition:s", "default"] + x264 + ["-c:a:0", "ac3", "-b:a:0", "64k", "-c:a:1", "aac", "-b:a:1", "24k", "-c:s", "srt"],
            "pq.mkv": v("96x64", 1.5) + a(1.5) + x265[:-1] + ["pools=1:keyint=24:log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc"] + ["-c:a", "eac3", "-b:a", "48k"],
            "sdr.mp4": v("96x64", 1.5) + a(1.5) + x265 + ["-tag:v", "hvc1"] + aac,
            "vp9.webm": v("96x64", 2) + a(2) + s51 + ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "60k", "-g", "24", "-c:a", "libopus", "-mapping_family", "1", "-vbr", "off", "-b:a", "48k"],
            "av1.mp4": v("96x64", 2) + a(2) + ["-c:v", "libsvtav1", "-preset", "12", "-crf", "55", "-g", "24"] + aac,
            "late.mkv": v("96x64", 2) + ["-itsoffset", "0.8"] + a(1) + x264 + aac,
            "early.mp4": ["-itsoffset", "0.6"] + v("96x64", 2) + a(2.6) + x264 + ["-c:a", "ac3", "-b:a", "64k"],
            "short.mp4": v("96x64", 2) + a(0.5) + x264 + aac,
            "long.mkv": v("96x64", 0.5) + a(2) + x264 + aac,
            "silent.mp4": v("96x64", 1.5, 50) + x264,
            "sound.mkv": a(1) + aac,
            "flac.mkv": v("96x64", 0.2) + a(0.1) + x264 + ["-c:a", "flac"],
            "mpeg4.mkv": v("96x64", 0.2) + a(0.1) + ["-c:v", "mpeg4"] + aac,
        }
        films = {}
        for name, args in make.items():
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-fflags", "+bitexact", "-flags", "+bitexact", f"{t}/{name}"], check=True)
            if name == "plain.mp4":
                # One whose length nobody wrote down.
                films["pipe.mkv"] = subprocess.run(["ffmpeg", "-v", "error", *args, "-fflags", "+bitexact", "-flags", "+bitexact", "-f", "matroska", "-"], check=True, capture_output=True).stdout
                f.write(f"film pipe.mkv {base64.b64encode(films['pipe.mkv']).decode()}\n")
            films[name] = open(f"{t}/{name}", "rb").read(); f.write(f"film {name} {base64.b64encode(films[name]).decode()}\n")
        # Two sizes of a film, of which the tests make a stream.
        for name, size, sound in (("small", "64x48", []), ("large", "96x64", ["-c:a", "aac", "-b:a", "8k"])):
            args = v(size, 30, 12) + (a(30, 440, 32000) if sound else []) + ["-c:v", "libx264", "-crf", "45", "-x264-params", "threads=1:keyint=48:min-keyint=48:scenecut=0:bframes=2:open-gop=0"] + sound
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-fflags", "+bitexact", "-flags", "+bitexact", "-f", "mp4", f"{t}/{name}"], check=True)
            f.write(f"part {name} {base64.b64encode(open(f'{t}/{name}', 'rb').read()).decode()}\n")
        # For the real output of the Mac, which nobody should hear.
        subprocess.run(["ffmpeg", "-v", "error", "-y", *v("96x64", 2), "-f", "lavfi", "-t", "2", "-i", "anullsrc=r=48000:cl=stereo", *x264, *aac, "-fflags", "+bitexact", "-flags", "+bitexact", "-f", "mp4", f"{t}/quiet"], check=True)
        f.write(f"part quiet {base64.b64encode(open(f'{t}/quiet', 'rb').read()).decode()}\n")
        r = random.Random(5); broken = 0; wanted = {n: 4 for n in make} | {"plain.mp4": 12, "two.mkv": 14, "pipe.mkv": 3, "sound.mkv": 1, "flac.mkv": 1, "mpeg4.mkv": 1}
        for name, n in wanted.items():
            while n + 3 > 0:
                b = bytearray(films[name]); changes = []
                if n <= 0:
                    if r.random() < 0.3: changes.append(f"cut:{r.randrange(200, len(b))}")
                    else: changes = [f"{r.randrange(len(b))}:{r.randrange(256)}" for _ in range(r.choice((1, 8, 40)))]
                for c in changes:
                    x, y = c.split(":")
                    if x == "cut": del b[int(y):]
                    else: b[int(x)] = int(y)
                open(f"{t}/f", "wb").write(b); lines = script(r); open(f"{t}/s", "w").write(lines)
                code, said = play(rust, f"{t}/f", f"{t}/s", False); assert code == 0, said
                if changes and said.startswith("!") and broken % 4: broken += 1; continue
                broken += bool(changes); n -= 1
                f.write(f"play {name} {','.join(changes)}\n" + told(lines, said))

def more(rust, out):
    """Adds plays to those of `cases`: each colour a VP9 film can name, and each track chosen, also those that can't be."""
    import base64
    text = open(out).read(); at = text.index("\nstream ") + 1; films = {l.split(" ")[1]: base64.b64decode(l.split(" ")[2]) for l in text[:at].split("\n") if l.startswith("film ")}; new = []
    with tempfile.TemporaryDirectory() as t:
        if "subs.mkv" not in films:
            open(t + "/x.srt", "w").write("1\n00:00:00,100 --> 00:00:01,000\nplain\n")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", "1", "-i", "testsrc2=size=64x48:rate=12", "-i", t + "/x.srt", "-map", "0", "-map", "1", "-map", "1", "-map", "1", "-c:v", "libx264", "-crf", "45", "-x264-params", "threads=1", "-c:s:0", "ass", "-c:s:1", "webvtt", "-c:s:2", "srt", "-fflags", "+bitexact", "-flags", "+bitexact", t + "/subs.mkv"], check=True)
            films["subs.mkv"] = open(t + "/subs.mkv", "rb").read(); new.append(f"film subs.mkv {base64.b64encode(films['subs.mkv']).decode()}\n")
        def ask(name, changes, lines):
            b = bytearray(films[name])
            for x, y in changes: b[x] = y
            open(t + "/f", "wb").write(b); open(t + "/s", "w").write(lines); code, said = play(rust, t + "/f", t + "/s", False); assert code == 0
            new.append(f"play {name} {','.join(f'{x}:{y}' for x, y in changes)}\n" + told(lines, said))
        vp9 = films["vp9.webm"]; i = vp9.index(b"\x49\x83\x42") + 3
        for k in range(16): ask("vp9.webm", [(i, k << 4 | vp9[i] & 15)], "tracks\nplay\n" + "".join(f"next {x * 20_000_000}\n" for x in range(20)))
        for name in ("two.mkv", "subs.mkv"):
            for kind in ("audio", "subtitle"):
                lines, now = "tracks\nplay\n", 0
                for c in [f"{kind} {k}" for k in range(6)] + [f"{kind} -", "seek 0.3", f"{kind} 3", "seek 0"]:
                    lines += c + "\n"
                    for _ in range(4): now += 30_000_000; lines += f"next {now}\n"
                ask(name, [], lines)
    open(out, "w").write(text[:at] + "".join(new) + text[at:])

if __name__ == "__main__":
    if sys.argv[1] == "films": films(sys.argv[2])
    elif sys.argv[1] == "more": more(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "cases": cases(sys.argv[2], sys.argv[3])
    else:
        d, rust, blood, n, seed = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
        jobs = [(d, rust, blood, seed + i, "broken" in sys.argv, "mac" in sys.argv) for i in range(n)]
        count = {}
        with ThreadPoolExecutor(int(os.environ.get("JOBS", "6"))) as pool:
            for s, film, kind, diff in pool.map(one, jobs):
                count[kind] = count.get(kind, 0) + 1
                if diff: print(f"DIFF {s} {film}: {diff}", flush=True); count["different"] = count.get("different", 0) + 1
        print(count)
