"""Makes films for the comparison of decoders: `pictures.py h264 OUT SEED COUNT FILE.h264...`.

What it writes is a list of records, each after its length in 4 bytes: a byte that says what it is, then its content.
0 starts a new decoder, with its configuration (`avcC`) or none, 1 is a picture for it, 2 nothing: the film ends. First each
file as it is, then once more as in MP4, then COUNT damaged copies. Without files, COUNT films whose settings and heads
are right (mostly) and use everything there is, and whose macroblocks are noise.
"""

import random
import struct
import sys
from pathlib import Path


def record(kind, body=b""):
    return struct.pack(">IB", len(body) + 1, kind) + bytes(body)


def units(d):
    """The NAL units of a file with start codes."""
    out, at = [], d.find(b"\0\0\1")
    while at >= 0:
        end = d.find(b"\0\0\1", at + 3)
        out.append(d[at + 3 : end if end >= 0 else len(d)].rstrip(b"\0"))
        at = end
    return out


def pictures(d):
    """The same for each picture: a slice that starts with the first macroblock begins with a 1."""
    out, full = [[]], False
    for u in units(d):
        kind = u[0] & 31
        if full and (kind in (6, 7, 8, 9) or (kind in (1, 5) and u[1] & 0x80)):
            out.append([])
            full = False
        full |= kind in (1, 5)
        out[-1].append(u)
    return out


def damage(r, u):
    u = bytearray(u)
    for _ in range(r.choice([1, 1, 1, 2, 4, 12])):
        # The head counts more than what comes after.
        at = r.randrange(min(len(u), r.choice([4, 12, 40, 400, len(u)]))) if u else 0
        what = r.randrange(8)
        if what < 5 and u:
            u[at] ^= 1 << r.randrange(8)
        elif what == 5 and u:
            u[at] = r.choice([0, 1, 127, 128, 255])
        elif what == 6:
            del u[at : at + r.choice([1, 2, 30])]
        else:
            u[at:at] = bytes(r.randrange(256) for _ in range(r.choice([1, 2, 30])))
    return bytes(u[: r.randrange(len(u) + 1)]) if r.random() < 0.1 else bytes(u)


def start_codes(all):
    return b"".join(b"\0\0\0\1" + u for u in all)


def film(all):
    return record(0) + b"".join(record(1, start_codes(p)) for p in all) + record(2)


def film_mp4(all):
    """The settings of the first picture apart, and lengths before the NAL units."""
    sets = [[u for u in all[0] if u[0] & 31 == k] for k in (7, 8)]
    c = bytes([1]) + sets[0][0][1:4] + b"\xff"
    for i, s in enumerate(sets):
        c += bytes([len(s) | (0xE0 if i == 0 else 0)]) + b"".join(struct.pack(">H", len(u)) + u for u in s)
    return record(0, c) + b"".join(record(1, b"".join(struct.pack(">I", len(u)) + u for u in p if u[0] & 31 not in (7, 8))) for p in all) + record(2)


def damaged(r, all):
    all = [list(p) for p in all]
    at = r.randrange(len(all))
    # Later pictures still need the settings.
    sets = [u for u in all[0] if u[0] & 31 in (7, 8)]
    all = [sets] + all[at : at + r.choice([3, 8, 20])] if r.random() < 0.3 else all[: r.choice([3, 8, 20])]
    for _ in range(r.choice([1, 1, 2, 5])):
        p = r.choice(all)
        what = r.randrange(10)
        if what == 0 and len(all) > 1:
            all.remove(p)
        elif what == 1 and p:
            p.remove(r.choice(p))
        elif what == 2 and p:
            p.append(r.choice(p))
        elif what == 3:
            all.insert(r.randrange(len(all)), list(r.choice(all)))
        elif p:
            i = r.randrange(len(p))
            p[i] = damage(r, p[i])
    return film(all)


