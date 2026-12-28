"""Makes sounds for the comparison of decoders: `sounds.py aac OUT SEED COUNT [FILE.aac...]`.

What it writes is a list of records, each after its length in 4 bytes: a byte that says what it is, then its content.
0 is a configuration for a new decoder, 1 a frame for it, 2 a whole ADTS file, 3 nothing: the decoder forgets the
frame before.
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


if __name__ == "__main__":
    {"aac": aac}[sys.argv[1]](sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:])
