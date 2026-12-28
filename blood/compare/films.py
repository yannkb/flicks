#!/usr/bin/env python3
"""films.py DIR: small films of every kind ffmpeg can write to MP4 and MOV, to hold the two readers against each other.
films.py damage DIR OUT N SEED: N damaged copies of them in one file, each after its length in 4 bytes.
films.py mkv DIR, films.py mkvdamage DIR OUT N SEED: the same for Matroska and WebM. Films in DIR can also be packs (*.pack).
films.py mkvpack IN OUT: the films that `mkv write` printed, as a pack. films.py mkvtimes OUT N SEED: films with odd times.
films.py mpeg DIR, films.py mpegdamage DIR OUT N SEED: the same for transport and program streams."""
import itertools, os, random, struct, subprocess, sys

VIDEO = {
    "h264": "-c:v libx264 -preset veryfast -bf 3 -g 12", "h264i": "-c:v libx264 -preset ultrafast -g 1", "hevc": "-c:v libx265 -preset ultrafast -x265-params log-level=none -tag:v hvc1",
    "hdr": "-c:v libx265 -preset ultrafast -pix_fmt yuv420p10le -color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc -x265-params log-level=none:hdr10=1:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50):max-cll=1000,400",
    "av1": "-c:v libsvtav1 -preset 12", "vp9": "-c:v libvpx-vp9 -deadline realtime -cpu-used 8", "mpeg4": "-c:v mpeg4", "mjpeg": "-c:v mjpeg",
}
MOV_VIDEO = {"prores": "-c:v prores_ks", "dnxhd": "-c:v dnxhd -profile:v dnxhr_lb", "raw": "-c:v rawvideo -pix_fmt uyvy422", "v210": "-c:v v210"}
AUDIO = {"aac": "-c:a aac", "alac": "-c:a alac", "opus": "-c:a libopus -ar 48000", "flac": "-c:a flac -strict -2", "ac3": "-c:a ac3", "eac3": "-c:a eac3", "mp3": "-c:a libmp3lame"}
MOV_AUDIO = {n: "-c:a pcm_" + n for n in ("s16le", "s16be", "s24le", "s24be", "s32le", "f32le", "f32be", "f64le", "u8", "s8", "mulaw", "alaw")}
SHAPES = {
    "plain": "", "fast": "-movflags +faststart", "frag": "-movflags +frag_keyframe+empty_moov", "base": "-movflags +frag_keyframe+empty_moov+default_base_moof",
    "apart": "-movflags +frag_every_frame+separate_moof+empty_moov", "cmaf": "-movflags +cmaf+frag_keyframe", "neg": "-movflags +negative_cts_offsets", "noedit": "-use_editlist 0", "late": "-output_ts_offset 1.5",
}

