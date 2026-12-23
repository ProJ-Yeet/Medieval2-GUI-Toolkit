"""LZO1X, the compression of the game's packs and of the baked settlement animations."""


def decompress(src, size=None):
    out = bytearray(); ip = 0; n = len(src); state = 0
    t = src[0]
    if t > 17:
        t -= 17; ip = 1; out += src[ip:ip + t]; ip += t; state = 4 if t >= 4 else t
        first = False
    while ip < n:
        t = src[ip]; ip += 1
        if t < 16:
            if state == 0:                                   # literal run
                if t == 0:
                    while src[ip] == 0: t += 255; ip += 1
                    t += 15 + src[ip]; ip += 1
                t += 3; out += src[ip:ip + t]; ip += t; state = 4; continue
            if state == 4:                                   # 3 byte match after a long run
                dist = (1 << 11) + 1 + (t >> 2) + (src[ip] << 2); ip += 1; ln = 3
            else:
                dist = 1 + (t >> 2) + (src[ip] << 2); ip += 1; ln = 2
            state = t & 3
        elif t >= 64:
            ln = (t >> 5) + 1; dist = 1 + ((t >> 2) & 7) + (src[ip] << 3); ip += 1; state = t & 3
        elif t >= 32:
            ln = t & 31
            if ln == 0:
                while src[ip] == 0: ln += 255; ip += 1
                ln += 31 + src[ip]; ip += 1
            ln += 2; v = src[ip] | src[ip + 1] << 8; ip += 2; dist = 1 + (v >> 2); state = v & 3
        else:
            ln = t & 7; hi = (t & 8) << 11
            if ln == 0:
                while src[ip] == 0: ln += 255; ip += 1
                ln += 7 + src[ip]; ip += 1
            ln += 2; v = src[ip] | src[ip + 1] << 8; ip += 2; state = v & 3
            if hi == 0 and (v >> 2) == 0: break              # end marker
            dist = 0x4000 + hi + (v >> 2)
        p = len(out) - dist
        if p < 0: raise ValueError('bad LZO distance')
        if dist >= ln: out += out[p:p + ln]
        else: out += (out[p:] * (ln // dist + 1))[:ln]
        if state: out += src[ip:ip + state]; ip += state
    if size is not None and len(out) != size: raise ValueError(f'LZO gave {len(out)}, wanted {size}')
    return bytes(out)


def _long(out, n):
    while n > 255: out.append(0); n -= 255
    out.append(n)


def compress(src):
    """Greedy LZO1X: matches of 4 bytes and more, up to 16 KB back, found through one hash table."""
    n = len(src); out = bytearray(); table = {}; ip = lit = 0; tail = -1       # tail: byte that holds a 1-3 literal count
    def literals(end):
        k = end - lit
        if not k: return
        if tail < 0 and not out and k <= 238: out.append(17 + k)
        elif k <= 3 and tail >= 0: out[tail] |= k
        elif k <= 18: out.append(k - 3)
        else: out.append(0); _long(out, k - 18)
        out.extend(src[lit:end])
    while ip + 4 <= n:
        key = src[ip:ip + 4]; p = table.get(key, -1); table[key] = ip
        if p < 0 or ip - p > 16384 or (tail < 0 and ip < 4): ip += 1 + ((ip - lit) >> 6); continue
        ln = 4; step = 64; room = n - ip
        while ln + step <= room and src[p + ln:p + ln + step] == src[ip + ln:ip + ln + step]: ln += step
        while ln < room and src[p + ln] == src[ip + ln]: ln += 1
        literals(ip)
        if ln <= 33: out.append(32 | (ln - 2))
        else: out.append(32); _long(out, ln - 33)
        tail = len(out); out += (ip - p - 1 << 2).to_bytes(2, 'little'); ip += ln; lit = ip
    literals(n); return bytes(out) + b'\x11\x00\x00'
