import math
import struct

N = 144


def ring(z, r, depth):
    return [
        (
            (r + (depth if i % 6 in (2, 3) else 0)) * math.cos(i * 2 * math.pi / N + z * 0.012),
            (r + (depth if i % 6 in (2, 3) else 0)) * math.sin(i * 2 * math.pi / N + z * 0.012),
            z,
        )
        for i in range(N)
    ]


rings = (
    [ring(0, 26, 0), ring(1, 27, 1.2)]
    + [ring(z, 27, 2.1) for z in range(2, 67, 2)]
    + [ring(67, 27, 1.1), ring(68, 26, 0), ring(68, 25.5, 0), ring(67, 25, 0), ring(2, 25, 0)]
)
tris = []
for i in range(N):
    j = (i + 1) % N
    tris.extend([((0, 0, 0), rings[0][j], rings[0][i]), ((0, 0, 2), rings[-1][i], rings[-1][j])])
    for a, b in zip(rings, rings[1:], strict=False):
        tris.extend([(a[i], a[j], b[j]), (a[i], b[j], b[i])])
with open("dashboard/static/twist.stl", "wb") as f:
    f.write(struct.pack("<80sI", b"Twist cup | millimetres", len(tris)))
    for a, b, c in tris:
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = [u[(i + 1) % 3] * v[(i + 2) % 3] - u[(i + 2) % 3] * v[(i + 1) % 3] for i in range(3)]
        length = math.sqrt(sum(x * x for x in n))
        f.write(struct.pack("<12fH", *[x / length for x in n], *a, *b, *c, 0))
