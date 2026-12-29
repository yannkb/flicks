"""Makes AV1 films for the comparison of decoders: `obus.py OUT SEED COUNT [FILE.ivf...]`.

What it writes is a list of records, as in `pictures.py`. First each file as it is, then COUNT damaged copies. Without
files, COUNT films whose heads are right (mostly) and use everything there is, and whose blocks are noise.
"""

import random
import struct
import sys
from pathlib import Path

KEY, INTER, ALONE, SWITCH = range(4)
NOBODY = 7


def record(kind, body=b""):
    return struct.pack(">IB", len(body) + 1, kind) + bytes(body)


def film(all):
    return record(0) + b"".join(record(1, p) for p in all) + record(2)


def samples(d):
    """The samples of an IVF file."""
    out, at = [], 32
    while at + 12 <= len(d):
        size = struct.unpack_from("<I", d, at)[0]
        out.append(d[at + 12 : at + 12 + size])
        at += 12 + size
    return out


def size_of(n):
    out = bytearray()
    while True:
        out.append(n & 127 | (128 if n > 127 else 0))
        n >>= 7
        if not n:
            return bytes(out)


def obu(kind, body, layer=None, sized=True):
    head = kind << 3 | (4 if layer else 0) | (2 if sized else 0)
    more = bytes([layer[0] << 5 | layer[1] << 3]) if layer else b""
    return bytes([head]) + more + (size_of(len(body)) if sized else b"") + bytes(body)


class Bits:
    """Chooses values, and writes them down."""

    def __init__(self, r):
        self.r, self.all = r, []

    def number(self, n, v=None):
        v = self.r.getrandbits(n) if v is None and n else v or 0
        self.all += [v >> i & 1 for i in range(n - 1, -1, -1)]
        return v

    def flag(self, p=0.5):
        return self.number(1, int(self.r.random() < p if isinstance(p, float) else p))

    def signed(self, n, v=None):
        v = self.r.choice([0, 1, -1, self.r.randrange(-(1 << n - 1), 1 << n - 1)]) if v is None else v
        self.number(n, v & (1 << n) - 1)
        return v

    def below(self, n, v=None):
        v = self.r.randrange(n) if v is None else v
        if n <= 1:
            return 0
        w = n.bit_length()
        m = (1 << w) - n
        if v < m:
            self.number(w - 1, v)
        else:
            self.number(w - 1, v + m >> 1)
            self.number(1, v + m & 1)
        return v

    def bytes(self, end=True):
        b = self.all + ([1] if end else [])
        b += [0] * (-len(b) % 8)
        return bytes(int("".join(map(str, b[i : i + 8])), 2) for i in range(0, len(b), 8))


