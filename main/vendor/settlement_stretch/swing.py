"""Moves the hinges of a gate animation outwards, so the leaves of a stretched gate turn on their own posts.

An .anim is a boost header (41 bytes) and a Granny file_info as it lies in memory, pointers relative to its start. Each
leaf is a model with one bone; its offset from the gate's middle stands in the model's placement, the track's placement
and, inverted, in the bone. The collapse debris works the same way."""
import struct
import numpy as np
HEAD = 41


def stretch(data, s):
    d = bytearray(data); grow = np.array([s, 1.0, s])
    u = lambda o, n=1: struct.unpack_from(f'<{n}I', d, HEAD + o)
    f = lambda o, n: np.array(struct.unpack_from(f'<{n}f', d, HEAD + o))
    put = lambda o, v: struct.pack_into(f'<{len(v)}f', d, HEAD + o, *v)
    models, at = u(60, 2); tracks, tat = u(68, 2); n = 0; at_rest = []
    for m in u(at, models) if models else ():
        bones, bone = u(u(m + 4)[0] + 4, 2)
        if bones != 1: raise ValueError(f'{bones} bones in one model')
        pos = f(m + 12, 3); at_rest.append(pos); inv = f(bone + 76, 16).reshape(4, 4); w = np.linalg.inv(inv)
        if np.abs(w[3, :3] - pos).max() > 0.01 or np.abs(f(bone + 12, 3)).max() > 1e-4: raise ValueError('bone is not at its model placement')
        w[3, :3] = pos * grow; put(m + 12, pos * grow); put(bone + 76 + 48, np.linalg.inv(w)[3, :3]); n += 1
    for t in u(tat, tracks) if tracks else ():
        pos = f(t + 40, 3)
        if min(np.abs(pos - r).max() for r in at_rest) > 0.5: raise ValueError('track without a model at the same place')
        put(t + 40, pos * grow)
    return bytes(d), n
