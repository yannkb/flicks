"""Makes pictures for the comparison of what is drawn: `colors.py OUT SEED COUNT`, or `colors.py OUT 4k` for the times.

Each has 15 numbers of 4 bytes, then its brightness and its colours: width, height, what is shown (x, y, width, height),
bytes per line of both, bytes of both, width and height to draw, nothing, the kind of colours, and the peak in cd/m².
"""

import random
import struct
import sys


def picture(out, size, crop, strides, planes, to, how, peak):
    out.append(struct.pack("<14If", *size, *crop, *strides, *map(len, planes), *to, 0, how, peak))
    out.extend(planes)


def plane(r, width, rows, stride, ten, kind):
    d = bytearray(r.randbytes(stride * rows) if sys.version_info >= (3, 9) else stride * rows)
    if kind:
        base, step, up = r.randrange(1024), r.choice([1, 3, 7, 40]), r.choice([0, 2, 9])
        for y in range(rows):
            for x in range(width):
                v = (base + x * step + y * up) % 1024
                if ten:
                    struct.pack_into("<H", d, y * stride + x * 2, v << 6)
                else:
                    d[y * stride + x] = v >> 2
    return bytes(d[: stride * (rows - 1) + width * (2 if ten else 1)])


def main():
    out = []
    if sys.argv[2] == "4k":
        r = random.Random(1)
        for how in (0b0000010, 0b1100101, 0b1110101):
            planes = r.randbytes(3840 * 2160 * 2), r.randbytes(3840 * 2160)
            picture(out, (3840, 2160), (0, 0, 3840, 2160), (7680, 7680), planes, (3840, 2160), how | 1, 1000.0)
    else:
        r = random.Random(int(sys.argv[2]))
        for _ in range(int(sys.argv[3])):
            w, h = (2 * r.choice([1, 2, 5, r.randint(1, 80)]) for _ in range(2))
            how = r.randrange(128)
            if how >> 1 & 3 == 3:
                how ^= 2
            ten = how & 1
            x, y = r.choice([(0, 0), (r.randrange(w), r.randrange(h))])
            crop = [x, y, r.choice([w - x, r.randint(1, w - x)]), r.choice([h - y, r.randint(1, h - y)])]
            strides = [w * (1 + ten) + r.choice([0, 4, 64, 256]) for _ in range(2)]
            planes = [plane(r, w, h, strides[0], ten, r.random() < 0.6), plane(r, w, h // 2, strides[1], ten, r.random() < 0.6)]
            to = [r.choice([1, crop[2], r.randint(1, 300)]), r.choice([1, crop[3], r.randint(1, 200)])]
            peak = r.choice([1000.0, 203.0, 203.5, 400.0, 4000.0, 10000.0, r.uniform(203, 10000)])
            size = [w, h]
            wrong = r.randrange(200)
            if wrong == 0:
                r.choice([size, strides, to])[r.randrange(2)] = r.choice([0, 1, 3, 8194, 16385, 1 << 31, (1 << 32) - 1])
            elif wrong == 1:
                crop[r.randrange(4)] = r.choice([0, 161, (1 << 32) - 1])
            elif wrong == 2:
                peak = r.choice([0.0, -1.0, 202.9, 10001.0, float("inf"), float("nan")])
            elif wrong == 3:
                i = r.randrange(2)
                planes[i] = planes[i][:-1]
            elif wrong == 4:
                strides[r.randrange(2)] += r.choice([1, 2, 3])
            picture(out, size, crop, strides, planes, to, how, peak)
    with open(sys.argv[1], "wb") as f:
        f.writelines(out)


main()
