"""Stretch a compiled battle settlement sideways: streets, gates and wall tops get wider and
longer, heights stay as they are. Soldiers keep their size, so they get more room.

    python stretch.py <source> <output folder> [--scale 1.6]

<source> is the path of the files without extension, on disk or as named in the base game's
packs (data/settlements/north_european/castles/fortress/north_european_fortress_a).
"""
import argparse, os, struct
import numpy as np
import worldfile, packs, lzo
from walk import Grid, Slot, Source, rebuild, CELL

EXTS = ('world', 'worldcollision', 'worldpathfinding', 'worldterrain', 'worldvegetation', 'animinstances', 'worldpkgdesc')
FILE = 1.1                             # metres between ranks on a wall top, as shipped
TERRAIN_STEP = 8


def patch_size(metres, s):
    return int(np.ceil(metres * s / 32 - 1e-6)) * 32


class Edit:
    """a parsed file with edits: values changed in place, plus spans replaced by other bytes"""
    def __init__(self, ext, data):
        r = worldfile.Reader(data); r.obj(worldfile.ROOT[ext])
        if len(data) - r.o not in (0, 2): raise worldfile.FormatError(f'{ext}: {len(data) - r.o} bytes left over')
        self.r = r; self.old = data; self.d = np.frombuffer(data, np.uint8).copy(); self.spans = []

    def rows(self, kinds, words, want=lambda path: True):
        L = [np.arange(n) * words * 4 + o for k, o, n, p in self.r.marks if k in kinds and want(p)]
        return np.concatenate(L) if L else np.zeros(0, int)

    def get(self, at, words, kind='<f4'):
        return self.d[at[:, None] + np.arange(4 * words)].copy().view(kind)

    def put(self, at, v): self.d[at[:, None] + np.arange(4 * v.shape[1])] = v.copy().view(np.uint8).reshape(len(at), -1)

    def scale(self, kinds, words, cols, s, want=lambda path: True):
        at = self.rows(kinds, words, want)
        if len(at): v = self.get(at, words); v[:, cols] *= s; self.put(at, v)

    def splice(self, o, n, new): self.spans.append((o, n, new))

    def bytes(self):
        out = []; at = 0; d = self.d.tobytes()
        for o, n, new in sorted(self.spans, key=lambda t: t[0]):
            if o < at: raise ValueError('edits overlap')
            out += [d[at:o], new]; at = o + n
        return b''.join(out + [d[at:]])


def common(e, s):
    """values that mean the same thing in every file"""
    e.scale(('p3', 's3'), 3, [0, 2], s); e.scale(('p2',), 2, [0, 1], s); e.scale(('r', 'f'), 1, [0], s)
    e.scale(('sph',), 4, [0, 2, 3], s); e.scale(('m44',), 16, [3, 11], s); e.scale(('slope',), 2, [0, 1], 1 / s)
    e.scale(('e2',), 1, [0], s, lambda p: 'Docking' not in p); e.scale(('e3',), 3, [0, 2], s)
    marks = e.r.marks
    for k, m in enumerate(marks):
        if m[0] == 'pd':                                  # plane: its normal is the mark before
            n = np.frombuffer(e.old, '<f4', 3, marks[k - 1][1]); d = np.frombuffer(e.old, '<f4', 1, m[1])
            v = n * [1 / s, 1, 1 / s]; q = np.linalg.norm(v)
            e.put(np.array([marks[k - 1][1]]), (v / q)[None].astype('<f4')); e.put(np.array([m[1]]), (d / q)[None].astype('<f4'))


# ---- soldier slots on the wall tops
def inside(p, seg):
    x, z = p[:, 0, None], p[:, 1, None]; ax, az, bx, bz = seg.T
    cross = (az > z) != (bz > z); t = np.where(bz == az, 1, bz - az)
    return ((cross & (x < (bx - ax) * (z - az) / t + ax)).sum(1) % 2).astype(bool)


def runs(rank):
    """split a rank into straight stretches of evenly spaced, equally facing men"""
    out = []; cur = [rank[0]]
    for a, b in zip(rank, rank[1:]):
        gap = np.hypot(b[0] - a[0], b[1] - a[1]); turn = a[2] * b[2] + a[3] * b[3]
        if gap > 1.3 or gap < .3 or turn < .95 or b[4] != a[4]: out.append(np.array(cur)); cur = []
        cur.append(b)
    return out + [np.array(cur)]


