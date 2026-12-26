"""Pictures to DXT5, the compressed form the game's ``.texture`` files hold.

DXT5 keeps each 4x4 block of pixels as two colours and, for every pixel, which of the
four steps between them it is; alpha the same way with eight steps. All the quality is
in the choice of the two colours. Pillow takes the corners of the block's colour range,
which broke red paint on black cloth into ragged steps with dark specks in the game
(2026-11-17). Here the line through the block's colours is found first, then the two
ends are solved for the steps the pixels took, three times over, keeping the best.

Up to 2.5.6 NVIDIA's nvcompress did this: six unsigned files of 2008. On twelve sheets
out of Divide and Conquer the colours come out within 7 % of its error, cut-out edges
closer than it had them, in a fifth of the time (2026-12-26).
"""
from __future__ import annotations

import os
import struct
from concurrent.futures import ThreadPoolExecutor
from typing import List

import numpy as np
from PIL import Image

#: Blocks in one piece of work: small enough for the processor's cache.
PIECE = 4096


def _ends(bits: int) -> np.ndarray:
    """For each value 0..255 of a channel kept in ``bits``: the two stored ends whose
    first in-between step, (2a + b) / 3, is nearest to it. For a block of one colour.
    A third high is as good as right: most readers drop the fraction."""
    top = (1 << bits) - 1
    full = np.array([(v << (8 - bits)) | (v >> (2 * bits - 8)) for v in range(top + 1)])
    step = (2 * full[:, None] + full[None, :]) / 3
    # of equals the closest pair: some cards do the step in fewer bits
    cost = np.abs(step[None] - np.arange(256)[:, None, None] - 1 / 3) + 0.02 * np.abs(full[:, None] - full[None, :])[None] / 255
    best = cost.reshape(256, -1).argmin(1)
    return np.stack([best // (top + 1), best % (top + 1)], 1).astype(np.uint16)


_ENDS5, _ENDS6 = _ends(5), _ends(6)


def _stored(c: np.ndarray):
    """Colours as the block stores them, 5, 6 and 5 bits, and as they come back."""
    q = np.rint(np.clip(c, 0, 255) * np.array([31 / 255, 63 / 255, 31 / 255], np.float32)).astype(np.uint16)
    r, g, b = q[:, 0], q[:, 1], q[:, 2]
    back = np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], 1)
    return (r << 11) | (g << 5) | b, back.astype(np.float32)


def _steps(px: np.ndarray, e0: np.ndarray, e1: np.ndarray):
    """The ends stored, each pixel's step from ``e1`` (0) to ``e0`` (3), and each block's error.
    The four colours lie evenly on a line, so the nearest is the rounded place along it."""
    v0, c0 = _stored(e0)
    v1, c1 = _stored(e1)
    way = c0 - c1
    size = (way * way).sum(1)
    along = np.einsum("nij,nj->ni", px - c1[:, None], way) * (3 / np.maximum(size, 1e-6))[:, None]
    k = np.clip(np.rint(along), 0, 3)
    off = px - c1[:, None] - k[..., None] * (way / 3)[:, None]
    return v0, v1, k, np.einsum("nij,nij->n", off, off)


def _colour(px: np.ndarray) -> np.ndarray:
    """The 8 colour bytes of each block of 16 RGB pixels."""
    mean = px.mean(1)
    d = px - mean[:, None]
    cov = np.einsum("nij,nik->njk", d, d)
    # the direction the colours spread in: from the widest channel's row, eight steps of the power method
    axis = cov[np.arange(len(px)), np.einsum("njj->nj", cov).argmax(1)]
    for _ in range(8):
        axis = np.einsum("njk,nk->nj", cov, axis)
        axis /= np.sqrt((axis * axis).sum(1, keepdims=True)) + 1e-9
    t = np.einsum("nij,nj->ni", d, axis)
    hi, lo = t.max(1), t.min(1)
    e0, e1 = [mean + axis * v[:, None] for v in (hi - (hi - lo) / 16, lo + (hi - lo) / 16)]     # a little inside: the best ends are
    v0, v1, k, err = _steps(px, e0, e1)
    now = k
    for _ in range(3):
        # the two ends that fit the steps the pixels took best, by least squares
        w = now / 3
        u = 1 - w
        aa, bb, ab = (w * w).sum(1), (u * u).sum(1), (w * u).sum(1)
        det = aa * bb - ab * ab
        ok = det > 1e-3
        det = np.where(ok, det, 1)[:, None]
        wx, ux = np.einsum("ni,nij->nj", w, px), np.einsum("ni,nij->nj", u, px)
        e0 = np.where(ok[:, None], (wx * bb[:, None] - ux * ab[:, None]) / det, e0)
        e1 = np.where(ok[:, None], (ux * aa[:, None] - wx * ab[:, None]) / det, e1)
        n0, n1, now, new = _steps(px, e0, e1)
        better = new < err
        if not better.any():
            break
        v0, v1, err = np.where(better, n0, v0), np.where(better, n1, v1), np.where(better, new, err)
        k = np.where(better[:, None], now, k)
    idx = np.array([1, 3, 2, 0], np.uint32)[k.astype(np.intp)]      # how the block numbers the steps
    one = (px == px[:, :1]).all((1, 2))
    if one.any():
        c = px[one, 0].astype(np.intp)
        r, g, b = _ENDS5[c[:, 0]], _ENDS6[c[:, 1]], _ENDS5[c[:, 2]]
        v0[one], v1[one] = [(r[:, i] << 11) | (g[:, i] << 5) | b[:, i] for i in (0, 1)]
        idx[one] = 2
    # the larger first, as every DXT decoder reads as four steps, older ones included
    swap = v0 < v1
    v0, v1 = np.where(swap, v1, v0), np.where(swap, v0, v1)
    idx = np.where(swap[:, None], idx ^ 1, idx)
    idx[v0 == v1] = 0
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(1, dtype=np.uint32)
    out = np.empty((len(px), 8), np.uint8)
    out[:, :4] = np.stack([v0, v1], 1).astype("<u2").view(np.uint8)
    out[:, 4:] = bits.astype("<u4")[:, None].view(np.uint8)
    return out