def make(d):
    os.makedirs(d, exist_ok=True); made = failed = 0
    def one(name, options, ext, more_in=""):
        nonlocal made, failed
        path = f"{d}/{name}.{ext}"
        if not os.path.exists(path):
            c = f"ffmpeg -v error -y -f lavfi -i testsrc2=s=128x96:r=25:d=2 -f lavfi -i sine=440:d=2 {more_in} {options} -shortest".split()
            if subprocess.run(["nice", *c, path], capture_output=True).returncode: failed += 1; print("not made:", name); os.path.exists(path) and os.remove(path); return
        made += 1
    for (v, vo), ext in itertools.product(VIDEO.items(), ("mp4", "mov")): one(f"v-{v}", f"{vo} -c:a aac", ext)
    for (a, ao), ext in itertools.product(AUDIO.items(), ("mp4", "mov")): one(f"a-{a}", f"-c:v libx264 -preset ultrafast {ao}", ext); one(f"only-{a}", f"-map 1:a -ac 2 {ao}", ext)
    for v, vo in MOV_VIDEO.items(): one(f"v-{v}", f"{vo} -c:a pcm_s16le", "mov")
    for (a, ao), ch in itertools.product(MOV_AUDIO.items(), (1, 2, 6)): one(f"pcm-{a}-{ch}", f"-map 1:a -ac {ch} {ao}", "mov")
    for a in ("s16le", "s24be", "f32le"): one(f"pcm-{a}", f"-map 1:a -c:a pcm_{a}", "mp4")
    for (s, so), v, ext in itertools.product(SHAPES.items(), ("h264", "hevc", "av1"), ("mp4", "mov")): one(f"s-{s}-{v}", f"{VIDEO[v]} -c:a aac {so}", ext)
    x = "-c:v libx264 -preset ultrafast -c:a aac"
    for ext in ("mp4", "mov"):
        one("timecode", x + " -timecode 01:02:03:04", ext); one("drop", x + " -r 30000/1001 -timecode 00:59:59;28", ext)
        one("titles", x + " -metadata title=Hafen_é漢 -metadata artist=Me -metadata comment=x -metadata:s:a:0 language=fre -metadata:s:v:0 language=ger", ext)
        one("keys", x + " -movflags use_metadata_tags -metadata title=T -metadata own.key=v", ext)
        one("aspect", x + " -aspect 16:9 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -movflags +write_colr", ext)
        one("two", "-map 0:v -map 1:a -map 1:a -map 0:v -c:v libx264 -preset ultrafast -c:a aac", ext); one("rates", x + " -vf select='not(mod(n\\,3))' -vsync vfr", ext)
        one("fast60", x + " -r 60 -video_track_timescale 90000", ext); one("interlaced", x + " -flags +ildct+ilme -x264opts tff=1", ext)
        for turn in (90, 180, 270): 
            src = f"{d}/titles.{ext}"; out = f"{d}/turn{turn}.{ext}"
            if not os.path.exists(out): subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(turn), "-i", src, "-c", "copy", out], capture_output=True)
            made += os.path.exists(out)
    with open(f"{d}/s.srt", "w") as f: f.write("1\n00:00:00,100 --> 00:00:01,000\nHi\n\n2\n00:00:01,200 --> 00:00:01,900\nThere\n")
    with open(f"{d}/ch.txt", "w") as f: f.write(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1000\ntitle=One\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=1000\nEND=2000\ntitle=Two\n")
    one("subs", x + " -map 0:v -map 1:a -map 2:s -c:s mov_text", "mp4", f"-i {d}/s.srt"); one("chapters", x + " -map 0:v -map 1:a -map_metadata 2", "mp4", f"-i {d}/ch.txt")
    print(f"{made} films, {failed} not made")

NAMES = [b"stsz", b"stz2", b"stsc", b"stco", b"co64", b"stts", b"ctts", b"stss", b"trun", b"tfhd", b"tfdt", b"trex", b"elst", b"stsd", b"esds", b"avcC", b"hvcC", b"av1C", b"vpcC", b"dOps", b"dfLa", b"colr", b"sgpd", b"sbgp",
         b"moov", b"trak", b"mdia", b"minf", b"stbl", b"mdhd", b"hdlr", b"tkhd", b"udta", b"meta", b"ilst", b"keys", b"moof", b"traf", b"tref", b"sdtp", b"uuid", b"free", b"wave", b"tmcd", b"ftyp"]
ODD = [0, 1, 2, 3, 7, 8, 0xFF, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFE, 0xFFFFFFFF]
def damage(d, out, n, seed):
    r = random.Random(seed); films = []
    for f in sorted(os.listdir(d)):
        b = open(f"{d}/{f}", "rb").read()
        if f.endswith((".mp4", ".mov")) and len(b) < 120000: films.append((b, [i for k in NAMES for i in range(len(b)) if b.startswith(k, i)] if len(b) < 120000 else []))
    with open(out, "wb") as o:
        for _ in range(n):
            b, spots = r.choice(films); b = bytearray(b); spots = [s for s in spots if s < len(b)]
            for _ in range(r.choice((1, 1, 2, 3, 8))):
                if len(b) < 16: break
                at = min(r.choice(spots) + r.randrange(-4, 60) if spots and r.random() < .9 else r.randrange(len(b)), len(b) - 5); at = max(at, 0)
                what = r.randrange(7)
                if what == 0: b[at] ^= 1 << r.randrange(8)
                elif what == 1: b[at] = r.randrange(256)
                elif what == 2: b[at:at + 4] = struct.pack(">I", r.choice(ODD))
                elif what == 3: b[at:at + 4] = struct.pack(">I", (struct.unpack(">I", bytes(b[at:at + 4]).ljust(4, b"\0"))[0] + r.choice((-8, -1, 1, 4, 8))) & 0xFFFFFFFF)
                elif what == 4: del b[at:at + r.randrange(1, 40)]
                elif what == 5: b[at:at] = b[at:at + r.randrange(1, 200)]
                elif r.random() < .3: del b[at:]
                else: b[at:at + 4] = r.choice(NAMES)
            o.write(struct.pack(">I", len(b)) + b)

MKV_VIDEO = VIDEO | {"vp8": "-c:v libvpx -deadline realtime -cpu-used 8", "prores": "-c:v prores_ks", "ffv1": "-c:v ffv1", "raw": "-c:v rawvideo -pix_fmt uyvy422", "alpha": "-vf format=yuva420p -c:v libvpx-vp9 -deadline realtime -cpu-used 8",
             "alpha8": "-vf format=yuva420p -c:v libvpx -auto-alt-ref 0 -deadline realtime -cpu-used 8", "mpeg2": "-c:v mpeg2video", "huff": "-c:v huffyuv"}
MKV_AUDIO = AUDIO | {"vorbis": "-c:a vorbis -strict -2 -ac 2", "mp2": "-c:a mp2", "dts": "-c:a dca -strict -2", "truehd": "-c:a truehd -strict -2 -ar 48000", "wavpack": "-c:a wavpack"} | {n: "-c:a pcm_" + n for n in ("u8", "s16le", "s16be", "s24le", "s32le", "f32le", "f64le", "mulaw")}
MKV_SHAPES = {"plain": "", "front": "-cues_to_front 1", "room": "-reserve_index_space 4096", "live": "-live 1", "short": "-cluster_time_limit 100", "small": "-cluster_size_limit 2000", "late": "-output_ts_offset 1.5", "nocrc": "-write_crc32 0"}
def make_mkv(d):
    os.makedirs(d, exist_ok=True); made = failed = 0
    with open(f"{d}/s.srt", "w") as f: f.write("1\n00:00:00,100 --> 00:00:01,000\nHi\n\n2\n00:00:01,200 --> 00:00:01,900\nThere\n")
    with open(f"{d}/ch.txt", "w") as f: f.write(";FFMETADATA1\ntitle=Hafen é漢\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1000\ntitle=One\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=1000\nEND=2000\ntitle=Two\n")
    def one(name, options, ext="mkv", more_in="", pipe=False):
        nonlocal made, failed
        path = f"{d}/{name}.{ext}"
        if not os.path.exists(path):
            c = f"nice ffmpeg -v error -y -f lavfi -i testsrc2=s=128x96:r=25:d=2 -f lavfi -i sine=440:d=2 {more_in} {options}".split()
            if pipe: ok = subprocess.run([*c, "-f", "matroska" if ext == "mkv" else "webm", "-"], stdout=open(path, "wb"), stderr=subprocess.DEVNULL).returncode == 0
            else: ok = subprocess.run([*c, path], capture_output=True).returncode == 0
            if not ok: failed += 1; print("not made:", name, ext); os.path.exists(path) and os.remove(path); return
        made += 1
    for v, vo in MKV_VIDEO.items():
        one(f"v-{v}", f"{vo} -c:a aac"); one(f"pipe-{v}", f"{vo} -c:a aac", pipe=True)
        if v in ("av1", "vp8", "vp9", "alpha", "alpha8"): one(f"v-{v}", f"{vo} -c:a libopus", "webm"); one(f"pipe-{v}", f"{vo} -c:a libopus", "webm", pipe=True)
    for a, ao in MKV_AUDIO.items(): one(f"a-{a}", f"-c:v libx264 -preset ultrafast {ao}"); one(f"only-{a}", f"-map 1:a -ac 2 {ao}")
    for a in ("opus", "vorbis"): one(f"only-{a}", f"-map 1:a -ac 2 {MKV_AUDIO[a]}", "webm")
    for (s, so), v in itertools.product(MKV_SHAPES.items(), ("h264", "h264i", "vp9")): one(f"s-{s}-{v}", f"{MKV_VIDEO[v]} -c:a libopus {so}"); v == "vp9" and one(f"s-{s}-{v}", f"{MKV_VIDEO[v]} -c:a libopus {so}", "webm")
    x = "-c:v libx264 -preset ultrafast -c:a aac"; subs = f"-i {d}/s.srt"
    for c in ("srt", "ass", "ssa", "webvtt"): one(f"subs-{c}", f"{x} -map 0:v -map 1:a -map 2:s -c:s {c} -metadata:s:s:0 language=fre -metadata:s:s:0 title=Styled -disposition:s:0 forced+hearing_impaired", "mkv", subs)
    one("subs-webvtt", "-c:v libvpx -deadline realtime -c:a libopus -map 0:v -map 1:a -map 2:s -c:s webvtt", "webm", subs)
    one("chapters", f"{x} -map 0:v -map 1:a -map_metadata 2 -attach {d}/ch.txt -metadata:s:t mimetype=text/plain", "mkv", f"-i {d}/ch.txt")
    one("two", "-map 0:v -map 1:a -map 1:a -map 0:v -c:v libx264 -preset ultrafast -c:a aac"); one("aspect", x + " -aspect 16:9 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv")
    one("timecode", x + " -timecode 01:02:03:04"); one("interlaced", x + " -flags +ildct+ilme -x264opts tff=1"); one("fast60", x + " -r 60000/1001")
    one("stereo", x + " -metadata:s:v:0 stereo_mode=left_right"); one("vfw", "-c:v msmpeg4v3 -c:a aac"); one("vfr", x + " -vf select=not(mod(n\\,3)) -fps_mode vfr")
    for turn in (90, 180, 270, 45):
        out = f"{d}/turn{turn}.mkv"
        if not os.path.exists(out): subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(turn), "-i", f"{d}/aspect.mkv", "-c", "copy", out], capture_output=True)
        made += os.path.exists(out)
    print(f"{made} films, {failed} not made")

