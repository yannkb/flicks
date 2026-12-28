#!/usr/bin/env python3
"""films.py DIR: small films of every kind ffmpeg can write to MP4 and MOV, to hold the two readers against each other.
films.py damage DIR OUT N SEED: N damaged copies of them in one file, each after its length in 4 bytes."""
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

if sys.argv[1] == "damage": damage(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
else: make(sys.argv[1])