def _alpha(a: np.ndarray) -> np.ndarray:
    """The 8 alpha bytes of each block. Eight steps between the block's own ends, or six
    between the ends of what is neither off nor on, with 0 and 255 beside them."""
    out = np.zeros((len(a), 8), np.uint8)
    hi, lo = a.max(1), a.min(1)
    out[:, 0], out[:, 1] = hi, lo
    some = np.flatnonzero(hi != lo)
    if not len(some):
        return out
    a, hi, lo = a[some], hi[some], lo[some]
    k = np.rint((a - lo[:, None]) / (hi - lo)[:, None] * 7)
    err8 = ((lo[:, None] + k * ((hi - lo) / 7)[:, None] - a) ** 2).sum(1)
    idx8 = np.where(k == 7, 0, np.where(k == 0, 1, 8 - k))
    soft = (a > 0) & (a < 255)
    lo6 = np.where(soft, a, 255).min(1)
    hi6 = np.where(soft, a, 0).max(1)
    none = ~soft.any(1)
    lo6[none], hi6[none] = 0, 0
    k = np.clip(np.rint((a - lo6[:, None]) / np.maximum(hi6 - lo6, 1)[:, None] * 5), 0, 5)
    near = np.stack([np.abs(lo6[:, None] + k * ((hi6 - lo6) / 5)[:, None] - a), a, 255 - a])
    err6 = (near.min(0) ** 2).sum(1)
    idx6 = np.choose(near.argmin(0), [np.where(k == 0, 0, np.where(k == 5, 1, k + 1)), 6, 7])
    six = err6 < err8
    out[some, 0], out[some, 1] = np.where(six, lo6, hi), np.where(six, hi6, lo)      # the first the smaller: six steps
    idx = np.where(six[:, None], idx6, idx8).astype(np.uint64)
    bits = (idx << (3 * np.arange(16, dtype=np.uint64))).sum(1, dtype=np.uint64)
    out[some, 2:] = bits.astype("<u8")[:, None].view(np.uint8)[:, :6]
    return out


def _encode(blocks: np.ndarray) -> np.ndarray:
    px = blocks.astype(np.float32)
    return np.concatenate([_alpha(px[..., 3]), _colour(px[..., :3])], 1)


def blocks_of(im: Image.Image) -> np.ndarray:
    """The picture's 4x4 blocks in the file's order, ``(n, 16, 4)``; one that is no
    multiple of four wide or high goes on with its last pixels."""
    a = np.asarray(im.convert("RGBA"))
    a = np.pad(a, ((0, -a.shape[0] % 4), (0, -a.shape[1] % 4), (0, 0)), "edge")
    h, w = a.shape[:2]
    return a.reshape(h // 4, 4, w // 4, 4, 4).swapaxes(1, 2).reshape(-1, 16, 4)


def encode(im: Image.Image) -> bytes:
    """``im`` as DXT5 blocks. Blocks that are the same are worked out once: most of a
    sheet's background is."""
    blocks = blocks_of(im)
    whole = np.ascontiguousarray(blocks).reshape(-1, 64).view(np.dtype((np.void, 64)))[:, 0]
    _, first, where = np.unique(whole, return_index=True, return_inverse=True)
    todo = blocks[first]
    pieces = [todo[i:i + PIECE] for i in range(0, len(todo), PIECE)]
    if len(pieces) == 1:
        done = _encode(todo)
    else:
        # numpy lets go of the interpreter in its loops, so threads are enough
        with ThreadPoolExecutor(min(len(pieces), os.cpu_count() or 1)) as pool:
            done = np.concatenate(list(pool.map(_encode, pieces)))
    return done[where.reshape(-1)].tobytes()


def dds(im: Image.Image, mipmaps: bool = True, normal: bool = False) -> bytes:
    """A DXT5 ``.dds``, with its whole chain of smaller copies down to 1x1 unless
    ``mipmaps`` is off, each made from the full picture. Measured on 800 of Heirs of
    Elendil's unit sheets: 797 carry a full chain (11 levels at 1024, 12 at 2048).
    ``normal``: a normal map, whose alpha is a direction and not a cut-out."""
    levels: List[bytes] = []
    size = im.size
    cur = im
    while True:
        levels.append(encode(cur))
        if not mipmaps or size == (1, 1):
            break
        size = (max(1, size[0] // 2), max(1, size[1] // 2))
        cur = (Image.merge("RGBA", tuple(band.resize(size, Image.LANCZOS) for band in im.split()))
               if normal else im.resize(size, Image.LANCZOS))
    flags, caps = 0x81007, 0x1000                    # size, format, pitch; a texture
    if mipmaps:
        flags, caps = flags | 0x20000, caps | 0x400008
    head = b"DDS " + struct.pack("<7I44x", 124, flags, im.height, im.width, len(levels[0]), 0, len(levels) if mipmaps else 0)
    return head + struct.pack("<2I4s5I5I", 32, 4, b"DXT5", 0, 0, 0, 0, 0, caps, 0, 0, 0, 0) + b"".join(levels)
