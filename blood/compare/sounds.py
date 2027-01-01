"""Makes sounds for the comparison of decoders: `sounds.py aac OUT SEED COUNT [FILE.aac...]`, or `ac3` with its files,
or `opus` with Ogg files and those of the standard's test (`.bit`).

What it writes is a list of records, each after its length in 4 bytes: a byte that says what it is, then its content.
0 is a configuration for a new decoder, 1 a frame for it, 2 a whole ADTS or AC-3 file, 3 nothing: the decoder forgets the
frame before. For Opus: 0 is a head for a new decoder, 1 a packet for it, 2 the head that MP4 has.
"""

import random
import re
import struct
import sys
from pathlib import Path


def record(kind, body):
    return struct.pack(">IB", len(body) + 1, kind) + bytes(body)


class Bits:
    def __init__(self):
        self.s = []

    def put(self, v, n):
        if n:
            self.s.append(format(v & (1 << n) - 1, f"0{n}b"))

    def done(self):
        s = "".join(self.s)
        s += "0" * (-len(s) % 8)
        return int("1" + s, 2).to_bytes(len(s) // 8 + 1, "big")[1:] if s else b""


def damage(r, d):
    d = bytearray(d)
    for _ in range(r.choice([1, 1, 1, 2, 4, 12])):
        at = r.randrange(len(d)) if d else 0
        what = r.randrange(6)
        if what < 3 and d:
            d[at] ^= 1 << r.randrange(8)
        elif what == 3 and d:
            d[at] = r.randrange(256)
        elif what == 4:
            del d[at:]
        elif what == 5:
            d[at:at] = r.randbytes(r.randrange(1, 9))
    return bytes(d)


# AAC: frames that use every part of the syntax, which no encoder does.

SOURCE = Path(__file__).parents[2] / "crates/aac/src"


def aac_books():
    t = (SOURCE / "huffman_tables.rs").read_text()
    books = [
        [(int(a, 16), int(b)) for a, b in re.findall(r"\((0x[0-9a-f]+), (\d+)\)", body)]
        for body in re.findall(r"static \w+: \[\(u32, u8\); \d+\] = \[(.*?)\n\];", t, re.S)
    ]
    t = (SOURCE / "tables.rs").read_text()
    bands = {
        n: [int(x) for x in re.findall(r"\d+", body)]
        for n, body in re.findall(r"const (SWB_\w+): &\[u16\] = &\[(.*?)\];", t, re.S)
    }
    return books, bands


class Aac:
    def __init__(self, r):
        self.r = r
        self.books, bands = aac_books()
        assert len(self.books) == 12
        pick = lambda kind, names: [bands[next(k for k in bands if kind in k and k.endswith("_" + n))] for n in names]
        self.long = pick("LONG", "96 96 64 48 48 32 24 24 16 16 16 8 8".split())
        self.short = pick("SHORT", "96 96 96 48 48 48 24 24 16 16 16 8 8".split())

    def cut(self, o, rate):
        r = self.r
        o.put(0, 1)
        shape = r.choice([0, 0, 1, 2, 2, 3])
        o.put(shape, 2)
        o.put(r.randrange(2), 1)
        bands = (self.short if shape == 2 else self.long)[rate]
        most = len(bands) - 1
        n = r.choice([most, r.randint(0, most)])
        lengths = [1]
        if shape == 2:
            o.put(n, 4)
            for _ in range(7):
                same = r.randrange(2)
                o.put(same, 1)
                if same:
                    lengths[-1] += 1
                else:
                    lengths.append(1)
        else:
            o.put(n, 6)
            o.put(0, 1)
        return shape == 2, bands, n, lengths

    def filters(self, o, short):
        r = self.r
        for _ in range(8 if short else 1):
            n = r.randrange(2 if short else 4)
            o.put(n, 1 if short else 2)
            if not n:
                continue
            fine = r.randrange(2)
            o.put(fine, 1)
            for _ in range(n):
                o.put(r.randrange(16 if short else 40), 4 if short else 6)
                order = r.randint(0, 7 if short else 12)
                o.put(order, 3 if short else 5)
                if order:
                    o.put(r.randrange(2), 1)
                    less = r.randrange(2)
                    o.put(less, 1)
                    for _ in range(order):
                        # Not all large, or it grows without end.
                        v = r.choice([0, 0, 1, -1, 1, r.randrange(16)])
                        o.put(v, 3 + fine - less)

    def channel(self, o, rate, cut, right):
        r = self.r
        loud = r.randint(90, 180)
        o.put(loud, 8)
        short, bands, n, lengths = cut or self.cut(o, rate)
        width = 3 if short else 5
        kinds = []
        some = r.choice([range(12), [r.randrange(1, 12)], [11, 13, 0, 5], [13], [0, 0, 0, 1]])
        for _ in lengths:
            b, row = 0, []
            while b < n:
                kind = r.choice([14, 15]) if right and cut and r.random() < 0.25 else r.choice(some)
                many = r.randint(0 if r.random() < 0.05 else 1, n - b)
                o.put(kind, 4)
                left = many
                while left >= (1 << width) - 1:
                    o.put((1 << width) - 1, width)
                    left -= (1 << width) - 1
                o.put(left, width)
                row += [kind] * many
                b += many
            kinds.append(row)
        scale, first = loud, True
        for row in kinds:
            for kind in row:
                if kind == 0:
                    continue
                if kind == 13 and first:
                    o.put(256 + r.randint(-60, 60), 9)
                    first = False
                    continue
                d = r.choice([0, 0, 0, 1, -1, 2, r.randint(-60, 60) if r.random() < 0.05 else -2])
                if kind < 12:
                    if not 60 <= scale + d <= 200:
                        d = 0
                    scale += d
                o.put(*self.books[0][d + 60])
        pulse = not short and r.random() < 0.2
        o.put(pulse, 1)
        if pulse:
            count = r.randrange(4)
            o.put(count, 2)
            near = r.random() < 0.3
            o.put(0 if near else r.randrange(len(bands) // 2), 6)
            for _ in range(count + 1):
                o.put(0 if near else r.randrange(32), 5)
                o.put(r.randrange(16), 4)
        shaped = r.random() < 0.4
        o.put(shaped, 1)
        if shaped:
            self.filters(o, short)
        o.put(0, 1)
        for row, length in zip(kinds, lengths):
            for b, kind in enumerate(row):
                if not 0 < kind < 12:
                    continue
                each = 4 if kind <= 4 else 2
                for _ in range(length * (bands[b + 1] - bands[b]) // each):
                    book = self.books[kind]
                    code = r.randrange(len(book))
                    o.put(*book[code])
                    if kind in (1, 2, 5, 6):
                        continue
                    steps = {3: 3, 4: 3, 7: 8, 8: 8, 9: 13, 10: 13, 11: 17}[kind]
                    values = []
                    for _ in range(each):
                        values.append(code % steps)
                        code //= steps
                    values.reverse()
                    for v in values:
                        if v:
                            o.put(r.randrange(2), 1)
                    if kind == 11:
                        for v in values:
                            if v == 16:
                                more = r.choice([0, 0, 0, 1, 2, r.randrange(9)])
                                o.put((1 << more + 1) - 2, more + 1)
                                o.put(r.choice([-1, r.randrange(1 << more + 4)]), more + 4)

    def program(self, o, layout, comment):
        o.put(0, 4)
        o.put(1, 2)
        o.put(4, 4)
        for part in "front side back low".split():
            o.put(len(layout[part]), 2 if part == "low" else 4)
        o.put(1, 3)
        o.put(1, 4)
        o.put(0b100, 1)
        o.put(1, 1)
        o.put(5, 4)
        o.put(0, 1)
        for part in "front side back".split():
            for pair, tag in layout[part]:
                o.put(pair, 1)
                o.put(tag, 4)
        for _, tag in layout["low"]:
            o.put(tag, 4)
        o.put(3, 4)
        o.put(0b10010, 5)
        o.put(0, -sum(map(len, o.s)) % 8)
        o.put(len(comment), 8)
        for c in comment:
            o.put(c, 8)

    def sound(self, frames):
        r = self.r
        rate = r.randrange(13)
        channels = r.choice([1, 2, 2, 2, 3, 4, 5, 6, 7, 11, 12, 0, 0])
        low, one, two = 3, 0, 1
        usual = {
            1: [one], 2: [two], 3: [one, two], 4: [one, two, one], 5: [one, two, two], 6: [one, two, two, low],
            7: [one, two, two, two, low], 11: [one, two, two, one, low], 12: [one, two, two, two, low],
        }  # fmt: skip
        o = Bits()
        o.put(2, 5)
        if r.random() < 0.1:
            o.put(15, 4)
            hz = r.choice([44100, 7000, 13856, 13855, 100000, r.randrange(1 << 24)])
            o.put(hz, 24)
            rate = sum(hz < x for x in [92017, 75132, 55426, 46009, 37566, 27713, 23004, 18783, 13856, 11502, 9391])
        else:
            o.put(rate, 4)
        o.put(channels, 4)
        o.put(0, 1)
        delay = r.randrange(2)
        o.put(delay, 1)
        o.put(0, 14 * delay)
        o.put(0, 1)
        layouts = []
        if channels == 0:
            for _ in range(2):
                layouts.append(
                    {p: [(p != "low" and r.randrange(2), r.randrange(4)) for _ in range(r.randrange(3))] for p in "front side back low".split()}
                )
            if r.random() < 0.05:
                # More channels than a frame can change to.
                layouts[1] = {p: [(p != "low", i % 16) for i in range(3 if p == "low" else 15)] for p in "front side back low".split()}
            self.program(o, layouts[0], b"")
        yield record(0, o.done())
        now = 0
        for f in range(frames):
            o = Bits()
            if channels == 0:
                last, now = now, r.randrange(2) if r.random() < 0.3 else now
                if f == 0 or now != last or r.random() < 0.7:
                    o.put(5, 3)
                    self.program(o, layouts[now], b"flicks"[: r.randrange(3)])
                l = layouts[now]
                parts = [(two if pair else one, tag) for p in "front side back".split() for pair, tag in l[p]] + [(low, tag) for _, tag in l["low"]]
            else:
                parts = [(p, i) for i, p in enumerate(usual[channels])]
            if r.random() < 0.2:
                r.shuffle(parts)
            for part, tag in parts:
                if channels == 0 and r.random() < 0.05:
                    # Too late to change the channels.
                    o.put(5, 3)
                    self.program(o, r.choice(layouts), b"")
                if r.random() < 0.1:
                    n = r.choice([0, 1, 3, 14, 15, 40])
                    if n == 14 and r.randrange(2):
                        # The other way to say 14.
                        o.put(6, 3)
                        o.put(15, 4)
                        o.put(0, 8 + 8 * 14)
                    o.put(6, 3)
                    o.put(min(n, 15), 4)
                    if n >= 15:
                        o.put(n - 14, 8)
                    for _ in range(n):
                        o.put(r.randrange(256), 8)
                if r.random() < 0.1:
                    n, align = r.choice([0, 2, 254, 255, 300]), r.randrange(2)
                    o.put(4, 3)
                    o.put(0, 4)
                    o.put(align, 1)
                    o.put(min(n, 255), 8)
                    if n >= 255:
                        o.put(n - 255, 8)
                    if align:
                        o.put(0, -sum(map(len, o.s)) % 8)
                    o.put(0, 8 * n)
                o.put(part, 3)
                o.put(tag, 4)
                if part != two:
                    self.channel(o, rate, None, False)
                    continue
                shared = r.random() < 0.8
                o.put(shared, 1)
                cut = None
                if shared:
                    cut = self.cut(o, rate)
                    sums = r.randrange(3)
                    o.put(sums, 2)
                    if sums == 1:
                        for _ in range(cut[2] * len(cut[3])):
                            o.put(r.randrange(2), 1)
                self.channel(o, rate, cut, False)
                self.channel(o, rate, cut, True)
            o.put(7, 3)
            yield record(1, o.done())


def split_adts(d):
    at = 0
    while at + 7 <= len(d):
        n = (d[at + 3] & 3) << 11 | d[at + 4] << 3 | d[at + 5] >> 5
        yield d[at : at + (7 if d[at + 1] & 1 else 9)], d[at + (7 if d[at + 1] & 1 else 9) : at + n]
        at += n


def aac(out, seed, count, files):
    r = random.Random(seed)
    make = Aac(r)
    real = [list(split_adts(Path(f).read_bytes())) for f in files]
    with open(out, "wb") as o:
        for f in files:
            o.write(record(2, Path(f).read_bytes()))
        for i in range(count):
            made = list(make.sound(6))
            o.writelines(made)
            # The same again, damaged. A frame that is whole follows, to see what the decoder has kept.
            config, *frames = [x[5:] for x in made]
            o.write(record(0, config if r.random() < 0.8 else damage(r, config)))
            for x in frames:
                o.write(record(1, damage(r, x) if r.random() < 0.6 else x))
                if r.random() < 0.1:
                    o.write(record(3, b""))
            if real:
                frames = r.choice(real)
                at = r.randrange(max(1, len(frames) - 6))
                head = frames[at][0]
                rate, channels = head[2] >> 2 & 15, (head[2] & 1) << 2 | head[3] >> 6
                o.write(record(0, bytes([2 << 3 | rate >> 1, (rate & 1) << 7 | channels << 3])))
                for _, x in frames[at : at + 6]:
                    o.write(record(1, damage(r, x) if r.random() < 0.6 else x))
                o.write(record(2, damage(r, b"".join(a + b for a, b in frames[at : at + 4]))))
            o.write(record(0, r.randbytes(r.randrange(24))))
            o.write(record(1, r.randbytes(r.randrange(200))))


# AC-3 and E-AC-3. Only the last block of a frame has lines with numbers in them, as how many bits they take isn't known
# here; the lines of the blocks before are all too quiet to be stored.

KBPS = [32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640]
FULL = [2, 1, 2, 3, 3, 4, 4, 5]
LOW, SHARED = 5, 6


def ac3_size(rate, code):
    kbps = KBPS[code >> 1]
    return 2 * [kbps * 2, kbps * 96000 // 44100 + (code & 1), kbps * 3][rate]


class Ac3:
    def __init__(self, r):
        self.r = r
        # Whether a channel that isn't used may have kept a ratio, which counts when there should be none.
        self.kept = False

    def some(self, o, n, chance=0.2):
        """A bit, and if it is set `n` more."""
        on = self.r.random() < chance
        o.put(on, 1)
        if on:
            o.put(self.r.randrange(1 << n), n)

    def bits(self, o, n):
        o.put(self.r.randrange(1 << n) if n else 0, n)

    def more(self, o):
        n = self.r.randrange(6)
        on = self.r.random() < 0.1
        o.put(on, 1)
        if on:
            o.put(n, 6)
            o.put(self.r.randrange(1 << 8 * (n + 1)), 8 * (n + 1))

    def info(self, o, mode, low, code, rate, version):
        self.bits(o, 16)
        o.put(rate, 2)
        o.put(code, 6)
        o.put(version, 5)
        self.bits(o, 3)
        o.put(mode, 3)
        self.bits(o, (2 if mode & 1 and mode != 1 else 0) + (2 if mode & 4 else 0) + (2 if mode == 2 else 0))
        o.put(low, 1)
        for _ in range(2 if mode == 0 else 1):
            self.bits(o, 5)
            for n in (8, 8, 7):
                self.some(o, n)
        self.bits(o, 2)
        self.some(o, 14)
        self.some(o, 14)
        self.more(o)

    def extended_info(self, o, kind, program, words, rate, code, mode, low, version):
        r = self.r
        o.put(kind, 2)
        o.put(program, 3)
        o.put(words - 1, 11)
        o.put(rate, 2)
        o.put(code, 2)
        o.put(mode, 3)
        o.put(low, 1)
        o.put(version, 5)
        self.bits(o, 5)
        self.some(o, 8)
        if mode == 0:
            self.bits(o, 5)
            self.some(o, 8)
        if kind == 1:
            self.some(o, 16)
        blocks = 6 if rate == 3 else [1, 2, 3, 6][code]
        mixing = r.random() < 0.3
        o.put(mixing, 1)
        if mixing:
            self.bits(o, (2 if mode > 2 else 0) + (6 if mode > 2 and mode & 1 else 0) + (6 if mode & 4 else 0))
            if low:
                self.some(o, 5)
            if kind == 0:
                for _ in range(3 if mode == 0 else 2):
                    self.some(o, 6)
                how = r.randrange(4)
                o.put(how, 2)
                if how == 3:
                    n = r.randrange(4)
                    o.put(n, 5)
                    self.bits(o, 8 * (n + 2))
                else:
                    self.bits(o, [0, 5, 12][how])
                for _ in range([2, 1, 0, 0, 0, 0, 0, 0][mode]):
                    self.some(o, 14)
                on = r.randrange(2)
                o.put(on, 1)
                if on and blocks == 1:
                    self.bits(o, 5)
                elif on:
                    for _ in range(blocks):
                        self.some(o, 5)
        about = r.random() < 0.3
        o.put(about, 1)
        if about:
            self.bits(o, 5 + (4 if mode == 2 else 0) + (2 if mode >= 6 else 0))
            for _ in range(2 if mode == 0 else 1):
                self.some(o, 8)
            if rate < 3:
                self.bits(o, 1)
        if kind == 0 and blocks != 6:
            self.bits(o, 1)
        if kind == 2:
            if blocks == 6:
                self.bits(o, 6)
            else:
                self.some(o, 6)
        self.more(o)
        return blocks

    def plan(self, o, kind, mode, low, blocks, words):
        """What E-AC-3 says for all blocks."""
        r, full = self.r, FULL[mode]
        p = {}
        each, hybrid = True, False
        if blocks == 6:
            each, hybrid = r.random() < 0.6, r.random() < 0.3
            o.put(each, 1)
            o.put(hybrid, 1)
        p["ratios"] = r.randrange(3) if blocks == 1 else 1 if self.kept else r.choice([1, 2])
        self.kept = self.kept and p["ratios"] != 1
        o.put(p["ratios"], 2)
        soft = r.random() < 0.2
        o.put(soft, 1)
        for name in "switches dithers allocation gains deltas skipped".split():
            p[name] = r.randrange(2)
            o.put(p[name], 1)
        notched = r.random() < 0.5
        o.put(notched, 1)
        p["says"], p["coupled"] = [0] * 6, [0] * 6
        if mode > 1:
            for b in range(blocks):
                p["says"][b] = 1 if b == 0 else r.random() < 0.3
                if b:
                    o.put(p["says"][b], 1)
                p["coupled"][b] = r.randrange(2) if p["says"][b] else p["coupled"][b - 1]
                if p["says"][b]:
                    o.put(p["coupled"][b], 1)
        s = p["strategies"] = [[0] * 7 for _ in range(6)]
        if each:
            for b in range(blocks):
                for c in ([SHARED] if p["coupled"][b] else []) + list(range(full)):
                    s[b][c] = r.choice([0, 1, 2, 3] if b == 0 else [0, 0, 1, 2, 3])
                    o.put(s[b][c], 2)
        else:
            for c in ([SHARED] if any(p["coupled"]) else []) + list(range(full)):
                n = r.randrange(32)
                o.put(n, 5)
                for b in range(6):
                    s[b][c] = self.rows[n][b]
        if low:
            for b in range(blocks):
                s[b][LOW] = r.randrange(2)
                o.put(s[b][LOW], 1)
        if kind == 0:
            if blocks == 6:
                self.bits(o, 5 * full)
            else:
                self.some(o, 5 * full)
        if hybrid:
            times = [sum(s[b][c] != 0 for b in range(6)) for c in range(6)]
            shared = sum(bool(p["says"][b] or s[b][SHARED]) for b in range(6))
            for on in [sum(map(bool, p["coupled"])) == 6 and shared == 1] + [t == 1 for t in times[:full]] + [low and times[LOW] == 1]:
                if on:
                    o.put(r.random() < 0.05, 1)
        if p["ratios"] == 0:
            self.ratio(o, True, 1)
        if soft:
            for _ in range(full):
                self.some(o, 18)
        if notched:
            for _ in range(full):
                self.some(o, 5, 0.6)
        if blocks > 1:
            self.some(o, (blocks - 1) * (4 + (words - 1).bit_length()))
        p["unscaled"], p["unleaked"], p["high"] = [True] * 5, True, None
        p["fresh"] = [True] * 5
        return p

    def ratio(self, o, loud, count, gains=False):
        """How much better than the noise, for `count` channels. Without `loud` nothing is stored."""
        r = self.r
        o.put(r.choice([r.randrange(8, 30), r.randrange(64)]) if loud else 0, 6)
        for _ in range(count):
            fine = r.randrange(16) if loud else 0
            o.put(fine, 4)
            if gains:
                self.bits(o, 3)
            else:
                self.kept = self.kept or fine != 0

    def high(self, o, p, first, mode):
        r, full = self.r, FULL[mode]
        new = first or r.random() < 0.3
        if not first:
            o.put(new, 1)
        if new:
            on = r.random() < 0.6
            o.put(on, 1)
            if not on:
                p["high"], p["fresh"] = None, [True] * 5
                return
            channels = [mode == 1 or r.random() < 0.7 for _ in range(full)]
            if mode != 1:
                for c in channels:
                    o.put(c, 1)
            code = r.randrange(8)
            start = code + 2 if code < 6 else code * 2 - 3
            ends = [e for e in range(8) if (e + 5 if e < 3 else e * 2 + 3) > start]
            source = r.randrange(min(4, start))
            end = r.choice(ends)
            o.put(source, 2)
            o.put(code, 3)
            o.put(end, 3)
            stop = end + 5 if end < 3 else end * 2 + 3
            says = r.randrange(2)
            o.put(says, 1)
            joined = p.setdefault("joined", [i in (8, 10, 12, 14, 16) for i in range(17)])
            if says:
                for i in range(start + 1, stop):
                    joined[i] = r.randrange(2)
                    o.put(joined[i], 1)
            p["high"] = (channels, code, start, 1 + sum(not joined[i] for i in range(start + 1, stop)))
        if p["high"] is None:
            return
        channels, _, _, bands = p["high"]
        for c in range(full):
            if not channels[c]:
                p["fresh"][c] = True
                continue
            new = p["fresh"][c] or r.random() < 0.4
            if not p["fresh"][c]:
                o.put(new, 1)
            p["fresh"][c] = False
            if new:
                self.bits(o, 7)
                for _ in range(bands):
                    self.bits(o, 6)

    def exponents(self, o, first, count):
        r, v = self.r, first
        for _ in range(count):
            three = 0
            for _ in range(3):
                d = r.choice([0, 0, 0, 1, -1, 2, -2, 1 if v < 6 else -1])
                if not 0 <= v + d <= 24:
                    d = 0
                v += d
                three = three * 5 + d + 2
            o.put(three, 7)

    def block(self, o, b, last, mode, low, f, p):
        r, full, first = self.r, FULL[mode], b == 0
        chance = lambda x: r.random() < x
        if not p or p["switches"]:
            for _ in range(full):
                o.put(chance(0.3), 1)
        if not p or p["dithers"]:
            for _ in range(full):
                o.put(chance(0.7), 1)
        for _ in range(2 if mode == 0 else 1):
            self.some(o, 8)
        if p:
            self.high(o, p, first, mode)
        high = p["high"] if p else None
        # Coupling.
        if p:
            says, on = p["says"][b], p["coupled"][b]
        else:
            says = first or chance(0.2)
            o.put(says, 1)
            on = mode > 1 and chance(0.6)
            if says:
                o.put(on, 1)
        if says:
            f["coupled"] = on
            if not on:
                f["in"] = [False] * 5
                if p:
                    p["unscaled"], p["unleaked"], f["turns"] = [True] * 5, True, False
            else:
                if p:
                    o.put(chance(0.01), 1)
                if p and mode == 2:
                    f["in"] = [True, True]
                else:
                    f["in"] = [chance(0.8) for _ in range(full)]
                    for x in f["in"]:
                        o.put(x, 1)
                if mode == 2:
                    f["turns"] = chance(0.5)
                    o.put(f["turns"], 1)
                if high:
                    f["to"] = high[1] + 1 if high[1] < 6 else 2 * high[1] - 4
                    f["from"] = r.randrange(f["to"])
                    o.put(f["from"], 4)
                else:
                    f["from"] = r.randrange(16)
                    end = r.randrange(max(0, f["from"] - 2), 16)
                    f["to"] = end + 3
                    o.put(f["from"], 4)
                    o.put(end, 4)
                sent = True
                if p:
                    sent = chance(0.5)
                    o.put(sent, 1)
                    joined = p.setdefault("parts", [i in (8, 10, 11, 13, 14, 15, 16, 17) for i in range(18)])
                else:
                    joined = [0] * 18
                if sent:
                    for i in range(f["from"] + 1, f["to"]):
                        joined[i] = r.randrange(2)
                        o.put(joined[i], 1)
                f["scales"] = 1 + sum(not joined[i] for i in range(f["from"] + 1, f["to"]))
        if f["coupled"]:
            any_new = False
            for c in range(full):
                if not f["in"][c]:
                    if p:
                        p["unscaled"][c] = True
                    continue
                forced = p and p["unscaled"][c]
                new = forced or first or chance(0.3)
                if not forced:
                    o.put(new, 1)
                if p:
                    p["unscaled"][c] = False
                if new:
                    any_new = True
                    self.bits(o, 2)
                    for _ in range(f["scales"]):
                        self.bits(o, 8)
            if mode == 2 and f["turns"] and any_new:
                self.bits(o, f["scales"])
        if mode == 2:
            new = first or chance(0.3)
            if not (p and first):
                o.put(new, 1)
            if new:
                self.bits(o, ({0: 2, 1: 3, 2: 3}.get(f["from"], 4) if f["coupled"] else 3 if high and high[1] < 2 else 4))
        # Exponents.
        used = ([SHARED] if f["coupled"] else []) + list(range(full)) + ([LOW] if low else [])
        strategy = {}
        for c in used:
            if p:
                strategy[c] = p["strategies"][b][c]
            else:
                strategy[c] = r.randrange(2) if c == LOW else r.randrange(4)
                if first and not strategy[c]:
                    strategy[c] = 1
                o.put(strategy[c], 1 if c == LOW else 2)
        ends = {}
        for c in range(full):
            if not strategy[c]:
                continue
            if f["coupled"] and f["in"][c]:
                ends[c] = 37 + 12 * f["from"]
            elif high and high[0][c]:
                ends[c] = 25 + 12 * high[2]
            else:
                n = r.choice([r.randrange(61), 60]) if r.random() > 0.002 else 61
                o.put(n, 6)
                ends[c] = (n + 12) * 3 + 37
        for c in used:
            if not strategy[c]:
                continue
            each = 1 << strategy[c] - 1
            v = r.randrange(12) if c == SHARED else r.randrange(16)
            o.put(v, 4)
            if c == SHARED:
                self.exponents(o, 2 * v, 12 * (f["to"] - f["from"]) // (3 * each))
            elif c == LOW:
                self.exponents(o, v, 2)
            else:
                self.exponents(o, v, (ends[c] - 4 + 3 * each) // (3 * each))
                self.bits(o, 2)
        # What can be heard.
        if not p or p["allocation"]:
            new = first or chance(0.3)
            o.put(new, 1)
            if new:
                self.bits(o, 11)
        if not p:
            new = first or last
            o.put(new, 1)
            if new:
                self.ratio(o, last, len(used), True)
        else:
            if p["ratios"]:
                new = first or last or chance(0.1)
                if not first:
                    o.put(new, 1)
                if new:
                    self.ratio(o, last, 1 if p["ratios"] == 1 else len(used))
            if p["gains"]:
                new = chance(0.5)
                o.put(new, 1)
                if new:
                    self.bits(o, 3 * len(used))
            if p["kind"] == 0:
                self.some(o, 10)
        if f["coupled"]:
            forced = p and p["unleaked"]
            new = forced or first or chance(0.3)
            if not forced:
                o.put(new, 1)
            if p:
                p["unleaked"] = False
            if new:
                self.bits(o, 6)
        if not p or p["deltas"]:
            on = chance(0.3)
            o.put(on, 1)
            if on:
                which = [r.choice([0, 1, 1, 2]) for c in used if c != LOW]
                for w in which:
                    o.put(w, 2)
                for w in which:
                    if w == 1:
                        n = r.randrange(8)
                        o.put(n, 3)
                        for _ in range(n + 1):
                            o.put(r.choice([r.randrange(8), r.randrange(32)]), 5)
                            self.bits(o, 7)
        if not p or p["skipped"]:
            on = chance(0.1)
            o.put(on, 1)
            if on:
                n = r.randrange(20)
                o.put(n, 9)
                self.bits(o, 8 * n)

    def frame(self, extended, mode, low, rate):
        """`rate` is 0 to 2, or in E-AC-3 up to 5 for a half of them."""
        r = self.r
        o = Bits()
        o.put(0x0B77, 16)
        f = {"coupled": False, "in": [False] * 5, "from": 0, "to": 0, "scales": 0, "turns": False}
        if extended:
            words = r.choice([2048, 2048, r.randrange(300, 2049)])
            kind = r.choice([0, 0, 0, 2])
            program = 0
            if r.random() < 0.03:
                kind, program = r.choice([(1, 0), (0, 1), (3, 0)])
            code = rate - 3 if rate > 2 else r.randrange(4)
            blocks = self.extended_info(o, kind, program, words, min(rate, 3), code, mode, low, r.choice([16, 16, 11, 14]))
            p = self.plan(o, kind, mode, low, blocks, words)
            p["kind"] = kind
            size = 2 * words
        else:
            code = r.choice([37, 36, r.randrange(20, 38)])
            size, blocks, p = ac3_size(rate, code), 6, None
            self.info(o, mode, low, code, rate, r.choice([8, 8, 8, 6, 9, 10]))
        for b in range(blocks):
            self.block(o, b, b == blocks - 1, mode, low, f, p)
        d = o.done()
        return (d + r.randbytes(max(0, size - len(d))))[:size]


def split_ac3(d):
    at = 0
    while at + 7 <= len(d):
        n = 2 * ((d[at + 2] & 7) << 8 | d[at + 3]) + 2 if d[at + 5] >> 3 > 10 else ac3_size(d[at + 4] >> 6, d[at + 4] & 63)
        yield d[at : at + n]
        at += n


def ac3(out, seed, count, files):
    r = random.Random(seed)
    make = Ac3(r)
    t = (SOURCE.parents[1] / "ac3/src/eac3.rs").read_text()
    make.rows = [[int(x) for x in row.split(", ")] for row in re.findall(r"\[(\d, \d, \d, \d, \d, \d)\]", t)]
    real = [list(split_ac3(Path(f).read_bytes())) for f in files]
    with open(out, "wb") as o:
        for f in files:
            o.write(record(2, Path(f).read_bytes()))
        for i in range(count):
            extended, mode, low = r.random() < 0.6, r.randrange(8), r.randrange(2)
            rate = r.randrange(6 if extended else 3)
            made = [make.frame(extended, mode, low, rate) for _ in range(4)]
            o.write(record(0, b""))
            o.writelines(record(1, x) for x in made)
            # Another kind between, then damaged ones.
            if r.random() < 0.2:
                o.write(record(1, make.frame(not extended, mode, low, rate % 3)))
            for x in made:
                o.write(record(1, damage(r, x) if r.random() < 0.7 else x))
                if r.random() < 0.1:
                    o.write(record(3, b""))
            if real:
                frames = r.choice(real)
                at = r.randrange(max(1, len(frames) - 4))
                for x in frames[at : at + 4]:
                    o.write(record(1, damage(r, x) if r.random() < 0.7 else x))
            x = bytearray(r.randbytes(r.randrange(400)))
            x[:2] = b"\x0b\x77"
            o.write(record(1, x))


# Opus: any bytes are a frame, so random ones use every part of it. The first says how it is stored.


def opus_size(n):
    return bytes([n]) if n < 252 else bytes([252 + (n & 3), (n - 252 - (n & 3)) // 4])


def opus_count(r, kind):
    # In 2.5 ms.
    long = [4, 8, 16, 24][kind & 3] if kind < 12 else [4, 8][kind & 1] if kind < 16 else 1 << (kind & 3)
    return min(48 // long, r.choice([1, 1, 1, 2, 2, r.randint(1, 6)]))


def opus_packet(r, kind, stereo, inner, most, count):
    """`kind` is 0 to 31, `count` how many frames it has. If it is `inner`, it says how long it is."""
    size = lambda: r.choice([0, 1, 2, 3, 1275, r.randrange(1276)]) if r.random() < 0.03 else r.randrange(2, most)
    how = r.choice([[0, 0, 3], [1, 2, 3]][count - 1]) if count < 3 else 3
    head = bytes([kind << 3 | stereo << 2 | how])
    same = how == 1 or how == 3 and r.randrange(2)
    sizes = [size()] * count if same else [size() for _ in range(count)]
    unused = b""
    if how == 3:
        n = r.choice([0, 0, 1, 3, 254, 255, 256, 600])
        fewer = (n - 1) // 255 if n else 0
        head += bytes([count | (n > 0) << 6 | (not same) << 7]) + (b"\xff" * fewer + bytes([n - 1 - 255 * fewer]) if n else b"")
        unused = bytes(max(0, n - 1 - fewer))
    if not same:
        head += b"".join(map(opus_size, sizes[:-1]))
    if inner:
        head += opus_size(sizes[-1])
    return head + b"".join(map(r.randbytes, sizes)) + unused


def opus_head(channels, gain, family, streams=1, pairs=0, mapping=b""):
    d = b"OpusHead\1" + struct.pack("<BHIhB", channels, 312, 48000, gain, family)
    return d + (bytes([streams, pairs]) + mapping if family else b"")


def split_opus(d):
    """The head and the packets of a file."""
    if d[:4] != b"OggS":
        at, out = 0, [opus_head(2, 0, 0)]
        while at + 8 <= len(d):
            n = struct.unpack(">I", d[at : at + 4])[0]
            out.append(d[at + 8 : at + 8 + n])
            at += 8 + n
        return out
    at, out, part = 0, [], b""
    while at < len(d):
        sizes = d[at + 27 : at + 27 + d[at + 26]]
        at += 27 + d[at + 26]
        for n in sizes:
            part += d[at : at + n]
            at += n
            if n < 255:
                out.append(part)
                part = b""
    return out[:1] + out[2:]


def opus(out, seed, count, files):
    r = random.Random(seed)
    real = [split_opus(Path(f).read_bytes()) for f in files]
    with open(out, "wb") as o:
        for d in real if seed == 1 else []:
            o.write(record(0, d[0]))
            o.writelines(record(1, x) for x in d[1:])
        for _ in range(count):
            family = r.choice([0, 0, 0, 1, 255])
            streams = 1 if family == 0 else r.randint(1, 4)
            pairs = r.randrange(2) if family == 0 else r.randint(0, streams)
            channels = pairs + 1 if family == 0 else r.randint(1, 8)
            mapping = bytes(r.choice([255, r.randrange(streams + pairs), r.randrange(streams + pairs)]) for _ in range(channels))
            head = opus_head(channels, r.choice([0, 0, 0, 256, -2000, r.randrange(-32768, 32768)]), family, streams, pairs, mapping)
            o.write(record(0, head))
            most = r.choice([12, 40, 120, 400, 1276])
            kinds, stereo = [r.randrange(32) for _ in range(r.randint(1, 3))], r.randrange(2)
            for _ in range(30):
                if r.random() < 0.2:
                    stereo ^= 1
                kind = r.choice(kinds)
                if r.random() < 0.04:
                    o.write(record(1, b"") * r.choice([1, 1, 1, 3, 9]))
                    continue
                count, parts = opus_count(r, kind), b""
                for i in range(streams):
                    # They have to be as long as the first, but for some.
                    if i and r.random() < 0.05:
                        kind = r.randrange(32)
                        count = opus_count(r, kind)
                    parts += opus_packet(r, kind, stereo ^ (r.random() < 0.1), i + 1 < streams, most, count)
                o.write(record(1, damage(r, parts) if r.random() < 0.1 else parts))
            if real:
                d = r.choice(real)
                at = r.randrange(1, max(2, len(d) - 12))
                o.write(record(0, d[0] if r.random() < 0.8 else head))
                for x in d[at : at + 12]:
                    o.write(record(1, damage(r, x) if r.random() < 0.4 else x if r.random() < 0.95 else b""))
            o.write(record(0, damage(r, head)))
            o.write(record(1, r.randbytes(r.randrange(200))))
            box = b"\0" + struct.pack(">BHIhB", channels, 312, 48000, 0, family) + (head[19:] if family else b"")
            o.write(record(2, box if r.randrange(2) else damage(r, box)))


# What to do with an output: pushes of all kinds, and the Mac taking buffers meanwhile.
def output(out, seed, count, most=3000):
    r = random.Random(seed); f = open(out, "w"); rates = [8000, 11025, 16000, 22050, 24000, 32000, 44100, 48000, 88200, 96000, 176400, 192000]
    for _ in range(count):
        rate = r.choice(rates + [44100, 48000] * 4 + [48001, 700]); wide = r.choice([1, 2, 2, 2, 4, 6, 8, 10]); f.write(f"open {rate} {wide}\n")
        now = r.choice([0.0, r.uniform(0, 1e5)]); pts = r.choice([0.0, r.uniform(0, 9000)]); delay = r.uniform(0, .1); layout, source = "LR", 48000; buffer = r.choice([64, 480, 512, 1024])
        for _ in range(r.randrange(5, 60)):
            k = r.random()
            if r.random() < .08: layout = "".join(r.sample("LRCFlrbBcyz", r.randrange(1, 9))) if r.random() < .7 else r.choice(["", "LRCFlrbBc", "LRCFlr", "C"])
            if r.random() < .08: source = r.choice(rates + [rate] * 6 + [0, 44099, 1000000])
            if k < .35:
                n = r.choice([0, 1, 31, 32, 33, 1024, 1536, r.randrange(most)])
                f.write(f"push {r.choice(['nan', 'inf']) if r.random() < .01 else repr(pts)} {source} {layout} {n} {r.getrandbits(32)}\n"); pts += n / max(source, 1)
                if r.random() < .05: pts = r.uniform(0, 9000)
            elif k < .65:
                n = buffer * wide if r.random() < .95 else r.randrange(5000)
                f.write(f"fill {n} {now + delay!r} {delay!r}\n"); now += n / wide / rate
            elif k < .9: f.write(f"at {now + r.uniform(-.01, .05)!r}\n")
            elif k < .93: f.write(f"pause {now!r}\n"); now += r.choice([0, r.uniform(0, 3)])
            elif k < .98: f.write(f"play {now!r}\n")
            else: f.write("clear\n")


if __name__ == "__main__":
    if sys.argv[1] == "output": output(sys.argv[2], *map(int, sys.argv[3:])); sys.exit()
    {"aac": aac, "ac3": ac3, "opus": opus}[sys.argv[1]](sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:])