PARENTS = {0x18538067, 0x1F43B675, 0x1654AE6B, 0x1549A966, 0x114D9B74, 0x1C53BB6B, 0x1941A469, 0x1043A770, 0x1254C367, 0x1A45DFA3, 0x4DBB, 0xA0, 0x75A1, 0xA6, 0xAE, 0xE0, 0xE1, 0x55B0, 0x55D0, 0x7670, 0x6D80, 0x6240, 0x5034, 0xBB, 0xB7, 0x61A7, 0x45B9, 0xB6, 0x80, 0x7373, 0x63C0, 0x67C8}
def elements(b):
    """Where the id, the size and the content of each element start, and where it ends."""
    out = []; todo = [(0, len(b))]
    while todo:
        at, end = todo.pop()
        while at < end:
            n = 9 - b[at].bit_length()
            if n > 4 or at + n >= end: break
            m = 9 - b[at + n].bit_length()
            if m > 8 or at + n + m > end: break
            size = int.from_bytes(b[at + n:at + n + m], "big") & (1 << 7 * m) - 1; inner = at + n + m
            stop = end if size == (1 << 7 * m) - 1 else min(inner + size, end)
            out.append((at, at + n, inner, stop))
            if int.from_bytes(b[at:at + n], "big") in PARENTS: todo.append((inner, stop))
            at = stop
    return out
