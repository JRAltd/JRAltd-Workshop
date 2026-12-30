"""LZSS compression (and decompression for verification) for CoolLED M/U/UX.

Matches the firmware's exact ring-buffer parameters:
- Window size N = 512
- Max match length F = 18
- Threshold = 2 (minimum match length 3)
- Initial ring position = N - F = 494
- Flag byte: LSB-first (1 = literal byte, 0 = 2-byte match reference)
- Match encoding: [pos_low, ((pos >> 4) & 0xF0) | (length - 3)]
"""

from __future__ import annotations

N = 512
F = 18
THRESHOLD = 2
NIL = N


def lzss_compress(data: bytes) -> bytes:
    """Compress payload bytes using CoolLED's exact LZSS variant."""
    if not data:
        return b""

    length = len(data)
    enbuffer = bytearray(N + F + 1)
    lson = [0] * (N + 1)
    rson = [0] * (N + 257)
    dad = [0] * (N + 1)

    for i in range(N + 1, N + 257):
        rson[i] = NIL
    for i in range(N):
        dad[i] = NIL

    match_length = 0
    match_position = 0

    def insert_node(r: int) -> None:
        nonlocal match_length, match_position
        p = (enbuffer[r] & 0xFF) + N + 1
        lson[r] = NIL
        rson[r] = NIL
        match_length = 0
        cmp = 1

        while True:
            if cmp >= 0:
                if rson[p] == NIL:
                    rson[p] = r
                    dad[r] = p
                    return
                q = rson[p]
            else:
                if lson[p] == NIL:
                    lson[p] = r
                    dad[r] = p
                    return
                q = lson[p]

            p = q
            i = 1
            while i < F:
                cmp = (enbuffer[r + i] & 0xFF) - (enbuffer[p + i] & 0xFF)
                if cmp != 0:
                    break
                i += 1
            else:
                i = F

            if i > match_length:
                match_position = p
                match_length = i
                if i >= F:
                    dad[r] = dad[p]
                    lson[r] = lson[p]
                    rson[r] = rson[p]
                    dad[lson[p]] = r
                    dad[rson[p]] = r
                    parent = dad[p]
                    if rson[parent] == p:
                        rson[parent] = r
                    else:
                        lson[parent] = r
                    dad[p] = NIL
                    return

    def delete_node(p: int) -> None:
        if dad[p] == NIL:
            return
        if rson[p] == NIL:
            q = lson[p]
        elif lson[p] == NIL:
            q = rson[p]
        else:
            q = lson[p]
            if rson[q] != NIL:
                while rson[q] != NIL:
                    q = rson[q]
                parent = dad[q]
                rson[parent] = lson[q]
                dad[lson[q]] = dad[q]
                lson[q] = lson[p]
                dad[lson[p]] = q
            rson[q] = rson[p]
            dad[rson[p]] = q

        dad[q] = dad[p]
        parent = dad[p]
        if rson[parent] == p:
            rson[parent] = q
        else:
            lson[parent] = q
        dad[p] = NIL

    code_buf = bytearray(17)
    result = bytearray()

    s = N - F
    r = s
    input_pos = 0
    len_remaining = 0
    while len_remaining < F and input_pos < length:
        enbuffer[r + len_remaining] = data[input_pos]
        len_remaining += 1
        input_pos += 1

    if len_remaining == 0:
        return b""

    for i in range(1, F + 1):
        insert_node(s - i)
    insert_node(s)

    code_buf[0] = 0
    code_buf_idx = 1
    mask = 1
    code_buf_ptr = 0

    while True:
        if match_length > len_remaining:
            match_length = len_remaining

        if match_length <= THRESHOLD:
            match_length = 1
            code_buf[0] |= mask
            code_buf[code_buf_idx] = enbuffer[r]
            code_buf_idx += 1
        else:
            pos = match_position
            code_buf[code_buf_idx] = pos & 0xFF
            code_buf[code_buf_idx + 1] = ((pos >> 4) & 0xF0) | (match_length - 3)
            code_buf_idx += 2

        mask = (mask << 1) & 0xFF
        if mask == 0:
            result.extend(code_buf[:code_buf_idx])
            code_buf[0] = 0
            code_buf_idx = 1
            mask = 1

        last_match_length = match_length
        i = 0
        while i < last_match_length and input_pos < length:
            delete_node(code_buf_ptr)
            c = data[input_pos]
            enbuffer[code_buf_ptr] = c
            if code_buf_ptr < F - 1:
                enbuffer[code_buf_ptr + N] = c
            code_buf_ptr = (code_buf_ptr + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            insert_node(r)
            i += 1
            input_pos += 1

        while i < last_match_length:
            i += 1
            delete_node(code_buf_ptr)
            code_buf_ptr = (code_buf_ptr + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            len_remaining -= 1
            if len_remaining > 0:
                insert_node(r)

        if len_remaining <= 0:
            break

    if code_buf_idx > 1:
        result.extend(code_buf[:code_buf_idx])

    return bytes(result)


def lzss_decompress(data: bytes) -> bytes:
    """Decompress CoolLED LZSS stream (used for round-trip verification & testing)."""
    if not data:
        return b""

    ring = bytearray(N)
    r = N - F
    out = bytearray()
    idx = 0
    total = len(data)

    while idx < total:
        flags = data[idx]
        idx += 1
        for bit in range(8):
            if idx >= total:
                break
            if flags & (1 << bit):
                b = data[idx]
                idx += 1
                out.append(b)
                ring[r] = b
                r = (r + 1) & (N - 1)
            else:
                if idx + 1 >= total:
                    break
                low = data[idx]
                high = data[idx + 1]
                idx += 2
                pos = low | ((high & 0xF0) << 4)
                match_len = (high & 0x0F) + THRESHOLD + 1
                for k in range(match_len):
                    b = ring[(pos + k) & (N - 1)]
                    out.append(b)
                    ring[r] = b
                    r = (r + 1) & (N - 1)

    return bytes(out)
