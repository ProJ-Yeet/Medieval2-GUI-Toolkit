"""A small PACK file for tests, in the container's layout (stored blocks)."""
import struct
from pathlib import Path

from unittransfer import gamepack


def write_pack(path: Path, files):
    """A PACK file holding ``files`` ({name: bytes}), every block stored."""
    names = list(files)
    blocks, firsts = [], []
    for name in names:
        firsts.append(len(blocks))
        data = files[name]
        blocks += [len(data[i:i + gamepack.BLOCK]) for i in range(0, len(data), gamepack.BLOCK)]

    def records(data_at):
        out, starts = b"", []
        for name, first in zip(names, firsts):
            starts.append(len(out))
            rec = struct.pack("<4I", data_at, first, len(files[name]), len(files[name]))
            rec += name.encode() + b"\0"
            out += rec + b"\0" * (-len(rec) % 4)
            data_at += len(files[name])
        return out, starts

    head = 24 + 4 * (len(names) - 1) + 4 * len(blocks)
    index, starts = records(head + len(records(0)[0]))
    path.write_bytes(b"PACK" + struct.pack("<HHIIII", 0, 3, len(names), len(index), len(blocks), 0)
                     + struct.pack(f"<{len(names) - 1}I", *starts[1:])
                     + struct.pack(f"<{len(blocks)}I", *blocks) + index
                     + b"".join(files[n] for n in names))