def unpack(b):
    at = 0
    while at + 4 <= len(b): n = int.from_bytes(b[at:at + 4], "big"); yield b[at + 4:at + 4 + n]; at += 4 + n
def damage_mkv(d, out, n, seed):
    r = random.Random(seed); films = []
    for f in sorted(os.listdir(d)):
        if f.endswith((".mkv", ".webm", ".pack")):
            b = open(f"{d}/{f}", "rb").read()
            films += [(x, elements(x)) for x in (unpack(b) if f.endswith(".pack") else [b]) if len(x) < 60000]
    ids = sorted({x[a:s] for x, e in films for a, s, _, _ in e})
    with open(out, "wb") as o:
        for _ in range(n):
            b, spots = r.choice(films); b = bytearray(b)
            # From the end on, so that places before it stay right. Elements that aren't blocks count more.
            rare = [e for e in spots if e[3] - e[2] < 5000 and b[e[0]] not in (0xA3, 0xA1, 0xA0)]
            for a, s, i, e in sorted((r.choice(rare if rare and r.random() < .7 else spots) for _ in range(r.choice((1, 1, 2, 3, 8)))), reverse=True):
                e = min(e, len(b))
                if i > e or i >= len(b): continue
                what = r.randrange(12)
                if what == 0: b[a:s] = r.choice(ids)
                elif what == 1: b[s:i] = r.choice((b"\xff", b"\x01" + b"\xff" * 7, b"\x80", b"\x81", b"\x01" + b"\0" * 7, b"\x01\xff\xff\xff\xff\xff\xff\xfe", b"\x08\xff\xff\xff\xff", b"\0"))
                elif what == 2 and i > s: b[i - 1] = (b[i - 1] + r.choice((-8, -1, 1, 4, 8))) & 0xFF
                elif what in (3, 4) and e > i:
                    v = r.choice((b"\xff" * 8, b"\0" * 8, b"\x7f" + b"\xff" * 7, b"\x80" + b"\0" * 7, r.randbytes(8))); b[i:e] = v[:e - i] + b[i + 8:e]
                elif what == 5: b[i:e] = b""
                elif what == 6: b[a:a] = b[a:e]
                elif what == 7: del b[a:e]
                elif what == 8: at = r.randrange(a, max(e, a + 1)); at < len(b) and b.__setitem__(at, b[at] ^ 1 << r.randrange(8))
                elif what == 9: at = r.randrange(i, max(e, i + 1)); b[at:at] = r.randbytes(r.randrange(1, 40))
                elif what == 10: v = r.choice((b"\xff" * 8, b"\x01" + b"\0" * 7, r.randbytes(r.randrange(9)))); b[s:e] = bytes([0x80 | len(v)]) + v
                elif r.random() < .3: del b[max(a, 40):]
            o.write(struct.pack(">I", len(b)) + b)
