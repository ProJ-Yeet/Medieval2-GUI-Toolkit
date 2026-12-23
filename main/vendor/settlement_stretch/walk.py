"""The walkability map of a settlement (.worldpathfinding and the patches around gates).

A grid holds one 6 byte cell per 2 x 2 m: up to three lines (angle byte, distance byte).
The line runs at `distance` units from the cell's low corner, along the direction
(cos, sin) of the angle in (x, z), which points at the open side. A point is blocked when
it is on the blocked side of every line. Distance 63 = no line, 64 = the cell is blocked.
"""
import numpy as np

CELL = 2.0
UNIT = 3.07 / 64                       # metres per distance step, measured on the base game's maps
OPEN, FULL = 63, 64
ANG = np.arange(256) * np.pi / 128
COS, SIN = np.cos(ANG), np.sin(ANG)
SUB = 8                                # samples per cell side when a cell is rebuilt


class Grid:
    def __init__(self, cells, x0, z0):
        self.c = cells; self.h, self.w = cells.shape[:2]; self.x0, self.z0 = x0, z0
        d = cells[..., 1].astype(int); self.code = d
        self.dist = np.where(d >= 64, d - 128, d) * UNIT; self.cos = COS[cells[..., 0]]; self.sin = SIN[cells[..., 0]]

    def index(self, x, z):
        return np.floor((x - self.x0) / CELL).astype(int), np.floor((z - self.z0) / CELL).astype(int)

    def holds(self, x, z):
        i, j = self.index(x, z); return (i >= 0) & (j >= 0) & (i < self.w) & (j < self.h)

    def blocked(self, x, z):
        i, j = self.index(x, z); i = i.clip(0, self.w - 1); j = j.clip(0, self.h - 1)
        dx = x - (self.x0 + CELL * i); dz = z - (self.z0 + CELL * j); out = np.ones(x.shape, bool)
        for k in range(3):
            c = self.code[j, i, k]; side = dx * self.cos[j, i, k] + dz * self.sin[j, i, k] < self.dist[j, i, k]
            out &= np.where(c == OPEN, k > 0, np.where(c == FULL, True, side))
        return out

    def lines(self, x, z):
        """lines of the cell at one point: (angle byte, distance of the line from the origin)"""
        i, j = self.index(np.float64(x), np.float64(z))
        if not (0 <= i < self.w and 0 <= j < self.h): return []
        cx, cz = self.x0 + CELL * i, self.z0 + CELL * j
        return [(int(self.c[j, i, k, 0]), cx * self.cos[j, i, k] + cz * self.sin[j, i, k] + self.dist[j, i, k])
                for k in range(3) if self.code[j, i, k] not in (OPEN, FULL)]


class Slot:
    """Plot of a campaign building. The building keeps its size, so the plot does too."""
    def __init__(self, m, size, s):
        self.s = s; self.cx, self.cz = m[0, 3], m[2, 3]; self.r = m[np.ix_((0, 2), (0, 2))]
        w, d = (float(v) for v in size.lower().split('x')); self.half = np.array([w, d]) / 2 + CELL

    def local(self, x, z):
        dx, dz = x - self.s * self.cx, z - self.s * self.cz
        return np.abs(self.r[0, 0] * dx + self.r[1, 0] * dz), np.abs(self.r[0, 1] * dx + self.r[1, 1] * dz)

    def inside(self, x, z, f=1.0):
        a, b = self.local(x, z); return (a <= self.half[0] * f) & (b <= self.half[1] * f)


class Source:
    """The old map seen from stretched coordinates. `patch` overrides `main` where it has cells."""
    def __init__(self, main, s, slots=(), patch=None):
        self.main, self.s, self.slots, self.patch = main, s, slots, patch

    def old(self, x, z):
        b = self.main.blocked(x, z)
        return np.where(self.patch.holds(x, z), self.patch.blocked(x, z), b) if self.patch else b

    def blocked(self, x, z):
        out = self.old(x / self.s, z / self.s)
        for p in self.slots:
            plot = p.inside(x, z, self.s)
            if plot.any():
                tx, tz = (self.s - 1) * p.cx, (self.s - 1) * p.cz
                out = np.where(plot, p.inside(x, z) & self.old(x - tx, z - tz), out)
        return out

    def lines(self, x, z):
        res = set(); maps = [(x / self.s, z / self.s, self.s, 0.0, 0.0)]
        for p in self.slots:
            if p.inside(np.float64(x), np.float64(z), self.s):
                tx, tz = (self.s - 1) * p.cx, (self.s - 1) * p.cz; maps.append((x - tx, z - tz, 1.0, tx, tz))
        for ox, oz, f, tx, tz in maps:
            g = self.patch if self.patch and self.patch.holds(np.float64(ox), np.float64(oz)) else self.main
            for a, d in g.lines(ox, oz): res.add((a, round(float(d * f + tx * COS[a] + tz * SIN[a]), 4)))
        return res


def rebuild(src, x0, z0, w, h):
    """cells of a new map whose low corner is x0, z0; returns the cells and the share of bad samples"""
    t = (np.arange(SUB) + .5) / SUB * CELL; out = np.zeros((h, w, 3, 2), np.uint8); out[..., 1] = OPEN; bad = 0
    sx, sz = np.meshgrid(t, t); probes = [(a, b) for a in (.05, 1., 1.95) for b in (.05, 1., 1.95)]
    for j0 in range(0, h, 64):
        jj = np.arange(j0, min(h, j0 + 64)); cx = x0 + CELL * np.arange(w)[None, :, None, None]; cz = z0 + CELL * jj[:, None, None, None]
        b = src.blocked(*np.broadcast_arrays(cx + sx, cz + sz)); n = b.sum((2, 3))
        out[jj[:, None], np.arange(w)[None], 0, 1] = np.where(n == SUB * SUB, FULL, OPEN)
        for dj, i in zip(*np.nonzero((n > 0) & (n < SUB * SUB))):
            px, pz = x0 + CELL * i, z0 + CELL * jj[dj]; want = b[dj, i]; cand = []
            for a, d in set().union(*(src.lines(px + u, pz + v) for u, v in probes)):
                c = round((d - px * COS[a] - pz * SIN[a]) / UNIT)
                if -63 <= c <= 62:
                    m = sx * COS[a] + sz * SIN[a] < c * UNIT
                    if 0 < m.sum() < SUB * SUB and not any(np.array_equal(m, q[2]) for q in cand): cand.append((a, c & 127, m))
            full = n[dj, i] * 2 > SUB * SUB
            best = (int((want != full).sum()), [(0, FULL if full else OPEN)])
            for k, p in enumerate(cand):
                e = int((want != p[2]).sum())
                if e < best[0]: best = (e, [p[:2]])
                for k2, q in enumerate(cand[:k]):
                    m2 = p[2] & q[2]; e = int((want != m2).sum())
                    if e < best[0] - 1: best = (e, [p[:2], q[:2]])
                    for r in cand[:k2]:
                        e = int((want != (m2 & r[2])).sum())
                        if e < best[0] - 2: best = (e, [p[:2], q[:2], r[:2]])
            bad += best[0]
            for k, v in enumerate(best[1]): out[jj[dj], i, k] = v
    return out, bad / (w * h * SUB * SUB)
