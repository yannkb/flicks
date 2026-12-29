"""Makes films for the comparison of hardware decoders: `hardware.py films FOLDER` makes some with ffmpeg, then
`hardware.py whole|damaged|settings OUT SEED COUNT FILE.mp4...` writes the records: with `settings`, only those are
damaged, and only the smallest picture follows.

Each record comes after its length in 4 bytes: a byte that says what it is, then its content. 0 starts a film: the codec
(0 H.264, 1 H.265), how to open it (0 to encode it again, 1 to 3 the same with colours of the file, 4 to play it), three
numbers for the colours, and `avcC` or `hvcC`. 1 is a picture: its time in 8 bytes, then its content. 2 is the end.
"""

import json
import random
import struct
import subprocess
import sys
from pathlib import Path

FILMS = {
    "a8": "-s 318x242 -c:v libx264 -x264-params bframes=3:keyint=24:min-keyint=24:scenecut=0",
    "aopen": "-s 318x242 -c:v libx264 -x264-params open-gop=1:bframes=3:keyint=12:min-keyint=12:scenecut=0",
    "afull": "-s 64x64 -pix_fmt yuvj420p -c:v libx264 -x264-params bframes=5:b-pyramid=normal:ref=4",
    "abase": "-s 176x144 -c:v libx264 -profile:v baseline -g 10",
    "aslices": "-s 320x180 -c:v libx264 -x264-params slices=4:keyint=15",
    "ahd": "-s 1920x1080 -frames:v 20 -c:v libx264",
    "ainter": "-s 320x240 -c:v libx264 -flags +ildct+ilme -x264-params tff=1",
    "a10": "-s 320x240 -pix_fmt yuv420p10le -c:v libx264",
    "a444": "-s 320x240 -pix_fmt yuv444p -c:v libx264",
    "asar": "-s 320x240 -vf setsar=4/3 -c:v libx264 -colorspace smpte170m -color_primaries smpte170m -color_trc smpte170m",
    "h8": "-s 318x242 -c:v libx265 -tag:v hvc1 -x265-params bframes=3:keyint=24:min-keyint=24:scenecut=0",
    "hopen": "-s 64x64 -c:v libx265 -tag:v hvc1 -x265-params open-gop=1:bframes=4:keyint=10:min-keyint=10:scenecut=0",
    "h10": "-s 318x242 -pix_fmt yuv420p10le -c:v libx265 -tag:v hvc1 -x265-params bframes=3:keyint=24:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:hdr10=1",
    "h10full": "-s 320x180 -pix_fmt yuv420p10le -c:v libx265 -tag:v hvc1 -x265-params range=full:keyint=12:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
    "hhd": "-s 1920x1080 -frames:v 20 -pix_fmt yuv420p10le -c:v libx265 -tag:v hvc1",
    "h444": "-s 320x240 -pix_fmt yuv444p -c:v libx265 -tag:v hvc1",
    "h12": "-s 320x240 -pix_fmt yuv420p12le -c:v libx265 -tag:v hvc1",
    "hvt": "-s 640x360 -c:v hevc_videotoolbox -tag:v hvc1 -b:v 1M",
    "avt": "-s 640x360 -c:v h264_videotoolbox -b:v 1M",
}