def pack_mkv(source, out):
    b = open(source, "rb").read(); at = n = 0
    with open(out, "wb") as o:
        while at < len(b):
            line = b[at:b.index(b"\n", at)].split(); at += sum(map(len, line)) + len(line)
            if line[0] == b"film" and line[1].isdigit(): size = int(line[1]); o.write(struct.pack(">I", size) + b[at:at + size]); at += size; n += 1
    print(n, "films")
def times_mkv(out, n, seed):
    r = random.Random(seed)
    def number(): return r.choice((0, 1, 2, r.randrange(300), r.randrange(1 << 20), r.randrange(1 << 33), r.getrandbits(64), 1 << 63, (1 << 63) - 1, (1 << 64) - 1, (1 << 64) - r.randrange(1, 1 << 33), (1 << 63) + r.randrange(-1 << 33, 1 << 33)))
    def el(i, d):
        d = d if isinstance(d, bytes) else d.to_bytes(8, "big"); return i.to_bytes((i.bit_length() + 7) // 8, "big") + (1 << 56 | len(d)).to_bytes(8, "big") + d
    with open(out, "wb") as o:
        for _ in range(n):
            tick = r.choice((1, 2, 3, 7, 1000, 10**6, 10**6, 10**9, 41666666, 1 << 32, r.randrange(1, 1 << 32))); near = r.choice((0, 0, 0, (1 << 63) // tick, (1 << 64) // tick))
            def time(): return min(max(near + r.randrange(-3, 4), 0), (1 << 64) - 1) if r.random() < .4 else number()
            tracks = b""
            for t in (1, 2):
                e = el(0xD7, t) + el(0x83, t) + el(0x86, b"A_X")
                if r.random() < .6: e += el(0x23E383, r.choice((number() >> 8, 21333333, 41708333)))  # 256 of them have to fit in 64 bits
                if r.random() < .6: e += el(0x56AA, r.choice((number(), 6500000, tick // 2, tick // 2 + 1)))
                tracks += el(0xAE, e)
            body = el(0x1549A966, el(0x2AD7B1, tick)) + el(0x1654AE6B, tracks); cues = b""
            for _ in range(3):
                at = time(); c = el(0xE7, at); blocks = []
                for _ in range(4):
                    k = r.choice((1, 1, 2, 3, 5, 256)); head = bytes([0x80 | r.choice((1, 2))]) + struct.pack(">h", r.choice((0, 1, -1, 5, -32768, 32767)))
                    b = head + (b"\x80" + b"abc" if k == 1 else b"\x84" + bytes([k - 1]) + b"x" * k); blocks.append(len(c))
                    if r.random() < .5: c += el(0xA3, b)
                    else: c += el(0xA0, el(0xA1, b) + (el(0x9B, r.choice((number(), 20, 7))) if r.random() < .8 else b"") + (el(0xFB, 1) if r.random() < .2 else b"") + (el(0x75A2, number()) if r.random() < .2 else b""))
                cues += b"".join(el(0xBB, el(0xB3, min(at + r.choice((0, 0, 1, 5)), (1 << 64) - 1)) + el(0xB7, el(0xF7, t) + el(0xF1, len(body)) + (el(0xF0, r.choice(blocks)) if r.random() < .7 else b""))) for t in (1, 2) if r.random() < .8)
                body += el(0x1F43B675, c)
            # What it says about itself can come again, and be something else.
            if r.random() < .3: body += el(0x1549A966, el(0x2AD7B1, r.choice((1, 1000, 10**6, tick)))) + (el(0x1654AE6B, el(0xAE, el(0xD7, r.choice((1, 2, 3))) + el(0x83, 1) + el(0x86, b"A_Y") + el(0x23E383, 5000000))) if r.random() < .5 else b"")
            at = len(body); body += el(0x1C53BB6B, cues) if cues else b""
            b = el(0x1A45DFA3, el(0x4282, b"matroska")) + bytes.fromhex("1853806701FFFFFFFFFFFFFF")
            seek = el(0x114D9B74, el(0x4DBB, el(0x53AB, bytes.fromhex("1C53BB6B")) + el(0x53AC, at))); o_ = b + body + seek
            o.write(struct.pack(">I", len(o_)) + o_)

MPEG_VIDEO = {"mpeg2": "-c:v mpeg2video -b:v 400k", "mpeg2i": "-c:v mpeg2video -b:v 400k -flags +ildct+ilme -top 1", "mpeg2b": "-c:v mpeg2video -b:v 400k -bf 2 -g 12", "mpeg1": "-c:v mpeg1video -b:v 400k -bf 2", "h264": "-c:v libx264 -preset ultrafast",
              "h264b": "-c:v libx264 -preset fast -bf 3 -g 10", "h264i": "-c:v libx264 -preset ultrafast -x264opts tff=1", "hevc": "-c:v libx265 -preset ultrafast -x265-params log-level=error:keyint=10", "mpeg4": "-c:v mpeg4", "none": "-vn"}
MPEG_AUDIO = {"mp2": "-c:a mp2", "mp2low": "-c:a mp2 -ar 24000 -b:a 64k", "mp3": "-c:a libmp3lame", "mp3low": "-c:a libmp3lame -ar 11025 -ac 1", "aac": "-c:a aac", "latm": "-c:a aac -mpegts_flags latm", "ac3": "-c:a ac3", "ac3six": "-c:a ac3 -ac 6 -ar 44100", "eac3": "-c:a eac3 -b:a 128k", "dts": "-c:a dca -strict -2",
              "truehd": "-c:a truehd -strict -2", "opus": "-c:a libopus", "bluray": "-c:a pcm_bluray", "dvd": "-c:a pcm_dvd", "two": "-map 0:v -map 1:a -map 1:a -c:a:0 ac3 -c:a:1 mp2 -metadata:s:a:0 language=fre -metadata:s:a:1 language=ger", "none": "-an"}
MPEG_FILES = {"ts": "-f mpegts", "m2ts": "-f mpegts -mpegts_m2ts_mode 1", "vob": "-f vob", "dvd": "-f dvd", "mpg": "-f mpeg", "mpg2": "-f mpeg -b:a 192k", "svcd": "-f svcd"}
def make_mpeg(d):
    os.makedirs(d, exist_ok=True); made = failed = 0
    def one(name, options):
        nonlocal made, failed
        path = f"{d}/{name}"
        if not os.path.exists(path):
            ok = subprocess.run(f"nice ffmpeg -v error -y -f lavfi -i testsrc2=s=128x96:r=25:d=1.2 -f lavfi -i sine=440:d=1.2:r=48000 {options} {path}".split(), capture_output=True).returncode == 0
            if not ok or not os.path.getsize(path): failed += 1; os.path.exists(path) and os.remove(path); return
        made += 1
    for (f, fo), (v, vo), (a, ao) in itertools.product(MPEG_FILES.items(), MPEG_VIDEO.items(), MPEG_AUDIO.items()):
        if (v, a) != ("none", "none") and not (v == "none" and a == "two") and (v in ("mpeg2", "h264", "none") or a in ("mp2", "ac3")): one(f"{v}-{a}.{f}", f"{vo} {ao} {fo}")
    # Times start again after 95,443.7 s.
    for v in ("mpeg2b", "h264b"):
        for f in ("ts", "mpg", "m2ts"): one(f"wrap-{v}.{f}", f"{MPEG_VIDEO[v]} -c:a mp2 -output_ts_offset 95443.2 {MPEG_FILES[f]}")
    one("programs.ts", "-map 0:v -map 1:a -c:v mpeg2video -c:a mp2 -program title=A:program_num=7:st=0 -program title=B:program_num=9:st=1 -f mpegts"); one("often.ts", "-c:v mpeg2video -c:a mp2 -pat_period 0.01 -f mpegts"); one("eia.ts", "-c:v mpeg2video -c:a ac3 -mpegts_flags system_b -f mpegts")
    for f in ("mpeg2-mp2", "h264-aac"):
        b = open(f"{d}/{f}.ts", "rb").read(); open(f"{d}/{f}.204.ts", "wb").write(b"".join(b[i:i + 188] + bytes(16) for i in range(0, len(b), 188)))
    print(f"{made} films, {failed} not made")

def mpeg_sum(d):
    x = 0xFFFFFFFF
    for b in d:
        x ^= b << 24
        for _ in range(8): x = (x << 1 ^ 0x04C11DB7 if x & 0x80000000 else x << 1) & 0xFFFFFFFF
    return x
def damage_mpeg(d, out, n, seed):
    r = random.Random(seed); films = [open(f"{d}/{f}", "rb").read() for f in sorted(os.listdir(d))]; films = [b for b in films if len(b) < 150000]
    def grid(b): return next(((size, sync) for size, sync in ((188, 0), (192, 4), (204, 0)) if len(b) > 5 * size and all(b[sync + k * size] == 0x47 for k in range(5))), None)
    with open(out, "wb") as o:
        for _ in range(n):
            b = bytearray(r.choice(films)); g = grid(b)
            if r.random() < .3: del b[r.randrange(1000, len(b)):]
            for _ in range(r.choice((1, 1, 2, 4, 10, 40))):
                if len(b) < 1000: break
                what = r.randrange(10)
                if g:
                    size, sync = g; at = r.randrange(len(b) // size - 1) * size; p = at + sync
                    if what < 2:
                        # A table that says something else, with a sum that is right.
                        tables = [k for k in range(sync, min(len(b), 400 * size) - 188, size) if b[k + 1] & 0x5F in (0x40, 0x50) and b[k + 2] == 0 and b[k + 3] & 0x30 == 0x10 and b[k + 4] == 0 and b[k + 5] in (0, 2)]
                        if tables:
                            k = r.choice(tables[:4]) + 5; m = 3 + ((b[k + 1] & 15) << 8 | b[k + 2])
                            if 12 < m < 180:
                                for _ in range(r.choice((1, 1, 3))): b[r.randrange(k + 5, k + m - 4)] = r.choice((0, 2, 5, 6, 0x0F, 0x1B, 0x24, 0x59, 0x81, 0x87, 0xFF, 0x0A, 3, 0x0B, 0x20, 0xC2, 0x85, 0xA0, r.randrange(256)))
                                if r.random() < .5: b[k + 5] = b[k + 5] & 0xC1 | r.randrange(32) << 1
                                if r.random() < .3: b[k + m - 4:k + m] = b"\0" * 4; m = min(m + r.randrange(-4, 30), 178); b[k + 1] = 0xB0; b[k + 2] = m - 3
                                if m > 12: b[k + m - 4:k + m] = mpeg_sum(b[k:k + m - 4]).to_bytes(4, "big")
                    elif what == 2: b[p + r.randrange(6)] ^= 1 << r.randrange(8)
                    elif what == 3: del b[at:at + size]
                    elif what == 4: b[at:at] = b[at:at + size]
                    elif what == 5: b[at:at] = r.choice((b"\x47", b"\x11")) * r.randrange(1, 800)
                    elif what == 6: b[p + 4] = r.randrange(256); b[p + 3] |= 0x20
                    elif what == 7: at = r.randrange(len(b)); del b[at:at + r.randrange(1, 500)]
                    elif what == 8: other = r.randrange(len(b) // size - 1) * size; b[at:at + size], b[other:other + size] = b[other:other + size], b[at:at + size]
                if not g or what == 9:
                    # At a start code: another kind, length or time, or another place.
                    at = b.find(b"\0\0\1", r.randrange(len(b) - 100))
                    if at < 0 or at + 40 > len(b): continue
                    kind = r.randrange(8)
                    if kind == 0: b[at + 3] = r.choice((0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xC0, 0xE0, 0xB9, 0xFD, 0, 1, 0xB3, 0xB5, 0xB8, 0x65, r.randrange(256)))
                    elif kind == 1: b[at + r.randrange(3, 24)] = r.choice((0, 0xFF, 0x80, 0x0F, 0x21, 0x31, 0x40, r.randrange(256)))
                    elif kind == 2: b[at + 4:at + 6] = r.randbytes(2)
                    elif kind == 3: del b[at:at + r.randrange(1, 30)]
                    elif kind == 4: b[at:at] = r.randbytes(r.randrange(1, 60))
                    elif kind == 5: b[at:at] = b[at:at + r.randrange(4, 3000)]
                    elif kind == 6: b[at + 9:at + 14] = r.randbytes(5)
                    # A map that names the streams.
                    else: m = b"".join(bytes((r.choice((2, 3, 6, 0x0F, 0x1B, 0x81, 0x80, r.randrange(256))), r.choice((0xE0, 0xC0, 0xBD, 0xC1)), 0, r.choice((0, 0, 2)))) for _ in range(r.randrange(5))); m = b"\xE0\xFF" + bytes((0, r.choice((0, 0, 1, 9)))) + struct.pack(">H", len(m) + r.choice((0, 0, 4))) + m + bytes(4); b[at:at] = b"\0\0\1\xBC" + struct.pack(">H", len(m)) + m
            o.write(struct.pack(">I", len(b)) + b)

if sys.argv[1] == "mkv": make_mkv(sys.argv[2])
elif sys.argv[1] == "mpeg": make_mpeg(sys.argv[2])
elif sys.argv[1] == "mpegdamage": damage_mpeg(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
elif sys.argv[1] == "mkvdamage": damage_mkv(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
elif sys.argv[1] == "mkvpack": pack_mkv(sys.argv[2], sys.argv[3])
elif sys.argv[1] == "mkvtimes": times_mkv(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
elif sys.argv[1] == "damage": damage(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
else: make(sys.argv[1])