def fill(ranks, s, seg):
    """slots for the wider wall top at the spacing the old one had"""
    big = [[r * [s, s, 1, 1, 1] for r in runs(k)] if k else [] for k in ranks]; new = []; taken = {}; gap = .6
    for j in range(int((len(ranks) - 1) * s + 1e-6) + 1):
        i = min(int(j / s + 1e-6), len(ranks) - 1); off = (j - i * s) * FILE; row = []
        for old in big[i]:
            step = np.hypot(*np.diff(old[:, :2], axis=0).T); at = np.r_[0, np.cumsum(step)]
            n = int(round(at[-1] / (np.median(step) / s))) + 1 if len(old) > 1 else 1; t = np.linspace(0, at[-1], n)
            q = np.stack([np.interp(t, at, old[:, c]) for c in range(5)], 1) if len(old) > 1 else old.copy()
            q[:, 2:4] /= np.maximum(np.hypot(q[:, 2], q[:, 3]), 1e-9)[:, None]
            q[:, :2] -= q[:, 2:4] * off
            for m, ok in zip(q, inside(q, seg) if off > 1e-6 else np.ones(len(q), bool)):
                if not ok: continue
                cx, cz = int(m[0] // gap), int(m[1] // gap)
                near = [w for a in (-1, 0, 1) for b in (-1, 0, 1) for w in taken.get((cx + a, cz + b), ())]
                if any((w[0] - m[0]) ** 2 + (w[1] - m[1]) ** 2 < gap * gap for w in near): continue
                taken.setdefault((cx, cz), []).append((m[0], m[1])); row.append(m)
        if row: new.append(row)
    return new


def wall_tops(e, s):
    first_rank = first_man = True; before = after = 0; seg = []; info = e.r.info
    for k, o, n, p in e.r.marks:
        if k == 'p3' and p.endswith('Surface/Entity'): seg = []
        elif k == 'p2' and p.endswith('Surface/Outline/Segment'): seg.append(np.frombuffer(e.old, '<f4', 2, o) * s)
        elif k == 'ranks':
            lines = np.array(seg).reshape(-1, 4) if seg else np.zeros((0, 4)); new = fill(p, s, lines) if any(p) else []
            had = sum(map(len, p)); out = [struct.pack('<I', len(new))]; before += had; after += sum(map(len, new))
            if p and not new: new = [[] for _ in p]; out = [struct.pack('<I', len(new))]
            for row in new:
                if first_rank: out.append(bytes(info['vec<Marker>'])); first_rank = False
                out.append(struct.pack('<I', len(row)))
                for m in row:
                    if first_man: out.append(bytes(info['Marker'])); first_man = False
                    out.append(struct.pack('<4fB', *m[:4], int(m[4])))
            if first_man and had: raise ValueError('lost every slot of a wall top')
            e.splice(o, n, b''.join(out))
    return before, after


# ---- the files
def world(data, s, main):
    e = Edit('world', data); common(e, s); r = e.r
    for kind, f in (('nrm', 1 / s), ('tan', s)):
        for k, o, n, p in r.marks:
            if k == kind:
                c = e.d[o:o + 4 * n].reshape(n, 4); v = c[:, :3] / 127.5 - 1; level = np.abs(v[:, 1]); move = (level > .02) & (level < .98)
                v = v[move] * [f, 1, f]; v /= np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None]
                c[move, :3] = np.round((v + 1) * 127.5).clip(0, 255)
    for k, o, n, end in r.marks:
        if k == 'stair' and n:
            at = np.arange(n) * 16 + end - 16 * n; v = e.get(at, 4)
            was = np.frombuffer(data, '<f4', 4 * n, end - 16 * n).reshape(n, 4); run = lambda q: np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, :3], axis=0), axis=1))]
            if not np.allclose(run(was), was[:, 3], atol=.02): raise ValueError('stair lengths are not what they were taken for')
            v[:, 3] = run(v); e.put(at, v); e.put(np.array([o]), v[-1:, 3:])
    slots = [Slot(np.frombuffer(data, '<f4', 16, o).reshape(4, 4).astype(float), size, s) for o, size in r.slots if 'x' in size.lower()]
    men = wall_tops(e, s); gates = []
    for k, m in enumerate(r.marks):
        if m[0] != 'grid': continue
        _, at, n, _ = m; dims, centre = r.marks[k - 2], r.marks[k - 1]
        if dims[0] != 'dims' or centre[0] != 'p3': raise ValueError('gate patch out of order')
        w, h = struct.unpack_from('<2I', data, dims[1]); c = np.frombuffer(data, '<f4', 3, centre[1]).astype(float)
        old = Grid(np.frombuffer(data, np.uint8, n, at).reshape(h, w, 3, 2), c[0] - w, c[2] - h); lo = []; num = []
        for mid, cells in ((c[0], w), (c[2], h)):
            a = int(np.floor((mid - cells) * s / CELL + .01)); b = int(np.ceil((mid + cells) * s / CELL - .01)); b += (b - a) % 2
            lo.append(a * CELL); num.append(b - a)
        cells, _ = rebuild(Source(main, s, slots, old), lo[0], lo[1], *num); gates.append((lo, num))
        e.d[dims[1]:dims[1] + 8] = np.frombuffer(struct.pack('<2I', *num), np.uint8)
        e.put(np.array([centre[1]]), np.array([[lo[0] + num[0], c[1], lo[1] + num[1]]], '<f4'))
        e.splice(at - 4, n + 4, struct.pack('<I', cells.size) + cells.tobytes())
    return e.bytes(), slots, men, gates


