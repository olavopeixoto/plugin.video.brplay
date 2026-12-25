"""QR codes drawn with the Python standard library only."""

import struct
import zlib

# GF(256) tables with primitive polynomial 0x11D for QR Reed-Solomon ECC
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]

_VERSIONS = (
    (1, 21, 19, 7, ()),
    (2, 25, 34, 10, (6, 18)),
    (3, 29, 55, 15, (6, 22)),
    (4, 33, 80, 20, (6, 26)),
)


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_encode(data, nsym):
    gen = [1]
    for i in range(nsym):
        ng = [0] * (len(gen) + 1)
        for j, coef in enumerate(gen):
            ng[j] ^= coef
            ng[j + 1] ^= _gf_mul(coef, _EXP[i])
        gen = ng
    res = list(data) + [0] * nsym
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _choose_version(byte_len):
    for spec in _VERSIONS:
        if byte_len <= spec[2] - 2:
            return spec
    raise ValueError('URL too long for QR v1-v4')


def _encode_data_codewords(raw, data_cw):
    bits = [0, 1, 0, 0]  # Byte mode
    for b in range(7, -1, -1):
        bits.append((len(raw) >> b) & 1)
    for byte in raw:
        for b in range(7, -1, -1):
            bits.append((byte >> b) & 1)
    max_bits = data_cw * 8
    bits.extend([0] * min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    codewords = []
    for i in range(0, len(bits), 8):
        val = 0
        for j in range(8):
            val = (val << 1) | bits[i + j]
        codewords.append(val)
    pads = (0xEC, 0x11)
    idx = 0
    while len(codewords) < data_cw:
        codewords.append(pads[idx % 2])
        idx += 1
    return codewords


def _bch_format_bits(ec_bits, mask):
    data = (ec_bits << 3) | mask
    rem = data << 10
    poly = 0x537
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= poly << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def _make_qr_matrix(text):
    raw = text.encode('utf-8')
    _, size, data_cw, ec_cw, align = _choose_version(len(raw))
    cw = _encode_data_codewords(raw, data_cw)
    ec = _rs_encode(cw, ec_cw)
    bits = []
    for byte in cw + ec:
        for b in range(7, -1, -1):
            bits.append((byte >> b) & 1)

    grid = [[None] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def set_func(r, c, val):
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = 1 if val else 0
            func[r][c] = True

    def draw_finder(r0, c0):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, in_outer and (on_border or in_center))

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    for r in align:
        for c in align:
            if (r == 6 and c == 6) or (r == 6 and c == size - 7) or (r == size - 7 and c == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    set_func(r + dr, c + dc, max(abs(dr), abs(dc)) != 1)

    for i in range(8, size - 8):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    set_func(size - 8, 8, True)

    for i in range(9):
        if i != 6:
            func[8][i] = True
            func[i][8] = True
    for i in range(8):
        func[8][size - 1 - i] = True
    for i in range(7):
        func[size - 1 - i][8] = True

    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not func[row][c]:
                    grid[row][c] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2

    def score_mask(mask_id):
        m = [row[:] for row in grid]
        for r in range(size):
            for c in range(size):
                if not func[r][c]:
                    if mask_id == 0:
                        flip = (r + c) % 2 == 0
                    elif mask_id == 1:
                        flip = r % 2 == 0
                    elif mask_id == 2:
                        flip = c % 3 == 0
                    else:
                        flip = (r + c) % 3 == 0
                    if flip:
                        m[r][c] ^= 1
        fmt = _bch_format_bits(0b01, mask_id)
        for i in range(6):
            m[8][i] = (fmt >> (14 - i)) & 1
        m[8][7] = (fmt >> 8) & 1
        m[8][8] = (fmt >> 7) & 1
        m[7][8] = (fmt >> 6) & 1
        for i in range(6):
            m[5 - i][8] = (fmt >> (5 - i)) & 1
        for i in range(7):
            m[size - 1 - i][8] = (fmt >> (14 - i)) & 1
        for i in range(8):
            m[8][size - 8 + i] = (fmt >> (7 - i)) & 1

        score = 0
        for r in range(size):
            run = 1
            for c in range(1, size):
                if m[r][c] == m[r][c - 1]:
                    run += 1
                    score += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if m[r][c] == m[r - 1][c]:
                    run += 1
                    score += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        return score, m

    return min((score_mask(mid) for mid in range(4)), key=lambda pair: pair[0])[1]


def save_qr_png(text, output_path, scale=10, border=4):
    """Write a scannable monochrome PNG QR code using only Python stdlib."""
    matrix = _make_qr_matrix(text)
    size = len(matrix)
    img_size = (size + border * 2) * scale

    white_row = b'\x00' + (b'\xff' * img_size)
    rows = [white_row] * (border * scale)
    pad = b'\xff' * (border * scale)
    for row in matrix:
        line = bytearray(pad)
        for cell in row:
            line.extend((b'\x00' if cell else b'\xff') * scale)
        line.extend(pad)
        packed = b'\x00' + bytes(line)
        rows.extend([packed] * scale)
    rows.extend([white_row] * (border * scale))

    _write_png(output_path, img_size, img_size, 0, b''.join(rows))


def save_solid_png(output_path, color, size=8):
    """Write a small image of one color, to stretch as a background."""
    _write_png(output_path, size, size, 2, (b'\x00' + bytes(color) * size) * size)


def _write_png(output_path, width, height, color_type, data):
    def chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack('>I', len(data)) + ctype + data + struct.pack('>I', crc)

    ihdr = struct.pack('>IIBBBBB', width, height, 8, color_type, 0, 0, 0)
    idat = zlib.compress(data, 9)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', idat) + chunk(b'IEND', b'')
    with open(output_path, 'wb') as fh:
        fh.write(png)