class Film:
    def __init__(self, r):
        self.r = r
        most = r.choice([40, 80, 200, 330])
        self.width, self.height = r.randint(1, most), r.randint(1, most)
        self.short = r.random() < 0.05
        self.bits = r.choice([8, 8, 10])
        self.tools = r.choice([0.1, 0.5, 0.9, 1.0])
        self.layers = r.choice([0] * 9 + [0x103, 0x301, 0x303, 0x101])
        self.numbered = r.random() < 0.15 and not self.short
        self.id_less, self.id_bits = r.randint(4, 9), r.randint(10, 14)
        self.past = [None] * 8
        self.screeny = r.random() < 0.35
        self.id = 0
        self.order = 0

    def head(self):
        """The head of the film (5.5)."""
        r, b, p = self.r, Bits(self.r), self.tools
        b.number(3, 0)
        b.flag(self.short)
        b.flag(self.short)
        self.has_times = self.even = False
        self.choices = [(self.layers, False)]
        if self.short:
            b.number(5, 8)
        else:
            if b.flag(0.15):
                b.number(32, 1)
                b.number(32, 30)
                self.even = b.flag()
                if self.even:
                    b.number(3, 2)
                self.has_times = b.flag()
                if self.has_times:
                    delay = b.number(5, r.randrange(32)) + 1
                    b.number(32)
                    self.free_bits = b.number(5, r.randrange(32)) + 1
                    self.show_bits = b.number(5, r.randrange(32)) + 1
            has_delay = b.flag(0.2)
            n = r.choice([1, 1, 2])
            b.number(5, n - 1)
            self.choices = []
            for i in range(n):
                layers = b.number(12, self.layers if i == 0 else r.choice([0, 0x101]))
                if b.number(5, r.choice([8, 8, 4])) > 7:
                    b.flag()
                timed = bool(self.has_times and b.flag())
                if timed:
                    b.number(delay)
                    b.number(delay)
                    b.flag()
                if has_delay and b.flag():
                    b.number(4)
                self.choices.append((layers, timed))
        w = max(self.width.bit_length(), r.choice([4, 9, 16]))
        h = max(self.height.bit_length(), r.choice([4, 9, 16]))
        self.wb, self.hb = w, h
        b.number(4, w - 1)
        b.number(4, h - 1)
        b.number(w, self.width - 1)
        b.number(h, self.height - 1)
        if not self.short:
            b.flag(self.numbered)
            if self.numbered:
                b.number(4, self.id_less - 2)
                b.number(3, min(self.id_bits - self.id_less - 1, 7))
                self.id_bits = min(self.id_bits - self.id_less - 1, 7) + self.id_less + 1
        self.large = b.flag()
        b.flag(p)
        b.flag(p)
        self.bends = self.ordered = self.old_moves = 0
        self.screen, self.whole, self.order_bits = 2, 2, 0
        if not self.short:
            b.flag(p)
            b.flag(p)
            self.bends = b.flag(p)
            b.flag(p)
            self.ordered = b.flag(0.9)
            if self.ordered:
                b.flag(p)
                self.old_moves = b.flag(p)
            if not b.flag(0.8):
                self.screen = b.flag(self.screeny)
            if self.screen and not b.flag(0.8):
                self.whole = b.flag()
            if self.ordered:
                self.order_bits = b.number(3, r.choice([2, 4, 6, 7])) + 1
        self.widens, self.directions, self.restores = b.flag(p), b.flag(0.7), b.flag(0.7)
        b.flag(self.bits == 10)
        b.flag(0)
        if b.flag(0.3):
            b.number(24, r.choice([0x010101, 0x090F09, 0x010D06, 0x020200]))
        b.flag()
        b.number(2)
        self.own_v = b.flag(0.3)
        self.grain = b.flag(0.3)
        return b.bytes()

    def apart(self, a, b):
        if not self.ordered:
            return 0
        d, m = a - b, 1 << self.order_bits - 1
        return (d & m - 1) - (d & m)

    def picture(self, first, layer=(0, 0)):
        """The head of a picture (5.9), and what tiles need of it. None for one that is only shown again."""
        r, b, h = self.r, Bits(self.r), {}
        self.cut = None
        ready = [i for i in range(8) if self.past[i]]
        kind = KEY if first or not ready else r.choices([KEY, INTER, ALONE, SWITCH], [4, 80, 10, 6])[0]
        if kind == INTER and len(ready) < 8 and r.random() < 0.9:
            kind = ALONE
        shown = showable = 1
        robust = False
        if not self.short:
            if ready and not first and b.flag(0.08):
                i = b.number(3, r.choice(ready))
                if self.has_times and not self.even:
                    b.number(self.show_bits)
                if self.numbered:
                    b.number(self.id_bits, self.past[i]["id"])
                if self.past[i]["kind"] == KEY:
                    self.past = [self.past[i]] * 8
                return b.bytes(), None
            if not ready or first:
                b.flag(0)
            b.number(2, kind)
            shown = b.flag(1 if first else 0.8)
            if shown and self.has_times and not self.even:
                b.number(self.show_bits)
            if not shown:
                showable = b.flag(0.8)
            robust = kind == SWITCH or (kind == KEY and shown)
            if not robust:
                robust = b.flag(0.15)
        else:
            kind = KEY
            robust = True
        alone = kind in (KEY, ALONE)
        if kind == KEY and shown:
            for i in range(8):
                self.past[i] = None
        learns = not b.flag(0.1)
        screen = b.flag(self.screeny) if self.screen == 2 else self.screen == 1
        whole = 0
        if screen:
            whole = b.flag(0.3) if self.whole == 2 else self.whole == 1
        if alone:
            whole = 1
        if self.numbered:
            self.id = (self.id + r.randint(1, 3)) % (1 << self.id_bits)
            b.number(self.id_bits, self.id)
            far = 1 << self.id_less
            for i in range(8):
                if self.past[i]:
                    id = self.past[i]["id"]
                    if self.id > far and (id > self.id or id < self.id - far) or self.id <= far and self.id < id < (1 << self.id_bits) + self.id - far:
                        self.past[i] = None
        own_size = kind == SWITCH or (not self.short and b.flag(0.25))
        self.order += r.choice([1, 1, 1, 2, -1, -2, 4])
        order = b.number(self.order_bits, self.order % (1 << self.order_bits) if self.order_bits else 0)
        ready = [i for i in range(8) if self.past[i]]
        lead = NOBODY
        if not alone and not robust:
            lead = b.number(3, r.choice([0, 1, 2, 3, 4, 5, 6, 7]))
        if self.has_times and b.flag(0.3):
            for layers, timed in self.choices:
                if timed and (layers == 0 or (layers >> layer[0] & 1 and layers >> layer[1] + 8 & 1)):
                    b.number(self.free_bits)
        keep = 255 if kind == SWITCH or (kind == KEY and shown) else b.number(8, r.choice([255 if first else 0, 1 << r.randrange(8), r.randrange(256)]))
        if kind == ALONE and keep == 255:
            keep = 255
        if (not alone or keep != 255) and robust and self.ordered:
            for i in range(8):
                v = self.past[i]["order"] if self.past[i] else 0
                w = b.number(self.order_bits, v if r.random() < 0.995 else None)
                if w != v:
                    self.past[i] = None
        ready = [i for i in range(8) if self.past[i]]
        refs = []
        copies = 0
        if alone:
            self.sizes(b, h, own_size, [])
            if screen and h["wide"] == h["width"]:
                copies = b.flag(0.6)
        else:
            if not ready:
                return None
            if self.ordered:
                short = b.flag(0.2 if len(ready) == 8 else 0)
            else:
                short = 0
            if short:
                a, c = b.number(3), b.number(3)
                refs = self.guess(order, a, c)
            for i in range(7):
                if not short:
                    refs.append(b.number(3, r.choice(ready)))
                if self.numbered:
                    b.number(self.id_less, (self.id - self.past[refs[i]]["id"] - 1) % (1 << self.id_less))
            found = False
            if own_size and not robust:
                for i in refs:
                    p = self.past[i]
                    if b.flag(0.3 if self.fits(p["width"], p["height"], refs) else 0):
                        h["width"], h["height"] = p["width"], p["height"]
                        self.widen(b, h, refs)
                        found = True
                        break
            if not found:
                self.sizes(b, h, own_size, refs)
            fine = 0 if whole else b.flag()
            if not b.flag(0.7):
                b.number(2)
            b.flag(0.8)
            if not robust and self.old_moves:
                b.flag(0.8)
        if not self.short and learns:
            b.flag(0.3)
        steps = self.past[refs[lead]]["steps"] if lead != NOBODY else [None] * 8
        first_of = self.past[refs[lead]]["owns_first"] if lead != NOBODY else False
        self.tiles(b, h)
        base = b.number(8, r.choice([0, 0, r.randrange(256), r.randrange(30), r.randrange(256), 255]))
        same = True

        def more():
            if b.flag(0.1):
                return b.signed(7)
            return 0

        same &= more() == 0
        apart = self.own_v and b.flag()
        for _ in range(4 if apart else 2):
            same &= more() == 0
        if b.flag(0.3):
            b.number(4)
            b.number(4)
            if self.own_v:
                b.number(4)
        on = b.flag(0.35)
        if on:
            fresh = lead == NOBODY
            given = fresh or b.flag(0.7)
            if not fresh and given:
                b.flag()
            if fresh or b.flag(0.6):
                steps, first_of = [None] * 8, False
                for i in range(8):
                    for k in range(8):
                        if b.flag([0.5, 0.2, 0.2, 0.2, 0.2, 0.05, 0.03, 0.03][k]):
                            if k == 0:
                                v = b.signed(9)
                                steps[i] = max(-255, min(255, v))
                            elif k < 5:
                                b.signed(7)
                            elif k == 5:
                                b.number(3, 0 if alone else r.randrange(8))
                            first_of |= k >= 5
        else:
            steps, first_of = [None] * 8, False
        change = base > 0 and b.flag(0.3)
        if change:
            b.number(2)
            if not copies and b.flag():
                b.number(2)
                b.flag()
        exact = same and all(max(0, min(255, base + (s or 0))) == 0 for s in steps)
        if not exact and not copies:
            levels = [b.number(6, r.choice([0, r.randrange(64), r.randrange(20)])) for _ in range(2)]
            if any(levels):
                b.number(6)
                b.number(6)
            b.number(3, r.choice([0, 0, r.randrange(8)]))
            if b.flag(0.7) and b.flag():
                for _ in range(10):
                    if b.flag(0.3):
                        b.signed(7)
            if self.directions:
                b.number(2)
                n = b.number(2)
                for _ in range(1 << n):
                    b.number(12)
        if not (exact and h["wide"] == h["width"]) and not copies and self.restores:
            how = [b.number(2) for _ in range(3)]
            if any(how):
                if self.large:
                    b.flag()
                elif b.flag():
                    b.flag()
                if how[1] or how[2]:
                    b.flag()
        if not exact:
            b.flag(0.8)
        pairs = 0 if alone else b.flag(0.8)
        if pairs and self.ordered and self.can_skip(order, refs):
            b.flag(0.8)
        if not alone and not robust and self.bends:
            b.flag(0.9)
        b.flag(0.2)
        if not alone:
            before = self.past[refs[lead]]["global"] if lead != NOBODY else [[0, 0, 65536, 0, 0, 65536]] * 8
            h["global"] = self.moves(b, before, fine)
        else:
            h["global"] = [[0, 0, 65536, 0, 0, 65536]] * 8
        if self.grain and (shown or showable):
            self.noise(b, kind)
        h |= dict(kind=kind, keep=keep, order=order, id=self.id, steps=steps, owns_first=first_of)
        for i in range(8):
            if keep >> i & 1:
                self.past[i] = h
        return b, h

    def fits(self, w, h, refs):
        for i in refs:
            p = self.past[i]
            if 2 * w < p["width"] or 2 * h < p["height"] or w > 16 * p["width"] or h > 16 * p["height"]:
                return False
        return True

    def sizes(self, b, h, own, refs):
        r = self.r
        h["width"], h["height"] = self.width, self.height
        if own:
            for _ in range(20):
                w, v = self.width, self.height
                if r.random() < 0.7:
                    w, v = r.randint(max(1, w // 2), w), r.randint(max(1, v // 2), v)
                if self.fits(w, v, refs):
                    break
            h["width"], h["height"] = w, v
            b.number(self.wb, w - 1)
            b.number(self.hb, v - 1)
        self.widen(b, h, refs)
        if b.flag(0.1):
            b.number(32)

    def widen(self, b, h, refs):
        by = self.r.randint(9, 16) if self.widens and self.r.random() < 0.3 else 8
        if not self.fits((h["width"] * 8 + by // 2) // by, h["height"], refs) and self.r.random() < 0.98:
            by = 8
        if self.widens and b.flag(by > 8):
            b.number(3, by - 9)
        h["wide"] = (h["width"] * 8 + by // 2) // by
        h["cols"], h["rows"] = (h["wide"] + 7 >> 3) * 2, (h["height"] + 7 >> 3) * 2

    def guess(self, order, last, gold):
        """7.8."""
        found = [last, None, None, gold, None, None, None]
        used = {last, gold}
        away = [self.apart(p["order"], order) for p in self.past]
        for n, k in enumerate([6, 4, 5, 1, 2, 4, 5, 6]):
            if found[k] is not None:
                continue
            best = None
            for i in range(8):
                if i in used or (n < 3) != (away[i] >= 0):
                    continue
                if best is None or (away[i] < away[best] if n in (1, 2) else away[i] >= away[best]):
                    best = i
            if best is not None:
                found[k] = best
                used.add(best)
        first = away.index(min(away))
        return [first if f is None else f for f in found]

    def can_skip(self, order, refs):
        orders = [self.past[i]["order"] for i in refs]
        one = two = None
        for i, o in enumerate(orders):
            d = self.apart(o, order)
            if d < 0 and (one is None or self.apart(o, orders[one]) > 0):
                one = i
            if d > 0 and (two is None or self.apart(o, orders[two]) < 0):
                two = i
        if one is None:
            return False
        if two is not None:
            return True
        return any(self.apart(o, orders[one]) < 0 for o in orders)

    def tiles(self, b, h):
        r = self.r
        shift = 5 if self.large else 4
        cols, rows = h["cols"] + (1 << shift) - 1 >> shift, h["rows"] + (1 << shift) - 1 >> shift

        def doublings(size, target):
            k = 0
            while size << k < target:
                k += 1
            return k

        if b.flag(0.6):
            across = down = 0
            while across < doublings(1, min(cols, 64)) and b.flag(0.6):
                across += 1
            while down < doublings(1, min(rows, 64)) and b.flag(0.6):
                down += 1
            step, line = cols + (1 << across) - 1 >> across, rows + (1 << down) - 1 >> down
            n, m = -(-cols // step), -(-rows // line)
        else:
            at, n = 0, 0
            while at < cols:
                at += b.below(min(cols - at, 4096 >> shift + 2)) + 1
                n += 1
            across = doublings(1, n)
            at, m = 0, 0
            widest = 0
            # One tile isn't limited in height here, as pictures are small.
            while at < rows:
                at += b.below(min(rows - at, max(rows * cols // max(1, 1), 1))) + 1
                m += 1
            down = doublings(1, m)
        h["tiles"], h["log"], h["bytes"] = n * m, across + down, 0
        if across + down:
            b.number(across + down, r.randrange(n * m))
            h["bytes"] = b.number(2, 3) + 1

    def moves(self, b, before, fine):
        """5.9.24."""
        out = [[0, 0, 65536, 0, 0, 65536] for _ in range(8)]
        r = self.r

        def near(n, v):
            """A number below `n`: like the reader, but by chance."""
            v0, k, at, more = 0, 3, 0, False
            while True:
                size = 1 << k
                if n <= at + 3 * size:
                    v0 = b.below(n - at) + at
                    break
                if not b.flag(0.4):
                    v0 = b.number(k) + at
                    break
                if more:
                    k += 1
                more = True
                at += size

            def around(near, v):
                return v if v > 2 * near else near - (v + 1 >> 1) if v & 1 else near + (v >> 1)

            return around(v, v0) if v << 1 <= n else n - 1 - around(n - 1 - v, v0)

        def part(old, i, bits, exact):
            shift = 16 - exact
            one = 1 if i in (2, 5) else 0
            most = 1 << bits
            v = near(2 * most + 1, (old >> shift) - (one << exact) + most) - most
            return (v << shift) + (one << 16)

        for ref in range(1, 8):
            kind = 0 if not b.flag(0.3) else 2 if b.flag(0.4) else 1 if b.flag(0.4) else 3
            m = out[ref]
            if kind >= 2:
                for i in range(2, 6 if kind == 3 else 4):
                    m[i] = part(before[ref][i], i, 12, 15)
                if kind == 2:
                    m[4], m[5] = -m[3], m[2]
            if kind >= 1:
                coarse = 0 if fine else 1
                for i in range(2):
                    m[i] = part(before[ref][i], i, 9 - coarse, 3 - coarse) if kind == 1 else part(before[ref][i], i, 12, 6)
        return out

    def noise(self, b, kind):
        """The film grain (5.9.30)."""
        r = self.r
        if not b.flag(0.8):
            return
        b.number(16)
        if kind == INTER and not b.flag(0.8):
            b.number(3)
            return

        def points(most):
            n = b.number(4, r.randint(0, most))
            for v in sorted(r.sample(range(256), n)):
                b.number(8, v)
                b.number(8)
            return n

        n = [points(14), 0, 0]
        by_luma = b.flag(0.3)
        if not by_luma and n[0]:
            n[1:] = [points(10), points(10)]
        b.number(2)
        lag = b.number(2)
        m = 2 * lag * (lag + 1)
        # Values close to 128 don't let the noise explode.
        near = r.random() < 0.7
        if n[0]:
            for _ in range(m):
                b.number(8, r.randint(108, 148) if near else None)
            m += 1
        for p in (1, 2):
            if by_luma or n[p]:
                for _ in range(m):
                    b.number(8, r.randint(108, 148) if near else None)
        b.number(4)
        for p in (1, 2):
            if n[p]:
                b.number(25)
        b.number(2)

    def tile(self):
        r = self.r
        n = r.choice([1, 5, 40, 400, 3000])
        return bytes(r.getrandbits(8) for _ in range(r.randint(1, n)))

    def unit(self, first):
        """All of one time: usually one picture that is shown."""
        r = self.r
        out = [obu(2, b"")]
        if first or r.random() < 0.1:
            if not first and r.random() < 0.3:
                # The next picture has to start anew, with other settings.
                self.__init__(r)
                first = True
            elif not first:
                return b"".join(out)
            out.append(obu(1, self.head()))
        if r.random() < 0.1:
            out.append(obu(r.choice([5, 15, 8, 0, 9]), r.randbytes(r.randrange(20))))
        for n in range(r.choice([1, 1, 1, 2, 3])):
            layer = (r.randrange(2), r.randrange(2)) if self.layers and not first else (0, 0)
            kept = not self.layers or (self.layers >> layer[0] & 1 and self.layers >> layer[1] + 8 & 1)
            before = list(self.past), self.id, self.order
            p = self.picture(first and n == 0, layer)
            mark = layer if self.layers or r.random() < 0.05 else None
            if not kept:
                self.past, self.id, self.order = before
            if p is None:
                self.past, self.id, self.order = before
                continue
            if p[1] is None:
                out.append(obu(3, p[0], mark))
                continue
            b, h = p
            tiles = [self.tile() for _ in range(h["tiles"])]
            groups, at = [], 0
            while at < len(tiles):
                to = r.randint(at + 1, len(tiles)) if r.random() < 0.5 else len(tiles)
                g = Bits(r)
                if len(tiles) > 1:
                    if g.flag(1 if at or to < len(tiles) else 0.3):
                        g.number(h["log"], at)
                        g.number(h["log"], to - 1)
                body = b"".join((len(t) - 1).to_bytes(h["bytes"], "little") + t if i + 1 < to else t for i, t in enumerate(tiles[at:to], at))
                groups.append(g.bytes(False) + body)
                at = to
            if r.random() < 0.5:
                out.append(obu(6, b.bytes(False) + groups[0], mark))
                out += [obu(4, g, mark) for g in groups[1:]]
            else:
                out.append(obu(3, b.bytes(), mark))
                # An old picture is shown before the tiles come.
                ready = [i for i in range(8) if before[0][i]]
                if kept and ready and not (self.short or self.numbered or self.has_times) and r.random() < 0.08:
                    i = r.choice(ready)
                    out += [obu(2, b""), obu(3, bytes([128 | i << 4 | 8]), mark)]
                    if before[0][i]["kind"] == KEY:
                        self.past = [h if h["keep"] >> k & 1 else before[0][i] for k in range(8)]
                for g in groups:
                    if r.random() < 0.1:
                        out.append(obu(7, b.bytes(), mark))
                    out.append(obu(4, g, mark))
        return b"".join(out)


def parts(d):
    """The OBUs of a sample."""
    out, at = [], 0
    while at < len(d):
        k, size, shift, more = at + 1 + (d[at] >> 2 & 1), 0, 0, True
        while more:
            size |= (d[k] & 127) << shift
            more = d[k] > 127
            shift += 7
            k += 1
        out.append(d[at : k + size])
        at = k + size
    return out


def made_up(r):
    f = Film(r)
    out = record(0)
    cut = r.random() < 0.2
    for i in range(r.choice([1, 3, 8, 14])):
        for p in parts(f.unit(i == 0)) if cut else [f.unit(i == 0)]:
            out += record(1, p)
        if r.random() < 0.04:
            out += record(2)
    return out + record(2)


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
    all = list(all[: r.choice([2, 4, 10])])
    for _ in range(r.choice([1, 1, 2])):
        what, at = r.randrange(10), r.randrange(len(all))
        if what < 7:
            all[at] = damage(r, all[at])
        elif what == 7 and len(all) > 1:
            del all[at]
        elif what == 8:
            all.insert(at, all[r.randrange(len(all))])
        else:
            all[at] = all[at][: r.randrange(len(all[at]) + 1)]
    return film(all)


def main():
    out, seed, count, *files = sys.argv[1:]
    r = random.Random(int(seed))
    all = [samples(Path(f).read_bytes()) for f in files]
    with open(out, "wb") as o:
        for a in all:
            o.write(film(a))
        for i in range(int(count)):
            if all:
                o.write(damaged(r, r.choice(all)))
            else:
                o.write(made_up(random.Random(f"{seed} {i}")))


if __name__ == "__main__":
    main()