def collision(data, s):
    e = Edit('worldcollision', data); common(e, s); tilted = 0
    at = e.rows(('tri',), 9)
    if len(at): v = e.get(at, 9); v[:, [0, 2, 3, 5, 6, 8]] *= s; e.put(at, v)
    at = np.concatenate([np.arange(n) * 20 + o for k, o, n, p in e.r.marks if k == 'bsp'] or [np.zeros(0, int)])
    if len(at):
        v = e.get(at, 4); q = v.astype(float); real = np.isfinite(q).all(1); real[real] = np.abs(np.linalg.norm(q[real, :3], axis=1) - 1) < 1e-3
        n = q[real, :3] * [1 / s, 1, 1 / s]; ln = np.linalg.norm(n, axis=1)[:, None]; v[real] = np.hstack([n / ln, q[real, 3:] / ln]); e.put(at, v)
    for k, o, n, p in e.r.marks:
        if k != 'cblock' or not n: continue
        at = np.arange(n) * 152 + o + 8; v = e.get(at, 36); m = v[:, :16].reshape(n, 4, 4).astype(float); m[:, [0, 2], 3] *= s
        tilted = int((np.abs(m[:, 1, [0, 2]]).max(1) > 1e-3).sum())
        v[:, :16] = m.reshape(n, 16); v[:, 16:32] = np.linalg.inv(m).reshape(n, 16); v[:, [32, 34, 35]] *= s; e.put(at, v)
    return e.bytes(), tilted


def walk_map(data):
    r = worldfile.Reader(data); r.obj('Pathfinding'); (_, at, n, _), = [m for m in r.marks if m[0] == 'grid']
    w, h = struct.unpack_from('<2I', data, r.marks[0][1]); return Grid(np.frombuffer(data, np.uint8, n, at).reshape(h, w, 3, 2), -w, -h)


