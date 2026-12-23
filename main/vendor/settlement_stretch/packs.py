"""Read files out of the base game's .pack archives without unpacking them to disk."""
import struct, functools, os
import lzo
HERE = os.path.dirname(os.path.abspath(__file__))
PACKS = os.path.normpath(os.path.join(HERE, '../../../../packs'))


@functools.lru_cache(None)
def index():
    rows = {}
    for i in range(5):
        with open(f'{PACKS}/data_{i}.pack', 'rb') as f:
            f.read(8); n, isz, nb = struct.unpack('<III', f.read(12))
            offs = struct.unpack(f'<{n}I', f.read(4 * n)); blocks = struct.unpack(f'<{nb}I', f.read(4 * nb))
            b = f.read(isz)
        for o in offs:
            at, first, size, packed = struct.unpack_from('<4I', b, o); e = b.index(b'\0', o + 16)
            rows[b[o + 16:e].decode('latin1').lower().replace('\\', '/')] = (i, at, first, size, packed, blocks)
    return rows


def read(name):
    i, at, first, size, packed, blocks = index()[name.lower().replace('\\', '/')]
    with open(f'{PACKS}/data_{i}.pack', 'rb') as f: f.seek(at); d = f.read(packed)
    if packed == size: return d
    out = b''; o = 0; b = first
    while len(out) < size:
        c = blocks[b]; want = min(65536, size - len(out)); part = d[o:o + c]
        out += part if c == want else lzo.decompress(part, want); o += c; b += 1
    return out
