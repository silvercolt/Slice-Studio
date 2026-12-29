"""QIDI preview comments from the actual plate STL. No printer commands."""

import array
import base64
import math
import re
import struct
import unicodedata
import zlib


def label(name):
    name = re.sub(r"(?i)\.stl$", "", name)
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub("[^A-Za-z0-9]+", "-", name).strip("-")[:56].strip("-") or "Print"


def triangles(data):
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack_from("<I", data, 80)[0]:
        for a in struct.iter_unpack("<12fH", memoryview(data)[84:]):
            yield a[3:12]
    else:
        v = []
        for line in data.splitlines():
            a = line.split()
            if a and a[0].lower() == b"vertex":
                v.extend(map(float, a[1:4]))
                if len(v) == 9:
                    yield v
                    v = []


def project(v):
    x, y, z = v
    X = 0.916 * x + 0.4 * y
    Y = -0.4 * x + 0.916 * y
    return X, -0.78 * Y - 0.626 * z, 0.78 * z - 0.626 * Y


def viewport(data, N):
    xl = yl = 1e12
    xh = yh = -1e12
    for a in triangles(data):
        for i in (0, 3, 6):
            x, y, _ = project(a[i : i + 3])
            xl = min(xl, x)
            xh = max(xh, x)
            yl = min(yl, y)
            yh = max(yh, y)
    s = 0.91 * N / max(xh - xl, yh - yl)
    dx = N / 2 - (xl + xh) * s / 2
    dy = N / 2 - (yl + yh) * s / 2
    return s, dx, dy


def encode_preview(pix, N, n):
    def block(tag, d):
        return struct.pack(">I", len(d)) + tag + d + struct.pack(">I", zlib.crc32(tag + d))

    out = bytearray()
    for j in range(n):
        out.append(0)
        for i in range(n):
            c = count = tot = 0
            for y in range(j * N // n, (j + 1) * N // n):
                for x in range(i * N // n, (i + 1) * N // n):
                    v = pix[y * N + x]
                    tot += 1
                    if v:
                        c += v
                        count += 1
            c //= max(1, count)
            out.extend((c * 94 // 100, c, min(255, c + 9), 255 * count // tot))
    return (
        b"\x89PNG\r\n\x1a\n"
        + block(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
        + block(b"IDAT", zlib.compress(out, 9))
        + block(b"IEND", b"")
    )


def draw(data):
    N = 544
    s, dx, dy = viewport(data, N)
    depth = array.array("f", [-1e15]) * (N * N)
    pix = bytearray(N * N)

    def pt(v):
        x, y, z = project(v)
        return x * s + dx, y * s + dy, z * s

    for a in triangles(data):
        x, y, z = pt(a[:3])
        u, v, w = pt(a[3:6])
        p, q, r = pt(a[6:])
        left = max(0, math.ceil(min(x, u, p)))
        h = min(N - 1, int(max(x, u, p)))
        t = max(0, math.ceil(min(y, v, q)))
        b = min(N - 1, int(max(y, v, q)))
        if left > h or t > b:
            continue
        u -= x
        v -= y
        w -= z
        p -= x
        q -= y
        r -= z
        det = u * q - v * p
        if abs(det) < 1e-10:
            continue
        nx = v * r - w * q
        ny = w * p - u * r
        light = (0.49 * nx + 0.52 * ny - 0.69 * det) / math.sqrt(nx * nx + ny * ny + det * det)
        c = int(110 + 132 * max(0, light) + 28 * min(0, light))
        for j in range(t, b + 1):
            for i in range(left, h + 1):
                m = ((i - x) * q - (j - y) * p) / det
                if not 0 <= m <= 1:
                    continue
                n = ((j - y) * u - (i - x) * v) / det
                if n < 0 or m + n > 1.0000001:
                    continue
                d = z + m * w + n * r
                k = j * N + i
                if d > depth[k]:
                    depth[k] = d
                    pix[k] = c
    for k, c in enumerate(pix):
        if c and (depth[k - 1] > depth[k] + 4 or depth[k - N] > depth[k] + 4):
            pix[k] = c * 2 // 3

    return {n: encode_preview(pix, N, n) for n in (96, 272)}


def attach(raw, data, name):
    marker = b"; HEADER_BLOCK_END"
    if raw.count(marker) != 1:
        raise ValueError("Unrecognized QIDI header")
    parts = ["; Model label: " + label(name)]
    if b"; thumbnail begin " not in raw:
        for n, img in draw(data).items():
            a = base64.b64encode(img).decode()
            parts += ["; THUMBNAIL_BLOCK_START", f"; thumbnail begin {n}x{n} {len(a)}"]
            parts += ["; " + a[i : i + 76] for i in range(0, len(a), 76)]
            parts += ["; thumbnail end", "; THUMBNAIL_BLOCK_END"]
    assert all(s.startswith("; ") and "\n" not in s and "\r" not in s for s in parts)
    return raw.replace(marker, marker + b"\n" + "\n".join(parts).encode("ascii"), 1)
