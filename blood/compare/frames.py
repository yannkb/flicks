"""Makes VP9 films for the comparison of decoders: `frames.py OUT SEED COUNT FILE.ivf...`.

What it writes is a list of records, as in `pictures.py`. First each file as it is, then COUNT damaged copies. Without
files, COUNT films whose first heads are right (mostly) and use everything there is, and whose blocks are noise.
"""

import random
import struct
import sys
from pathlib import Path


def record(kind, body=b""):
    return struct.pack(">IB", len(body) + 1, kind) + bytes(body)


def film(all):
    return record(0) + b"".join(record(1, p) for p in all) + record(2)


def frames(d):
    """The samples of an IVF file."""
    out, at = [], 32
    while at + 12 <= len(d):
        size = struct.unpack_from("<I", d, at)[0]
        out.append(d[at + 12 : at + 12 + size])
        at += 12 + size
    return out


def join(all):
    """Several pictures as one sample (annex B)."""
    wide = max(1, (max(map(len, all)).bit_length() + 7) // 8)
    last = bytes([0xC0 | (wide - 1) << 3 | len(all) - 1])
    return b"".join(all) + last + b"".join(len(f).to_bytes(wide, "little") for f in all) + last


def split(d):
    if not d or d[-1] & 0xE0 != 0xC0:
        return [d]
    wide, count = (d[-1] >> 3 & 3) + 1, (d[-1] & 7) + 1
    index = 2 + wide * count
    if len(d) < index or d[-index] != d[-1]:
        return [d]
    out, at = [], 0
    for i in range(count):
        size = int.from_bytes(d[len(d) - index + 1 + i * wide :][:wide], "little")
        out.append(d[at : at + size])
        at += size
    return out


def only_420(f):
    """The port only has 4:2:0: a picture that starts anew mustn't say that it has more."""
    if not f or f[0] >> 6 != 2 or not f[0] & 0x20:
        return f
    f = bytearray(f)
    f[0] &= 0xDF
    return bytes(f)


def damage(r, f):
    f = bytearray(f)
    for _ in range(r.choice([1, 1, 1, 2, 4, 12])):
        # The head counts more than what comes after.
        at = r.randrange(min(len(f), r.choice([3, 12, 40, 400, len(f)]))) if f else 0
        what = r.randrange(8)
        if what < 5 and f:
            f[at] ^= 1 << r.randrange(8)
        elif what == 5 and f:
            f[at] = r.choice([0, 1, 127, 128, 255])
        elif what == 6:
            del f[at : at + r.choice([1, 2, 30])]
        else:
            f[at:at] = bytes(r.randrange(256) for _ in range(r.choice([1, 2, 30])))
    return bytes(f[: r.randrange(len(f) + 1)]) if r.random() < 0.1 else bytes(f)


def damaged(r, all):
    at = r.randrange(len(all))
    all = all[:1] + all[at : at + r.choice([3, 8, 20])] if r.random() < 0.3 else all[: r.choice([3, 8, 20])]
    for _ in range(r.choice([1, 1, 2, 5])):
        i, what = r.randrange(len(all)), r.randrange(10)
        if what == 0 and len(all) > 1:
            del all[i]
        elif what == 1:
            all.insert(r.randrange(len(all)), r.choice(all))
        elif what == 2:
            all[i] = join(split(all[i]) + split(r.choice(all)))[:70000]
        elif what == 3:
            all[i] = damage(r, all[i])
        else:
            parts = split(all[i])
            k = r.randrange(len(parts))
            parts[k] = damage(r, parts[k])
            all[i] = join(parts) if len(parts) > 1 else parts[0]
    return film([join([only_420(p) for p in split(f)]) if len(split(f)) > 1 else only_420(f) for f in all])


class Bits:
    def __init__(self):
        self.s = []

    def put(self, v, n=1):
        if n:
            self.s.append(format(int(v) & (1 << n) - 1, f"0{n}b"))

    def signed(self, v, n):
        self.put(abs(v), n)
        self.put(v < 0)

    def done(self):
        s = "".join(self.s)
        s += "0" * (-len(s) % 8)
        return int("1" + s, 2).to_bytes(len(s) // 8 + 1, "big")[1:]


class Film:
    """Pictures that follow each other."""

    def __init__(self, r):
        self.r = r
        self.bits = r.choice([8, 8, 8, 10, 12])
        self.size = self.new_size()
        self.places = [None] * 8
        self.busy = r.choice([0.1, 0.5, 0.9])

    def new_size(self):
        r = self.r
        # Very wide ones have at least two columns of tiles.
        if r.random() < 0.01:
            return r.randrange(4000, 9000), r.randrange(1, 40)
        if r.random() < 0.08:
            return r.randrange(500, 900), r.randrange(1, 40)
        return r.randrange(1, 200), r.randrange(1, 200)

    def noise(self, n):
        r = self.r
        body = bytes(r.randrange(256) for _ in range(n))
        # Small values are bits that are 0, which end blocks early.
        mask = r.choice([255, 255, 127, 63, 15])
        return bytes(b & mask if r.random() < 0.7 else b for b in body)

    def colour(self, w):
        if self.bits > 8:
            w.put(self.bits == 12)
        space = self.r.choice([0, 1, 2, 5, 6])
        w.put(space, 3)
        w.put(self.r.random() < 0.3)

    def picture(self, first):
        r, w = self.r, Bits()
        w.put(2, 2)
        profile = 0 if self.bits == 8 else 2
        w.put(profile & 1)
        w.put(profile >> 1)
        full = [i for i in range(8) if self.places[i]]
        if not first and r.random() < 0.07:
            w.put(1)
            w.put(r.choice(full), 3)
            return w.done(), True
        w.put(0)
        kind = "key" if first or r.random() < 0.05 else "alone" if r.random() < 0.1 else "other"
        # Blocks can only be from pictures that aren't too large or too small.
        shown = r.random() < 0.8 and kind != "alone"
        robust = r.random() < 0.15
        w.put(kind != "key")
        w.put(shown)
        w.put(robust)
        if kind == "key":
            if r.random() < 0.3:
                self.size = self.new_size()
            w.put(0x498342, 24)
            self.colour(w)
            keep = 255
        else:
            if not shown:
                w.put(kind == "alone")
            if not robust:
                w.put(r.randrange(4), 2)
            if kind == "alone":
                w.put(0x498342, 24)
                if profile:
                    self.colour(w)
                keep = r.randrange(256)
                w.put(keep, 8)
            else:
                keep = r.choice([0, 1, 2, 4, 1 << r.randrange(8), r.randrange(256)])
                w.put(keep, 8)
                refs = [r.choice(full) for _ in range(3)]
                for i in refs:
                    w.put(i, 3)
                    w.put(r.random() < 0.4)
        if kind == "other":
            given = r.choice([None, 0, 1, 2]) if r.random() < 0.9 else 0
            for i in range(3):
                if given is None or i < given:
                    w.put(0)
                else:
                    w.put(1)
                    self.size = self.places[refs[i]]
                    break
            if given is None:
                if r.random() < 0.3:
                    x, y = self.places[refs[0]]
                    self.size = max(1, min(9000, int(x * r.uniform(0.5, 2.5)))), max(1, min(400, int(y * r.uniform(0.5, 2.5))))
        if kind != "other" or given is None:
            w.put(self.size[0] - 1, 16)
            w.put(self.size[1] - 1, 16)
        other = r.random() < 0.1
        w.put(other)
        if other:
            w.put(r.randrange(1 << 32), 32)
        if kind == "other":
            w.put(r.random() < 0.6)
            own = r.random() < 0.5
            w.put(own)
            if not own:
                w.put(r.randrange(4), 2)
        if not robust:
            w.put(r.random() < 0.8)
            w.put(r.random() < 0.3)
        w.put(r.randrange(4), 2)
        # How much edges are smoothed.
        w.put(r.choice([0, 5, 20, 40, 63, r.randrange(64)]), 6)
        w.put(r.choice([0, 0, r.randrange(8)]), 3)
        changes = r.random() < 0.7
        w.put(changes)
        if changes:
            new = r.random() < 0.4
            w.put(new)
            for _ in range(6 * new):
                has = r.random() < 0.5
                w.put(has)
                if has:
                    w.signed(r.choice([r.randrange(-3, 4), r.randrange(-63, 64)]), 6)
        # Steps.
        exact = r.random() < 0.08
        w.put(0 if exact else r.choice([1, 10, 60, 120, 200, 255, r.randrange(256)]), 8)
        for _ in range(3):
            has = not exact and r.random() < 0.2
            w.put(has)
            if has:
                w.signed(r.randrange(-15, 16), 4)
        # Segments.
        on = r.random() < 0.4
        w.put(on)
        if on:
            given = kind != "other" or r.random() < 0.6
            w.put(given)
            if given:
                for _ in range(7):
                    has = r.random() < 0.8
                    w.put(has)
                    if has:
                        w.put(r.randrange(256), 8)
                guessed = r.random() < 0.5
                w.put(guessed)
                for _ in range(3 * guessed):
                    has = r.random() < 0.8
                    w.put(has)
                    if has:
                        w.put(r.randrange(256), 8)
            new = r.random() < 0.7
            w.put(new)
            if new:
                w.put(r.random() < 0.3)
                for _ in range(8):
                    for k, n in enumerate([8, 6, 2, 0]):
                        has = r.random() < [0.4, 0.4, 0.1, 0.08][k]
                        w.put(has)
                        if has:
                            w.put(r.randrange(1 << n), n)
                            if k < 2:
                                w.put(r.random() < 0.5)
        # Tiles.
        wide = (self.size[0] + 63) // 64
        across = 0
        while 64 << across < wide:
            across += 1
        while wide >> (across + 1) >= 4:
            more = r.random() < 0.7
            w.put(more)
            if not more:
                break
            across += 1
        down = r.choice([0, 0, 0, 1, 2])
        w.put(down > 0)
        if down:
            w.put(down == 2)
        second = self.noise(r.choice([1, 20, 200, 800]))
        if r.random() < 0.6:
            # Mostly zeros: few odds change.
            second = bytes([r.randrange(256)]) + bytes(b if r.random() < 0.05 else 0 for b in second)
        w.put(len(second), 16)
        body = b""
        count = 1 << (across + down)
        for i in range(count):
            tile = self.noise(r.choice([1, 30, 400, 3000]))
            body += (struct.pack(">I", len(tile)) if i + 1 < count else b"") + tile
        for i in range(8):
            if keep >> i & 1:
                self.places[i] = self.size
        f = w.done() + second + body
        return (only_420(damage(r, f)) if r.random() < 0.02 else f), shown


def made(r):
    now, all, group = Film(r), [], []
    for i in range(r.choice([3, 10, 25])):
        f, shown = now.picture(i == 0)
        group.append(f)
        if shown or len(group) == 8:
            all.append(join(group) if len(group) > 1 or r.random() < 0.05 else group[0])
            group = []
    out = film(all)
    # The film can go on after its end.
    return out[: -len(record(2))] + record(2) * r.randrange(1, 3) if r.random() < 0.5 else out + film(all)[len(record(0)) :]


def main():
    _, out, seed, count, *files = sys.argv
    r = random.Random(int(seed))
    films = [frames(Path(f).read_bytes()) for f in files]
    with open(out, "wb") as o:
        for f in films:
            o.write(film(f))
        for _ in range(int(count)):
            o.write(damaged(r, r.choice(films)) if films else made(r))


main()
