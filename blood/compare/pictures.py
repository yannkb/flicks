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


class H264:
    settings, slices, others = (7, 8), (1, 5), (6, 9)
    head = 1

    def kind(u):
        return u[0] & 31 if u else 0

    def configuration(sets):
        """`avcC`."""
        c = bytes([1]) + sets[0][0][1:4] + b"\xff"
        for i, s in enumerate(sets):
            c += bytes([len(s) | (0xE0 if i == 0 else 0)]) + b"".join(struct.pack(">H", len(u)) + u for u in s)
        return c


class Hevc:
    settings, slices, others = (32, 33, 34), tuple(range(32)), (35, 39)
    head = 2

    def kind(u):
        return u[0] >> 1 & 63 if u else 63

    def configuration(sets):
        """`hvcC`."""
        c = bytes([1]) + bytes(20) + bytes([3, len(sets)])
        for k, s in zip(Hevc.settings, sets):
            c += bytes([0x80 | k]) + struct.pack(">H", len(s)) + b"".join(struct.pack(">H", len(u)) + u for u in s)
        return c


CODEC = {"h264": H264, "hevc": Hevc}[sys.argv[1]] if len(sys.argv) > 1 else H264


def pictures(d):
    """The same for each picture: a slice that starts with the first block begins with a 1."""
    out, full = [[]], False
    for u in units(d):
        kind = CODEC.kind(u)
        if full and (kind in CODEC.settings + CODEC.others or (kind in CODEC.slices and u[CODEC.head : CODEC.head + 1] >= b"\x80")):
            out.append([])
            full = False
        full |= kind in CODEC.slices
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
    c = CODEC.configuration([[u for u in all[0] if CODEC.kind(u) == k] for k in CODEC.settings])
    return record(0, c) + b"".join(record(1, b"".join(struct.pack(">I", len(u)) + u for u in p if CODEC.kind(u) not in CODEC.settings)) for p in all) + record(2)


def damaged(r, all):
    all = [list(p) for p in all]
    at = r.randrange(len(all))
    # Later pictures still need the settings.
    sets = [u for u in all[0] if CODEC.kind(u) in CODEC.settings]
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


class H264Film:
    """Settings, and pictures that follow them."""

    def __init__(self, r, size=None):
        self.r = r
        self.high = r.random() < 0.6
        self.order = r.choice([0, 0, 0, 1, 2])
        self.frame_bits, self.order_bits = r.choice([4, 4, 5, 8]), r.choice([4, 5, 8])
        self.fixed = r.random() < 0.3
        self.keep = r.choice([1, 2, 3, 4, 4, 8, 16])
        self.size = size or (r.randrange(1, 7), r.randrange(1, 6))
        self.wide, self.high_mbs = self.size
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

def bits_below(n):
    return max(n - 1, 0).bit_length()