def pathfinding(data, s, slots):
    e = Edit('worldpathfinding', data); main = walk_map(data); w, h = (patch_size(2 * v, s) // 2 for v in (main.w, main.h))
    cells, bad = rebuild(Source(main, s, slots), -w, -h, w, h); _, at, n, _ = e.r.marks[-1]
    e.d[e.r.marks[0][1]:][:8] = np.frombuffer(struct.pack('<2I', w, h), np.uint8)
    e.splice(at - 4, n + 4, struct.pack('<I', cells.size) + cells.tobytes()); return e.bytes(), bad


def resample(v, w, h, s):
    """corner values on the 8 m grid of the bigger patch; v is (h, w, values)"""
    nw, nh = (patch_size((q - 1) * TERRAIN_STEP, s) // TERRAIN_STEP + 1 for q in (w, h)); ax = []
    for n, q in ((nw, w), (nh, h)):
        t = ((np.arange(n) - (n - 1) / 2) / s + (q - 1) / 2).clip(0, q - 1); i = np.minimum(t.astype(int), q - 2); ax.append((i, t - i))
    (i, u), (j, t) = ax; u = u[None, :, None]; t = t[:, None, None]; J = j[:, None]; I = i[None]
    return (v[J, I] * (1 - u) + v[J, I + 1] * u) * (1 - t) + (v[J + 1, I] * (1 - u) + v[J + 1, I + 1] * u) * t, nw, nh


def terrain(data, s):
    e = Edit('worldterrain', data); r = e.r; dims = next(m for m in r.marks if m[0] == 'dims'); _, at, n, _ = next(m for m in r.marks if m[0] == 'tv')
    w, h = struct.unpack_from('<2I', data, dims[1]); v = np.frombuffer(data, '<f4', 4 * n, at).reshape(h, w, 4).astype(float)
    new, nw, nh = resample(v, w, h, s); new[..., 0] = (np.arange(nw) - (nw - 1) / 2) * TERRAIN_STEP; new[..., 2] = ((np.arange(nh) - (nh - 1) / 2) * TERRAIN_STEP)[:, None]
    e.d[dims[1]:dims[1] + 8] = np.frombuffer(struct.pack('<2I', nw, nh), np.uint8)
    box = e.rows(('p3',), 3); b = e.get(box, 3); b[:, 0] *= (nw - 1) / (w - 1); b[:, 2] *= (nh - 1) / (h - 1); e.put(box, b)
    e.splice(at - 4, 16 * n + 4, struct.pack('<I', nw * nh) + new.astype('<f4').tobytes()); return e.bytes()


def vegetation(data, s):
    e = Edit('worldvegetation', data); r = e.r; dims = next((m for m in r.marks if m[0] == 'dims'), None); w, h = struct.unpack_from('<2I', data, dims[1])
    for k, o, n, p in r.marks:
        if k == 'vegf':
            if n != w * h: raise ValueError('vegetation grid does not match its size')
            new, nw, nh = resample(np.frombuffer(data, '<f4', n, o).reshape(h, w, 1).astype(float), w, h, s)
            e.splice(o - 4, 4 * n + 4, struct.pack('<I', nw * nh) + new.astype('<f4').tobytes())
            e.d[dims[1]:dims[1] + 8] = np.frombuffer(struct.pack('<2I', nw, nh), np.uint8)
    e.scale(('proxy',), 3, [0, 1], s); return e.bytes()


class AnimReader(worldfile.Reader):
    def L_AnimMeshes(self, v):
        self.desc = []; super().L_AnimMeshes(v); self.clips.append((self.marks[-1], self.desc, struct.unpack_from('<2I', self.d, self.o - 8)))
    def L_AnimStreams(self, v): self.desc.append([]); super().L_AnimStreams(v)
    def L_AnimDesc(self, v): self.desc[-1].append(struct.unpack('<4I', self.take(16)))


def animations(data, s):
    """doors opening and walls falling: their starting shape, in the block's own space"""
    r = AnimReader(data); r.clips = []; r.obj('AnimationInstances'); out = []; at = 0
    for (_, o, n, _), meshes, (size, packed) in r.clips:
        raw = data[o:o + n]
        if packed != 1: raise ValueError('animation data of an unknown kind')
        d = np.frombuffer(lzo.decompress(raw, size), np.uint8).copy()
        for kind, off, usage, length in (q for m in meshes for q in m):
            if usage == 0 and kind == 1:
                v = d[off:off + length].view('<f4').reshape(-1, 3); v[:, [0, 2]] *= s
        new = lzo.compress(d.tobytes()); out += [data[at:o - 4], struct.pack('<I', len(new)), new]; at = o + n
    return b''.join(out + [data[at:]])


def source(base):
    """the files of a layout, from disk or from the packs"""
    disk = os.path.isfile(base + '.world'); out = {}
    for x in EXTS:
        if disk and os.path.isfile(f'{base}.{x}'): out[x] = open(f'{base}.{x}', 'rb').read()
        elif not disk and f'{base}.{x}'.lower() in packs.index(): out[x] = packs.read(f'{base}.{x}')
    if 'world' not in out: raise FileNotFoundError(base)
    return out


def stretch(files, s):
    new = dict(files); main = walk_map(files['worldpathfinding']); note = {}
    new['world'], slots, men, gates = world(files['world'], s, main)
    new['worldcollision'], note['tilted blocks'] = collision(files['worldcollision'], s)
    new['worldpathfinding'], note['bad walk samples'] = pathfinding(files['worldpathfinding'], s, slots)
    new['worldterrain'] = terrain(files['worldterrain'], s)
    if 'worldvegetation' in files: new['worldvegetation'] = vegetation(files['worldvegetation'], s)
    if 'animinstances' in files: new['animinstances'] = animations(files['animinstances'], s)
    note.update({'wall slots': men, 'gate patches': len(gates), 'building plots': len(slots)}); return new, note


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('source'); a.add_argument('out'); a.add_argument('--scale', type=float, default=1.6); a = a.parse_args()
    files, note = stretch(source(a.source), a.scale); os.makedirs(a.out, exist_ok=True); name = a.source.replace('\\', '/').rsplit('/', 1)[-1]
    for x, d in files.items():
        with open(os.path.join(a.out, f'{name}.{x}'), 'wb') as f: f.write(d)
    print(name, note, {x: len(d) for x, d in files.items()})
