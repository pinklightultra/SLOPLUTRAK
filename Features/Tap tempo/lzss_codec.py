# Python port of the Okumura LZSS codec used by the PGM build pipeline.
N, F, THRESHOLD, NIL = 4096, 18, 2, 4096

def decode(src: bytes) -> bytes:
    text = bytearray(N + F - 1)
    r, flags, ip = N - F, 0, 0
    out = bytearray()
    while True:
        flags >>= 1
        if (flags & 0x100) == 0:
            if ip >= len(src): break
            flags = src[ip] | 0xFF00
            ip += 1
        if flags & 1:
            if ip >= len(src): break
            c = src[ip]; ip += 1
            out.append(c); text[r] = c; r = (r + 1) & (N - 1)
        else:
            if ip >= len(src): break
            i = src[ip]; ip += 1
            if ip >= len(src): break
            j = src[ip]; ip += 1
            i |= (j & 0xF0) << 4
            length = (j & 0x0F) + THRESHOLD + 1
            for k in range(length):
                c = text[(i + k) & (N - 1)]
                out.append(c); text[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)

def encode(src: bytes) -> bytes:
    text = bytearray(N + F - 1)
    lson = [NIL] * (N + 1)
    rson = [NIL] * (N + 257)
    dad = [NIL] * (N + 1)
    match_position = match_length = 0

    for i in range(N + 1, N + 257): rson[i] = NIL
    for i in range(N): dad[i] = NIL

    def insert_node(r):
        nonlocal match_position, match_length
        cmp = 1
        key = r
        p = N + 1 + text[key]
        rson[r] = lson[r] = NIL
        match_length = 0
        while True:
            if cmp >= 0:
                if rson[p] != NIL: p = rson[p]
                else:
                    rson[p] = r; dad[r] = p; return
            else:
                if lson[p] != NIL: p = lson[p]
                else:
                    lson[p] = r; dad[r] = p; return
            i = 1
            while i < F:
                cmp = text[key + i] - text[p + i]
                if cmp != 0: break
                i += 1
            if i > match_length:
                match_position = p
                match_length = i
                if i >= F: break
        dad[r] = dad[p]
        lson[r] = lson[p]
        rson[r] = rson[p]
        dad[lson[p]] = r
        dad[rson[p]] = r
        if rson[dad[p]] == p: rson[dad[p]] = r
        else: lson[dad[p]] = r
        dad[p] = NIL

    def delete_node(p):
        if dad[p] == NIL: return
        if rson[p] == NIL: q = lson[p]
        elif lson[p] == NIL: q = rson[p]
        else:
            q = lson[p]
            if rson[q] != NIL:
                while rson[q] != NIL: q = rson[q]
                rson[dad[q]] = lson[q]
                dad[lson[q]] = dad[q]
                lson[q] = lson[p]
                dad[lson[p]] = q
            rson[q] = rson[p]
            dad[rson[p]] = q
        dad[q] = dad[p]
        if rson[dad[p]] == p: rson[dad[p]] = q
        else: lson[dad[p]] = q
        dad[p] = NIL

    if not src: return b""
    code_buf = bytearray(17)
    code_buf_ptr, mask, s, r, ip = 1, 1, 0, N - F, 0
    length = min(F, len(src))
    text[r:r + length] = src[:length]
    ip += length
    for i in range(1, F + 1): insert_node(r - i)
    insert_node(r)
    out = bytearray()

    while length > 0:
        ml = min(match_length, length)
        if ml <= THRESHOLD:
            ml = 1
            code_buf[0] |= mask
            code_buf[code_buf_ptr] = text[r]
            code_buf_ptr += 1
        else:
            code_buf[code_buf_ptr] = match_position & 0xFF
            code_buf[code_buf_ptr + 1] = ((match_position >> 4) & 0xF0) | (ml - (THRESHOLD + 1))
            code_buf_ptr += 2
        mask = (mask << 1) & 0xFF
        if mask == 0:
            out.extend(code_buf[:code_buf_ptr])
            code_buf[0] = 0
            code_buf_ptr, mask = 1, 1
        last_match_length = ml
        i = 0
        while i < last_match_length and ip < len(src):
            c = src[ip]; ip += 1
            delete_node(s)
            text[s] = c
            if s < F - 1: text[s + N] = c
            s = (s + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            insert_node(r)
            i += 1
        while i < last_match_length:
            delete_node(s)
            s = (s + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            length -= 1
            if length: insert_node(r)
            i += 1
    if code_buf_ptr > 1: out.extend(code_buf[:code_buf_ptr])
    return bytes(out)