class HevcFilm:
    """The same for H.265. `size` is in blocks of 64."""

    def __init__(self, r, size=None):
        self.r = r
        self.bits = r.choice([(8, 8), (8, 8), (8, 8), (10, 10), (12, 12), (9, 9), (8, 10), (10, 8)])
        self.least = r.choice([3, 3, 3, 4, 5])
        self.grid = r.randrange(max(4, self.least), 7)
        self.least_shape = r.randrange(2, self.least)
        self.most_shape = r.randrange(self.least_shape, min(self.grid, 5) + 1)
        n = 1 << self.least
        self.size = size or (r.randrange(1, 192 // n + 1) * n, r.randrange(1, 128 // n + 1) * n)
        if self.size[0] % n or self.size[1] % n:
            self.size = (64, 64)
        self.wide, self.high = (-(-v >> self.grid) for v in self.size)
        self.order_bits = r.choice([4, 5, 8, 16])
        self.sao, self.has_long, self.old_moves = r.random() < 0.7, r.random() < 0.4, r.random() < 0.7
        self.long = [(r.randrange(1 << self.order_bits), r.random() < 0.7) for _ in range(r.choice([0, 0, 1, 3]))]
        self.around = []
        self.sets = [self.vps(), self.sps()]
        self.pps = [self.make_pps(i) for i in range(r.choice([1, 2, 3]))]
        self.sets += [p["unit"] for p in self.pps]
        self.count, self.order, self.kept, self.waits = 0, 0, [], []

    def unit(self, kind, d, level=0):
        return bytes([kind << 1, level + 1]) + escape(d)

    def profile(self, w, layers):
        w.put(self.r.randrange(256), 8)
        for _ in range(10):
            w.put(self.r.randrange(256), 8)
        w.put(93, 8)
        has = [(self.r.random() < 0.5, self.r.random() < 0.5) for _ in range(layers)]
        for a, b in has:
            w.put(a)
            w.put(b)
        if layers:
            w.put(0, 2 * (8 - layers))
        for a, b in has:
            w.put(0, 88 * a)
            w.put(0, 8 * b)

    def vps(self):
        w = Bits()
        w.put(0, 4)
        w.put(3, 2)
        w.put(0, 6)
        w.put(0, 3)
        w.put(1)
        w.put(0xFFFF, 16)
        self.profile(w, 0)
        w.put(1)
        w.ue(4)
        w.ue(0)
        w.ue(0)
        w.put(0, 6)
        w.ue(0)
        w.put(0, 2)
        return self.unit(32, w.done())

    def put_scales(self, w):
        r = self.r
        for size in range(4):
            for m in range(0, 6, 3 if size == 3 else 1):
                own = r.random() < 0.5
                w.put(own)
                if not own:
                    w.ue(r.randrange((m // 3 if size == 3 else m) + 1))
                    continue
                last = 8
                if size > 1:
                    last = r.randrange(1, 60)
                    w.se(last - 8)
                for _ in range(16 if size == 0 else 64):
                    v = r.randrange(256) if r.random() < 0.05 else max(1, min(255, last + r.randrange(-2, 4)))
                    w.se((v - last + 128) % 256 - 128)
                    last = v

    def put_around(self, w, at, before, after):
        """Pictures before and after, with their distance and whether they are used."""
        if at:
            w.put(0)
        w.ue(len(before))
        w.ue(len(after))
        for l in (before, after):
            last = 0
            for d, used in l:
                w.ue(abs(d) - last - 1)
                w.put(used)
                last = abs(d)

    def put_far(self, w, old):
        """The set before, seen from another picture."""
        r = self.r
        far = r.choice([-3, -2, -1, 1, 2])
        w.put(1)
        w.put(far < 0)
        w.ue(abs(far) - 1)
        all = []
        for d in [d for l in old for d, _ in l] + [0]:
            used, stays = r.random() < 0.7, r.random() < 0.5
            w.put(used)
            if not used:
                w.put(stays)
            if used or stays:
                all.append((d + far, used))
        return sorted((a for a in all if a[0] < 0), reverse=True), sorted(a for a in all if a[0] > 0)

    def some_around(self):
        r = self.r
        return tuple([(s * d, r.random() < 0.8) for d in sorted(r.sample(range(1, 9), r.choice([0, 1, 1, 2, 3] if s < 0 else [0, 0, 1, 2])))] for s in (-1, 1))

    def sps(self):
        r, w = self.r, Bits()
        layers = r.choice([0, 0, 0, 1, 2, 6])
        w.put(0, 4)
        w.put(layers, 3)
        w.put(1)
        self.profile(w, layers)
        w.ue(0)
        w.ue(1)
        w.ue(self.size[0])
        w.ue(self.size[1])
        crop = r.random() < 0.3
        w.put(crop)
        if crop:
            for _ in range(4):
                w.ue(r.randrange(3))
        w.ue(self.bits[0] - 8)
        w.ue(self.bits[1] - 8)
        w.ue(self.order_bits - 4)
        all = r.random() < 0.5
        w.put(all)
        for _ in range(layers + 1 if all else 1):
            w.ue(r.choice([0, 1, 2, 4, 5, 6, 15]))
            w.ue(r.choice([0, 0, 1, 2, 4]))
            w.ue(r.choice([0, 0, 1, 3]))
        w.ue(self.least - 3)
        w.ue(self.grid - self.least)
        w.ue(self.least_shape - 2)
        w.ue(self.most_shape - self.least_shape)
        w.ue(r.randrange(self.grid - self.least_shape + 1))
        w.ue(r.randrange(self.grid - self.least_shape + 1))
        self.scales = r.random() < 0.4
        w.put(self.scales)
        if self.scales:
            own = r.random() < 0.5
            w.put(own)
            if own:
                self.put_scales(w)
        w.put(r.random() < 0.6)
        w.put(self.sao)
        pcm = r.random() < 0.4
        w.put(pcm)
        if pcm:
            w.put(r.randrange(self.bits[0]), 4)
            w.put(r.randrange(self.bits[1]), 4)
            least = r.randrange(3, min(self.grid, 5) + 1)
            w.ue(least - 3)
            w.ue(r.randrange(least, min(self.grid, 5) + 1) - least)
            w.put(r.random() < 0.5)
        n = r.choice([0, 1, 3, 6])
        w.ue(n)
        for i in range(n):
            if i and r.random() < 0.5:
                a = self.put_far(w, self.around[-1])
            else:
                a = self.some_around()
                self.put_around(w, i, *a)
            self.around.append(a)
        w.put(self.has_long)
        if self.has_long:
            w.ue(len(self.long))
            for v, used in self.long:
                w.put(v, self.order_bits)
                w.put(used)
        w.put(self.old_moves)
        w.put(r.random() < 0.5)
        vui = r.random() < 0.4
        w.put(vui)
        if vui:
            self.put_vui(w, layers)
        w.put(0)
        return self.unit(33, w.done())

    def put_vui(self, w, layers):
        r = self.r
        w.put(1)
        shape = r.choice([1, 2, 16, 255, 77])
        w.put(shape, 8)
        if shape == 255:
            w.put(r.randrange(65536), 16)
            w.put(r.randrange(65536), 16)
        w.put(1)
        w.put(r.random() < 0.5)
        w.put(1)
        w.put(5, 3)
        w.put(r.random() < 0.5)
        w.put(1)
        for _ in range(3):
            w.put(r.randrange(12), 8)
        for n in (2, 0, 4):
            if n == 0:
                w.put(0, 3)
                continue
            has = r.random() < 0.5
            w.put(has)
            for _ in range(n * has):
                w.ue(r.randrange(9))
        times = r.random() < 0.5
        w.put(times)
        if times:
            w.put(r.randrange(1 << 32), 32)
            w.put(r.randrange(1 << 32), 32)
            w.put(1)
            w.ue(3)
            hrd = r.random() < 0.6
            w.put(hrd)
            if hrd:
                first, second, parts = r.random() < 0.6, r.random() < 0.6, r.random() < 0.5
                w.put(first)
                w.put(second)
                if first or second:
                    w.put(parts)
                    w.put(0, 19 * parts + 8 + 4 * parts + 15)
                parts &= first or second
                for _ in range(layers + 1):
                    fixed, also = r.random() < 0.5, r.random() < 0.5
                    w.put(fixed)
                    if not fixed:
                        w.put(also)
                    quick, count = 0, 0
                    if fixed or also:
                        w.ue(5)
                    else:
                        quick = r.random() < 0.5
                        w.put(quick)
                    if not quick:
                        count = r.randrange(3)
                        w.ue(count)
                    for has in (first, second):
                        for _ in range((count + 1) * has):
                            for _ in range(4 if parts else 2):
                                w.ue(r.randrange(99))
                            w.put(1)
        limits = r.random() < 0.5
        w.put(limits)
        if limits:
            w.put(5, 3)
            for _ in range(5):
                w.ue(r.randrange(17))

    def make_pps(self, i):
        r, w = self.r, Bits()
        some = lambda chance: r.random() < chance
        p = {"id": i, "dependent": some(0.5), "hides": some(0.2), "extra": r.choice([0, 0, 0, 2]), "table": some(0.4), "refs": [r.choice([1, 2, 3, 5]), r.choice([1, 2, 3])]}
        p |= {"qp": r.randrange(-26, 26), "chroma": some(0.4), "weighted": some(0.4), "weighted_b": some(0.4), "waves": some(0.3), "across": some(0.6)}
        p |= {"filter": some(0.6), "changes": some(0.4), "extension": some(0.1), "tiles": some(0.4) and self.wide * self.high > 1}
        w.ue(i)
        w.ue(0)
        w.put(p["dependent"])
        w.put(p["hides"])
        w.put(p["extra"], 3)
        w.put(some(0.5))
        w.put(p["table"])
        w.ue(p["refs"][0] - 1)
        w.ue(p["refs"][1] - 1)
        w.se(p["qp"])
        w.put(some(0.3))
        w.put(some(0.5))
        cuts = some(0.6)
        w.put(cuts)
        if cuts:
            w.ue(r.randrange(self.grid - self.least + 1))
        w.se(r.randrange(-12, 13))
        w.se(r.randrange(-12, 13))
        w.put(p["chroma"])
        w.put(p["weighted"])
        w.put(p["weighted_b"])
        w.put(some(0.3))
        w.put(p["tiles"])
        w.put(p["waves"])
        p["starts"] = [0]
        if p["tiles"]:
            n = [r.randrange(1, min(v, 4) + 1) for v in (self.wide, self.high)]
            w.ue(n[0] - 1)
            w.ue(n[1] - 1)
            even = some(0.4)
            w.put(even)
            at = [[i * v // k for i in range(k + 1)] if even else [0] + sorted(r.sample(range(1, v), k - 1)) + [v] for k, v in zip(n, (self.wide, self.high))]
            if not even:
                for l in at:
                    for a, b in zip(l[:-2], l[1:]):
                        w.ue(b - a - 1)
            w.put(some(0.5))
            sizes = [(d - c) * (b - a) for c, d in zip(at[1], at[1][1:]) for a, b in zip(at[0], at[0][1:])]
            p["places"] = [y * self.wide + x for c, d in zip(at[1], at[1][1:]) for a, b in zip(at[0], at[0][1:]) for y in range(c, d) for x in range(a, b)]
            p["starts"] = [sum(sizes[:i]) for i in range(len(sizes))]
        else:
            p["places"] = list(range(self.wide * self.high))
            if p["waves"]:
                p["starts"] = list(range(0, self.wide * self.high, self.wide))
        w.put(p["across"])
        w.put(p["filter"])
        if p["filter"]:
            p["own"] = some(0.6)
            w.put(p["own"])
            off = p["off"] = some(0.2)
            w.put(off)
            if not off:
                w.se(r.randrange(-6, 7))
                w.se(r.randrange(-6, 7))
        scales = some(0.3)
        w.put(scales)
        if scales:
            self.put_scales(w)
        w.put(p["changes"])
        w.ue(r.randrange(self.grid - 1))
        w.put(p["extension"])
        w.put(0)
        p["unit"] = self.unit(34, w.done())
        return p

    def slice(self, p, kind, unit, level, turn, dependent, own):
        """`own` are the parts of the head that all slices of a picture have."""
        r, w = self.r, Bits()
        some = lambda chance: r.random() < chance
        w.put(turn == 0)
        start = 16 <= unit <= 23
        if start:
            w.put(own["drops"])
        w.ue(p["id"])
        if turn:
            if p["dependent"]:
                w.put(dependent)
            w.put(p["places"][turn], bits_below(self.wide * self.high))
        if not dependent:
            w.put(0, p["extra"])
            w.ue(kind)
            if p["hides"]:
                w.put(own["shown"])
            if unit not in (19, 20):
                w.s += own["refs"]
                if self.old_moves:
                    w.put(own["old"])
            crosses = [self.sao and some(0.8), self.sao and some(0.8), not p.get("off")]
            if self.sao:
                w.put(crosses[0])
                w.put(crosses[1])
            if kind != 2:
                refs = list(p["refs"])
                other = some(0.4)
                w.put(other)
                if other:
                    refs = [r.randrange(1, 6), r.randrange(1, 5)]
                    w.ue(refs[0] - 1)
                    if kind == 0:
                        w.ue(refs[1] - 1)
                lists = 2 if kind == 0 else 1
                if p["changes"] and own["total"] > 1:
                    for l in range(lists):
                        change = some(0.5)
                        w.put(change)
                        for _ in range(refs[l] * change):
                            w.put(r.randrange(own["total"]), bits_below(own["total"]))
                if kind == 0:
                    w.put(some(0.3))
                if p["table"]:
                    w.put(some(0.5))
                if self.old_moves and own["old"] and unit not in (19, 20):
                    first = True
                    if kind == 0:
                        first = some(0.5)
                        w.put(first)
                    if refs[0 if first else 1] > 1:
                        w.ue(r.randrange(refs[0 if first else 1]))
                if (p["weighted"] and kind == 1) or (p["weighted_b"] and kind == 0):
                    shifts = [r.randrange(8), r.randrange(8)]
                    w.ue(shifts[0])
                    w.se(shifts[1] - shifts[0])
                    for l in range(lists):
                        has = [[some(0.6) for _ in range(refs[l])] for _ in range(2)]
                        for h in has:
                            for v in h:
                                w.put(v)
                        for i in range(refs[l]):
                            for c in range(2):
                                for _ in range(has[c][i] * (1 + c)):
                                    w.se(r.randrange(-128, 128) if some(0.2) else r.randrange(-3, 4))
                                    w.se(r.randrange(-128, 128) if some(0.2) else r.randrange(-6, 7))
                w.ue(r.randrange(5))
            low = -6 * (self.bits[0] - 8)
            w.se((r.randrange(low, 52) if some(0.4) else r.randrange(20, 45)) - 26 - p["qp"])
            if p["chroma"]:
                w.se(r.randrange(-12, 13))
                w.se(r.randrange(-12, 13))
            if p["filter"] and p["own"]:
                says = some(0.6)
                w.put(says)
                if says:
                    off = some(0.2)
                    w.put(off)
                    crosses[2] = not off
                    if not off:
                        w.se(r.randrange(-6, 7))
                        w.se(r.randrange(-6, 7))
            if p["across"] and any(crosses):
                w.put(some(0.5))
        if p["tiles"] or p["waves"]:
            n = r.choice([0, 0, 1])
            w.ue(n)
            if n:
                w.ue(7)
                w.put(0, 8 * n)
        if p["extension"]:
            w.ue(2)
            w.put(0, 16)
        size = r.choice([30, 200, 1500, 5000])
        body = bytes(r.randrange(256) for _ in range(size))
        return self.unit(unit, w.done() + body, level)

    def refs(self, order):
        """Which pictures are kept, as bits, and how many are used."""
        r, w = self.r, Bits()
        w.put(order, self.order_bits)
        long = []
        if self.around and r.random() < 0.3:
            i = r.randrange(len(self.around))
            w.put(1)
            w.put(i, bits_below(len(self.around)))
            a = self.around[i]
        else:
            w.put(0)
            near = [k for k in self.kept if k != order and r.random() < 0.8]
            if r.random() < 0.1:
                near.append(order - r.randrange(1, 9))
            if self.has_long and near and r.random() < 0.5:
                long = [near.pop(r.randrange(len(near)))]
            near = sorted(set(near) - set(long))[-6:]
            a = [(k - order, r.random() < 0.85) for k in reversed(near) if k < order], [(k - order, r.random() < 0.85) for k in near if k > order]
            self.put_around(w, len(self.around), *a)
        all = [k[1] for l in a for k in l]
        if self.has_long:
            given = r.randrange(3) if self.long else 0
            given = min(given, len(self.long))
            if self.long:
                w.ue(given)
            w.ue(len(long))
            for _ in range(given):
                i = r.randrange(len(self.long))
                w.put(i, bits_below(len(self.long)))
                w.put(0)
                all.append(self.long[i][1])
            for k in long:
                w.put(k, self.order_bits)
                w.put(1)
                cycle = (order >> self.order_bits) - (k >> self.order_bits)
                far = cycle > 0 and r.random() < 0.7
                w.put(far)
                if far:
                    w.ue(cycle)
                all.append(True)
        self.kept = [order + d for l in a for d, _ in l] + long
        return w.s, sum(all)

    def picture(self):
        r = self.r
        all = self.wide * self.high
        level = 0
        if self.count == 0 or r.random() < 0.08:
            unit = r.choice([19, 20, 21, 16, 17, 18])
        elif self.waits and r.random() < 0.5:
            unit = r.choice([6, 7, 8, 9])
        else:
            unit = r.choice([1, 1, 1, 0, 2, 3, 4, 5])
            level = r.choice([0, 0, 1, 2]) if unit > 1 else r.choice([0, 0, 0, 1])
        if unit in (19, 20):
            self.order, self.kept, order = 0, [], 0
        else:
            order = max(0, self.order + r.choice([1, 1, 2, 4, -1, -2, 3])) if unit > 9 or unit < 6 else max(0, self.order - r.randrange(1, 4))
            while order in self.kept:
                order += 1
        own = {"drops": r.random() < 0.3, "shown": r.random() < 0.8, "old": r.random() < 0.8, "refs": [], "total": 0}
        if unit not in (19, 20):
            own["refs"], own["total"] = self.refs(order)
        self.waits = unit > 15
        if unit > 9 or unit < 6:
            self.order = order
        self.kept.append(order)
        kinds = [2] if unit > 15 or not own["total"] else r.choice([[0], [1], [0, 1, 2], [0, 1], [2]])
        units, turn = [], 0
        p = r.choice(self.pps)
        while turn < all:
            units.append(self.slice(p, r.choice(kinds), unit, level, turn, turn > 0 and p["dependent"] and r.random() < 0.6, own))
            later = [s for s in p["starts"] if s > turn]
            turn = r.choice(later) if later and r.random() < 0.5 else turn + r.randrange(1, all + 1)
        if r.random() < 0.03:
            units[-1] = damage(r, units[-1])
        if r.random() < 0.05:
            units.append(self.unit(r.choice([36, 37, 39]), b"\x80"))
        self.count += 1
        return units


def made(r):
    Film = {H264: H264Film, Hevc: HevcFilm}[CODEC]
    now = Film(r)
    films, all = [now], []
    # Some change their settings on the way, and half of those their size.
    if r.random() < 0.4:
        films += [Film(r, r.choice([None, now.size])) for _ in range(r.choice([1, 2]))]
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