class Bits:
    def __init__(self):
        self.s = []

    def put(self, v, n=1):
        if n:
            self.s.append(format(v & (1 << n) - 1, f"0{n}b"))

    def ue(self, v):
        n = (v + 1).bit_length()
        self.put(v + 1, 2 * n - 1)

    def se(self, v):
        self.ue(2 * v - 1 if v > 0 else -2 * v)

    def done(self, end="1"):
        s = "".join(self.s) + end
        s += "0" * (-len(s) % 8)
        return int("1" + s, 2).to_bytes(len(s) // 8 + 1, "big")[1:]


def escape(d):
    """No three bytes in a row that look like a start code."""
    out, zeros = bytearray(), 0
    for b in d:
        if zeros == 2 and b < 4:
            out.append(3)
            zeros = 0
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


def put_scales(r, w, n):
    for i in range(n):
        has = r.random() < 0.4
        w.put(has)
        if not has:
            continue
        last = 8
        for k in range(16 if i < 6 else 64):
            v = r.choice([0, last]) if r.random() < 0.02 else r.randrange(1, 256) if r.random() < 0.1 else min(255, last + r.randrange(4))
            w.se((v - last + 128) % 256 - 128)
            if v == 0:
                break
            last = v


class Film:
    """Settings, and pictures that follow them."""

    def __init__(self, r, size=None):
        self.r = r
        self.high = r.random() < 0.6
        self.order = r.choice([0, 0, 0, 1, 2])
        self.frame_bits, self.order_bits = r.choice([4, 4, 5, 8]), r.choice([4, 5, 8])
        self.fixed = r.random() < 0.3
        self.keep = r.choice([1, 2, 3, 4, 4, 8, 16])
        self.wide, self.high_mbs = size or (r.randrange(1, 7), r.randrange(1, 6))
        self.sets = [self.sps()]
        self.pps = [self.make_pps(i) for i in range(r.choice([1, 2, 3]))]
        self.sets += [p["unit"] for p in self.pps]
        self.frame, self.count, self.long = 0, 0, False

    def sps(self):
        r, w = self.r, Bits()
        w.put(r.choice([100, 110, 118]) if self.high else r.choice([66, 77]), 8)
        w.put(r.choice([0, 0, 0x10]), 8)
        w.put(r.choice([10, 11, 30, 40, 9, 51]), 8)
        w.ue(0)
        if self.high:
            w.ue(1)
            w.ue(0)
            w.ue(0)
            w.put(0)
            scales = r.random() < 0.4
            w.put(scales)
            if scales:
                put_scales(r, w, 8)
        w.ue(self.frame_bits - 4)
        w.ue(self.order)
        if self.order == 0:
            w.ue(self.order_bits - 4)
        elif self.order == 1:
            w.put(self.fixed)
            w.se(r.randrange(-4, 4))
            w.se(r.randrange(-2, 3))
            n = r.randrange(4)
            w.ue(n)
            for _ in range(n):
                w.se(r.randrange(-3, 9))
        w.ue(self.keep)
        w.put(1)
        w.ue(self.wide - 1)
        w.ue(self.high_mbs - 1)
        w.put(1)
        w.put(r.random() < 0.5)
        crop = r.random() < 0.3
        w.put(crop)
        if crop:
            for _ in range(4):
                w.ue(r.randrange(4))
        vui = r.random() < 0.5
        w.put(vui)
        if vui:
            w.put(1)
            shape = r.choice([1, 2, 14, 255, 77])
            w.put(shape, 8)
            if shape == 255:
                w.put(r.randrange(65536), 16)
                w.put(r.randrange(65536), 16)
            w.put(0)
            w.put(1)
            w.put(5, 3)
            w.put(r.random() < 0.5)
            w.put(1)
            for _ in range(3):
                w.put(r.randrange(12), 8)
            w.put(0, 5)
            limits = r.random() < 0.6
            w.put(limits)
            if limits:
                w.put(1)
                for _ in range(4):
                    w.ue(r.randrange(17))
                most = r.randrange(0, 6)
                w.ue(r.randrange(most + 1))
                w.ue(most)
        return b"\x67" + escape(w.done())

    def make_pps(self, i):
        r, w = self.r, Bits()
        p = {"id": i, "cabac": r.random() < 0.6, "bottom": r.random() < 0.2, "refs": [r.choice([1, 2, 3, 5]), r.choice([1, 2, 3])]}
        p["weighted"], p["weighted_b"] = r.random() < 0.4, r.choice([0, 1, 2])
        p["control"], p["qp"] = r.random() < 0.7, r.randrange(-26, 26)
        w.ue(i)
        w.ue(0)
        w.put(p["cabac"])
        w.put(p["bottom"])
        w.ue(0)
        w.ue(p["refs"][0] - 1)
        w.ue(p["refs"][1] - 1)
        w.put(p["weighted"])
        w.put(p["weighted_b"], 2)
        w.se(p["qp"])
        w.se(0)
        w.se(r.randrange(-12, 13))
        w.put(p["control"])
        w.put(r.random() < 0.3)
        w.put(0)
        if self.high:
            large = r.random() < 0.7
            w.put(large)
            scales = r.random() < 0.4
            w.put(scales)
            if scales:
                put_scales(r, w, 8 if large else 6)
            w.se(r.randrange(-12, 13))
        p["unit"] = b"\x68" + escape(w.done())
        return p

    def slice(self, p, kind, idr, ref, first, order, marks):
        r, w = self.r, Bits()
        w.ue(first)
        w.ue(kind + r.choice([0, 5]))
        w.ue(p["id"])
        w.put(self.frame, self.frame_bits)
        if idr:
            w.ue(0)
        if self.order == 0:
            w.put(order, self.order_bits)
            if p["bottom"]:
                w.se(r.choice([0, 0, 1]))
        elif self.order == 1 and not self.fixed:
            w.se(0)
            if p["bottom"]:
                w.se(0)
        if kind == 1:
            w.put(r.random() < 0.5)
        refs = list(p["refs"])
        if kind != 2:
            own = r.random() < 0.5
            w.put(own)
            if own:
                refs = [r.randrange(1, 6), r.randrange(1, 5)]
                w.ue(refs[0] - 1)
                if kind == 1:
                    w.ue(refs[1] - 1)
            for l in range(2 if kind == 1 else 1):
                change = r.random() < 0.3
                w.put(change)
                if change:
                    for _ in range(r.randrange(1, refs[l] + 1)):
                        w.ue(r.choice([0, 0, 0, 1, 2] + [4] * (r.random() < 0.05)))
                        w.ue(r.randrange(4))
                    w.ue(3)
        if (p["weighted"] and kind == 0) or (p["weighted_b"] == 1 and kind == 1):
            shifts = [r.randrange(8), r.randrange(8)]
            w.ue(shifts[0])
            w.ue(shifts[1])
            for l in range(2 if kind == 1 else 1):
                for _ in range(refs[l]):
                    for c in range(2):
                        has = r.random() < 0.6
                        w.put(has)
                        for _ in range(has * (1 + c)):
                            w.se(r.randrange(-128, 128) if r.random() < 0.2 else min(127, (1 << shifts[c]) + r.randrange(-3, 4)))
                            w.se(r.randrange(-128, 128) if r.random() < 0.2 else r.randrange(-6, 7))
        if ref and idr:
            w.put(marks[0])
            w.put(marks[1])
        elif ref:
            w.put(len(marks) > 0)
            for m in marks:
                for v in m:
                    w.ue(v)
            if marks:
                w.ue(0)
        if p["cabac"] and kind != 2:
            w.ue(r.randrange(3))
        qp = r.randrange(52) if r.random() < 0.5 else 26 + p["qp"]
        w.se(qp - 26 - p["qp"])
        if p["control"]:
            filter = r.choice([0, 0, 0, 1, 2])
            w.ue(filter)
            if filter != 1:
                w.se(r.randrange(-6, 7))
                w.se(r.randrange(-6, 7))
        size = r.choice([30, 200, 1500, 5000])
        if p["cabac"]:
            body = bytes(r.randrange(256) for _ in range(size))
            # Few zeros keep the numbers small.
            if r.random() < 0.3:
                body = bytes(b & r.choice([255, 15]) for b in body)
            return bytes([(ref << 5) | (5 if idr else 1)]) + escape(w.done("1" * (-len("".join(w.s)) % 8)) + body)
        ones = r.choice([0.5, 0.6, 0.7, 0.8])
        bits = "".join("1" if r.random() < ones else "0" for _ in range(size * 4))
        return bytes([(ref << 5) | (5 if idr else 1)]) + escape(w.done(bits + "1"))

    def picture(self):
        r = self.r
        idr = self.count == 0 or r.random() < 0.05
        ref = r.choice([0, 1, 1, 2])
        if idr:
            ref, self.frame, self.start = 3, 0, self.count
            marks = [r.random() < 0.3, r.random() < 0.3]
        else:
            marks = []
            if ref and r.random() < 0.3:
                for _ in range(r.choice([1, 1, 2, 4])):
                    op = r.choice([1, 1, 2, 3, 3, 4, 4, 4, 6, 6, 5])
                    a, b = r.randrange(4), r.randrange(3)
                    marks.append({1: (1, a), 2: (2, b), 3: (3, a, b), 4: (4, r.randrange(4)), 5: (5,), 6: (6, b)}[op])
        at = 2 * (self.count - self.start) + r.choice([0, 0, 1, 4, 6, -3])
        units, all = [], self.wide * self.high_mbs
        kinds = [2] if idr else r.choice([[0], [1], [0, 1, 2], [2]])
        first = 0
        p = r.choice(self.pps)
        while first < all:
            units.append(self.slice(p, r.choice(kinds), idr, ref, first, at % (1 << self.order_bits), marks))
            first += r.randrange(1, all + 1)
        if r.random() < 0.03:
            units[-1] = damage(r, units[-1])
        self.count += 1
        # The next number, sometimes with a gap.
        if any(m[0] == 5 for m in marks if isinstance(m, tuple)):
            self.frame = 0
        if ref:
            self.frame += 1
        if r.random() < 0.05:
            self.frame += r.choice([1, 2, 5, 14])
        self.frame %= 1 << self.frame_bits
        return units


def made(r):
    now = Film(r)
    films, all = [now], []
    # Some change their settings on the way, and half of those their size.
    if r.random() < 0.4:
        films += [Film(r, r.choice([None, (now.wide, now.high_mbs)])) for _ in range(r.choice([1, 2]))]
    for i in range(r.choice([3, 10, 25])):
        change = i > 0 and len(films) > 1 and r.random() < 0.3
        if change:
            now = r.choice(films)
        all.append(now.sets * (i == 0 or change) + now.picture())
    return film(all)


def main():
    _, _, out, seed, count, *files = sys.argv
    r = random.Random(int(seed))
    films = [pictures(Path(f).read_bytes()) for f in files]
    with open(out, "wb") as o:
        for f in films:
            o.write(film(f))
        for f in films:
            o.write(film_mp4(f))
        for _ in range(int(count)):
            o.write(damaged(r, r.choice(films)) if films else made(r))


main()