def films(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, options in FILMS.items():
        o = options.split()
        count = [] if "-frames:v" in o else ["-frames:v", "48"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=rate=24", *count, *o, str(folder / f"{name}.mp4")], check=True)


def bytes_of(dump):
    """What `ffprobe -show_data` prints of bytes."""
    return b"".join(bytes.fromhex(line[10:50].replace(" ", "")) for line in dump.splitlines() if line)


def read(path):
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_streams", "-show_packets", "-show_data", "-of", "json", path], check=True, capture_output=True).stdout)
    s = p["streams"][0]
    return int(s["codec_name"] == "hevc"), bytes_of(s["extradata"]), [(x["pts"], bytes_of(x["data"])) for x in p["packets"]]


def record(kind, body=b""):
    return struct.pack(">IB", len(body) + 1, kind) + body


def write(out, codec, how, colors, config, pictures):
    out.append(record(0, struct.pack(">BBHHH", codec, how, *colors) + config))
    for pts, d in pictures:
        out.append(record(1, struct.pack(">q", pts) + d))
    out.append(record(2))


def flip(r, d, n):
    d = bytearray(d)
    for _ in range(n):
        if d:
            d[r.randrange(len(d))] ^= 1 << r.randrange(8) if r.random() < 0.7 else r.randrange(256)
    return bytes(d)


def split(d):
    out, at = [], 0
    while at + 4 <= len(d):
        n = int.from_bytes(d[at : at + 4], "big")
        out.append(d[at + 4 : at + 4 + n])
        at += 4 + n
    return out


def join(units):
    return b"".join(struct.pack(">I", len(u)) + u for u in units)


def damage(r, codec, config, pictures):
    """One of the ways a film can be wrong. Some are still right."""
    p = list(pictures)
    n = len(p)
    way = r.randrange(13)
    i = r.randrange(n)
    if way == 0:
        config = flip(r, config, r.randint(1, 4))
    elif way == 1:
        config = config[: r.randrange(len(config))]
    elif way == 2:
        for _ in range(r.randint(1, 5)):
            i = r.randrange(n)
            p[i] = (p[i][0], flip(r, p[i][1], r.randint(1, 8)))
    elif way == 3:
        p[i] = (p[i][0], p[i][1][: r.randrange(len(p[i][1]) + 1)])
    elif way == 4:
        del p[i : i + r.randint(1, 5)]
    elif way == 5:
        p = p[i:]
    elif way == 6:
        end = b"\0\0\0\3\x48\1\x80" if codec else b"\0\0\0\1\x0a"
        if r.random() < 0.5:
            p[i] = (p[i][0], p[i][1] + end)
        else:
            p.insert(i, (r.choice([0, 1 << 62, p[i][0]]), end))
    elif way == 7:
        for _ in range(r.randint(1, 4)):
            i = r.randrange(n)
            p[i] = (r.choice([p[i - 1][0], -p[i][0], r.randrange(-(1 << 63), 1 << 63), p[i][0] + r.randint(-3000, 3000)]), p[i][1])
    elif way == 8:
        j = r.randrange(n)
        p[i], p[j] = p[j], p[i]
    elif way == 9:
        u = split(p[i][1]) or [b""]
        k = r.randrange(len(u))
        u = r.choice([u[:k] + u[k + 1 :], u + [u[k]], u[::-1], u + [b""], [x[: r.randint(1, 60)] for x in u]])
        p[i] = (p[i][0], join(u))
    elif way == 10:
        k = r.choice([1, 2, 3])
        config = config.ljust(23, b"\0")
        config = config[:4] + bytes([config[4] & 0xFC | k - 1]) + config[5:] if not codec else config[:21] + bytes([config[21] & 0xFC | k - 1]) + config[22:]
        if k != 3 or r.random() < 0.5:
            p = [(t, b"".join(len(x).to_bytes(k, "big") + x for x in split(d) if len(x) < 1 << 8 * k)) for t, d in p]
    elif way == 11:
        a = split(config[6:] if not codec else config[23:])
        p[i] = (p[i][0], join([bytes([0x67, r.randrange(256)]) if not codec else bytes([0x42, 1, r.randrange(256)])] + a[:1]) + p[i][1])
    else:
        p = p[r.randrange(n) :] + p[: r.randrange(n)]
    return config, p


def main():
    if sys.argv[1] == "films":
        return films(Path(sys.argv[2]))
    r = random.Random(int(sys.argv[3]))
    count = int(sys.argv[4])
    all_films = [read(f) for f in sys.argv[5:]]
    out = []
    if sys.argv[1] == "whole":
        for codec, config, p in all_films:
            for how, colors in ((4, (0, 0, 0)), (0, (0, 0, 0)), (1, (2, 2, 6)), (2, (9, 16, 9)), (3, (1, 2, 300)), (1, (256, 1, 1)), (3, (1, 1, 1))):
                write(out, codec, how, colors, config, p)
    elif sys.argv[1] == "settings":
        for _ in range(count):
            codec, config, p = r.choice(all_films)
            at = r.random()
            config = flip(r, config, r.randint(1, 3)) if at < 0.9 else config[: r.randrange(len(config))] if at < 0.95 else config + bytes(r.randrange(256) for _ in range(r.randrange(9)))
            write(out, codec, 0, (0, 0, 0), config or b"\1", [min(p, key=lambda x: len(x[1]))])
    else:
        small = [f for f in all_films if sum(len(d) for _, d in f[2]) < 300_000]
        for _ in range(count):
            codec, config, p = r.choice(small)
            for _ in range(r.choice([1, 1, 2])):
                if p and config:
                    config, p = damage(r, codec, config, p)
            write(out, codec, 4 if r.random() < 0.7 else r.randrange(4), (r.choice([1, 2, 9]), r.choice([1, 2, 16, 18]), r.choice([1, 2, 6, 9])), config or b"\1", p)
    Path(sys.argv[2]).write_bytes(b"".join(out))


main()
