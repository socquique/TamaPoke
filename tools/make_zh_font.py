#!/usr/bin/env python3
"""Build the subset Traditional Chinese fonts used by the firmware.

The input is the vendored, pinned GNU Unifont 16.0.04 BDF. GNU Unifont is
dual-licensed; this project uses it under SIL OFL 1.1 (tools/fonts/OFL-1.1.txt).
The 16 px BDF glyphs produce the 16 px font directly. A deterministic nearest-
neighbour transform produces the compact 12 px variant. Only ASCII plus glyphs
used by the ZHT UI and Gen-1 Taiwan names are emitted.

    python tools/make_zh_font.py

El codificador sigue el formato que lee Arduino_GFX (copia del de U8g2):
cabecera de 23 bytes, glifos < 256, tabla de busqueda unicode y glifos
unicode; cada glifo con ancho/alto/x/y/avance y los pixeles en RLE
(ceros, unos, bit de repeticion), bits empaquetados del menos significativo
al mas.
"""
import argparse
import gzip
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SOURCE = os.path.join(HERE, 'fonts', 'unifont-16.0.04.bdf.gz')
FONTS = [('u8g2_font_tp_zh16', 1, 1), ('u8g2_font_tp_zh12', 3, 4)]


# ---------------------------------------------------------------- BDF
def parse_bdf(path):
    """{codigo: (w, h, xoff, yoff, dx, filas)}; filas = lista de enteros (bit alto = izquierda)."""
    glyphs = {}
    enc = dx = None
    bbx = None
    rows = None
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, mode='rt', encoding='latin-1') as fh:
        for line in fh:
            p = line.split()
            if not p:
                continue
            if p[0] == 'STARTCHAR':
                enc, dx, bbx, rows = None, 0, None, None
            elif p[0] == 'ENCODING':
                enc = int(p[1])
            elif p[0] == 'DWIDTH':
                dx = int(p[1])
            elif p[0] == 'BBX':
                bbx = tuple(int(v) for v in p[1:5])
            elif p[0] == 'BITMAP':
                rows = []
            elif p[0] == 'ENDCHAR':
                if enc is not None and enc >= 0 and bbx:
                    w, h, xo, yo = bbx
                    nb = (w + 7) // 8 * 8
                    filas = [int(r, 16) >> (len(r) * 4 - nb) if len(r) * 4 >= nb else int(r, 16) << (nb - len(r) * 4)
                             for r in rows]
                    glyphs[enc] = (w, h, xo, yo, dx, [f >> (nb - w) for f in filas])
                rows = None
            elif rows is not None:
                rows.append(p[0])
    return glyphs


def trim(g):
    """Recorta filas y columnas vacias (ajustando x/y), como hace bdfconv."""
    w, h, xo, yo, dx, filas = g
    pix = [[(filas[r] >> (w - 1 - c)) & 1 for c in range(w)] for r in range(h)]
    ys = [r for r in range(h) if any(pix[r])]
    xs = [c for c in range(w) if any(pix[r][c] for r in range(h))]
    if not ys:
        return (0, 0, 0, 0, dx, [])
    r0, r1, c0, c1 = ys[0], ys[-1], xs[0], xs[-1]
    nw, nh = c1 - c0 + 1, r1 - r0 + 1
    sub = [row[c0:c1 + 1] for row in pix[r0:r1 + 1]]
    # la fila de abajo del BBX esta en yo; quitar filas por abajo sube el origen
    return (nw, nh, xo + c0, yo + (h - 1 - r1), dx, sub)


def scale(g, numerator, denominator):
    """Scale a BDF glyph deterministically, preserving its baseline."""
    if numerator == denominator:
        return g
    w, h, xo, yo, dx, pix = g
    rounded = lambda v: (v * numerator + (denominator // 2 if v >= 0 else -denominator // 2)) // denominator
    if not w or not h:
        return (0, 0, rounded(xo), rounded(yo), max(1, rounded(dx)), [])
    sw = max(1, (w * numerator + denominator // 2) // denominator)
    sh = max(1, (h * numerator + denominator // 2) // denominator)
    scaled = [[pix[min(h - 1, r * denominator // numerator)]
                  [min(w - 1, c * denominator // numerator)]
               for c in range(sw)] for r in range(sh)]
    return (sw, sh, rounded(xo), rounded(yo), max(1, rounded(dx)), scaled)


# ---------------------------------------------------------------- codificador U8g2
class Bits:
    def __init__(self):
        self.out = bytearray()
        self.acc = 0
        self.n = 0

    def put(self, val, cnt):
        for i in range(cnt):  # del menos significativo al mas
            self.acc |= ((val >> i) & 1) << self.n
            self.n += 1
            if self.n == 8:
                self.out.append(self.acc)
                self.acc = self.n = 0

    def bytes(self):
        return bytes(self.out) + (bytes([self.acc]) if self.n else b'')


def unsigned_bits(vals):
    m = max(vals) if vals else 0
    n = 1
    while m >= (1 << n):
        n += 1
    return n


def signed_bits(vals):
    n = 1
    while any(v < -(1 << (n - 1)) or v > (1 << (n - 1)) - 1 for v in vals):
        n += 1
    return n


def runs(pix):
    """Pares (ceros, unos) recorriendo filas de arriba abajo, de izquierda a derecha."""
    flat = [v for row in pix for v in row]
    out, i, n = [], 0, len(flat)
    while i < n:
        a = 0
        while i < n and flat[i] == 0:
            a, i = a + 1, i + 1
        b = 0
        while i < n and flat[i] == 1:
            b, i = b + 1, i + 1
        out.append((a, b))
    return out


def rle_pairs(pairs, m0, m1):
    """Parte los tramos demasiado largos para m0/m1 bits."""
    max0, max1 = (1 << m0) - 1, (1 << m1) - 1
    res = []
    for a, b in pairs:
        while a > max0:
            res.append((max0, 0))
            a -= max0
        while b > max1:
            res.append((a, max1))
            a, b = 0, b - max1
        res.append((a, b))
    return res


def encode_glyph(g, hdr, m0, m1):
    w, h, xo, yo, dx, pix = g
    bits = Bits()
    bits.put(w, hdr['bw'])
    bits.put(h, hdr['bh'])
    bits.put(xo + (1 << (hdr['bx'] - 1)), hdr['bx'])
    bits.put(yo + (1 << (hdr['by'] - 1)), hdr['by'])
    bits.put(dx + (1 << (hdr['bd'] - 1)), hdr['bd'])
    if w and h:
        pares = rle_pairs(runs(pix), m0, m1)
        i = 0
        while i < len(pares):
            a, b = pares[i]
            bits.put(a, m0)
            bits.put(b, m1)
            i += 1
            while i < len(pares) and pares[i] == (a, b):  # repeticion
                bits.put(1, 1)
                i += 1
            bits.put(0, 1)
    return bits.bytes()


def build_font(glyphs):
    """glyphs: {codigo: glifo recortado}. Devuelve los bytes de la fuente."""
    codes = sorted(glyphs)
    gs = [glyphs[c] for c in codes]
    hdr = {
        'bw': unsigned_bits([g[0] for g in gs]),
        'bh': unsigned_bits([g[1] for g in gs]),
        'bx': signed_bits([g[2] for g in gs]),
        'by': signed_bits([g[3] for g in gs]),
        'bd': signed_bits([g[4] for g in gs]),
    }
    best = None
    for m0 in range(2, 9):
        for m1 in range(2, 9):
            total = sum(len(encode_glyph(g, hdr, m0, m1)) for g in gs)
            if best is None or total < best[0]:
                best = (total, m0, m1)
    _, m0, m1 = best

    low = bytearray()
    pos_A = pos_a = None
    for c in [c for c in codes if c < 256]:
        if pos_A is None and c >= ord('A'):
            pos_A = len(low)
        if pos_a is None and c >= ord('a'):
            pos_a = len(low)
        data = encode_glyph(glyphs[c], hdr, m0, m1)
        assert len(data) + 2 <= 255, c
        low += bytes([c, len(data) + 2]) + data
    if pos_A is None:
        pos_A = len(low)
    if pos_a is None:
        pos_a = len(low)
    low += b'\x00\x00'

    # glifos unicode en grupos, con su tabla de busqueda
    uni = [c for c in codes if c >= 256]
    grupos, actual = [], []
    for c in uni:
        data = encode_glyph(glyphs[c], hdr, m0, m1)
        assert len(data) + 3 <= 255, c
        actual.append(bytes([c >> 8, c & 0xFF, len(data) + 3]) + data)
        if len(actual) == 64:
            grupos.append((c, b''.join(actual)))
            actual = []
    if actual:
        grupos.append((uni[-1], b''.join(actual)))
    tabla = bytearray()
    n_ent = len(grupos) + 1
    prev = None
    for i, (ultimo, blob) in enumerate(grupos):
        delta = 4 * n_ent if i == 0 else len(grupos[i - 1][1])
        tabla += bytes([delta >> 8, delta & 0xFF, ultimo >> 8, ultimo & 0xFF])
        prev = blob
    delta = len(prev) if prev is not None else 4 * n_ent
    tabla += bytes([delta >> 8, delta & 0xFF, 0xFF, 0xFF])
    uni_blob = bytes(tabla) + b''.join(b for _, b in grupos) + b'\x00\x00'

    def info(ch, top):
        g = glyphs.get(ord(ch))
        if not g:
            return 0
        return (g[1] + g[3]) if top else g[3]

    head = bytes([
        min(len(codes), 255), 0, m0, m1, hdr['bw'], hdr['bh'], hdr['bx'], hdr['by'], hdr['bd'],
        max(g[0] for g in gs), max(g[1] for g in gs),
        min(g[2] for g in gs) & 0xFF, min(g[3] for g in gs) & 0xFF,
        info('A', True) & 0xFF, info('g', False) & 0xFF, info('(', True) & 0xFF, info(')', False) & 0xFF,
        pos_A >> 8, pos_A & 0xFF, pos_a >> 8, pos_a & 0xFF, len(low) >> 8, len(low) & 0xFF,
    ])
    return head + bytes(low) + uni_blob


# ---------------------------------------------------------------- decodificador (para comprobar)
def decode_font(font, code):
    """Como Arduino_GFX: (w, h, x, y, dx, pixeles) del glifo, o None."""
    m0, m1, bw, bh, bx, by, bd = font[2], font[3], font[4], font[5], font[6], font[7], font[8]
    word = lambda p: (font[p] << 8) | font[p + 1]  # noqa: E731
    base = 23
    data = None
    if code < 256:
        p = base + (word(19) if code >= ord('a') else word(17) if code >= ord('A') else 0)
        while font[p + 1]:
            if font[p] == code:
                data = p + 2
                break
            p += font[p + 1]
    else:
        p = base + word(21)
        t = p
        while True:
            p += word(t)
            e = word(t + 2)
            t += 4
            if e >= code:
                break
        while True:
            e = word(p)
            if e == 0:
                break
            if e == code:
                data = p + 3
                break
            p += font[p + 2]
    if data is None:
        return None
    st = {'p': data, 'b': 0}

    def get(cnt):
        val = 0
        for i in range(cnt):
            val |= ((font[st['p']] >> st['b']) & 1) << i
            st['b'] += 1
            if st['b'] == 8:
                st['b'] = 0
                st['p'] += 1
        return val

    def sget(cnt):
        return get(cnt) - (1 << (cnt - 1))

    w, h, x, y, dx = get(bw), get(bh), sget(bx), sget(by), sget(bd)
    pix = [[0] * w for _ in range(h)]
    if w:
        cx = cy = 0

        def run(n, v):
            nonlocal cx, cy
            for _ in range(n):
                if cy < h:
                    pix[cy][cx] = v
                cx += 1
                if cx == w:
                    cx, cy = 0, cy + 1

        while True:
            a, b = get(m0), get(m1)
            while True:
                run(a, 0)
                run(b, 1)
                if not get(1):
                    break
            if cy >= h:
                break
    return (w, h, x, y, dx, pix)


# ---------------------------------------------------------------- caracteres usados
def used_chars():
    import test_i18n_formats as fmt
    from dex_names import LOCAL_NAMES

    with open(os.path.join(ROOT, 'i18n.cpp'), encoding='utf-8') as fh:
        src = fh.read()
    textos = []
    col = fmt.LANGS.index('ZHT')
    for tabla in ('STRINGS', 'MED_NAME', 'MED_LBL', 'MED_DSC'):
        textos += [lit[1:-1] for lit in fmt.extract_table(src, tabla, len(fmt.LANGS))[col]]
    textos += [n['zht'] for n in LOCAL_NAMES.values() if 'zht' in n]
    gyms = os.path.join(ROOT, 'gyms.h')  # lideres, ciudades y medallas (tools/gen_gyms.py)
    if os.path.exists(gyms):
        with open(gyms, encoding='utf-8') as fh:
            textos += re.findall(r'"((?:[^"\\]|\\.)*)"', fh.read())
    return sorted({ord(c) for t in textos for c in t if ord(c) > 126})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', default=SOURCE, help='pinned BDF or BDF.gz input')
    parser.add_argument('--output-header', default=os.path.join(ROOT, 'zhfont.h'))
    parser.add_argument('--output-chars', default=os.path.join(HERE, 'zh_font_chars.txt'))
    args = parser.parse_args()
    usados = used_chars()
    codes = list(range(32, 127)) + usados
    salida = ['#pragma once', '#include <stdint.h>', '',
              '// GENERADO por tools/make_zh_font.py desde GNU Unifont 16.0.04 (SIL OFL 1.1) - no editar.',
              '// Copyright (C) 1998-2025 Roman Czyborra, Paul Hardy, Qianqian Fang, Andrew Miller, Johnnie Weaver, David Corbett, Nils Moskopp, Rebecca Bettencourt, Minseo Lee, Ho-Seok Ee, et al. License: SIL Open Font License version 1.1 and GPLv2+: GNU GPL version 2 or later <http://gnu.org/licenses/gpl.html> with the GNU Font Embedding Exception.',
              f'// {len(usados)} caracteres no ASCII (lista en tools/zh_font_chars.txt) + ASCII 32-126.', '']
    todos = parse_bdf(args.source)
    for nombre, numerator, denominator in FONTS:
        faltan = [chr(c) for c in codes if c not in todos]
        if faltan:
            sys.exit(f'{args.source}: no tiene {"".join(faltan)}')
        sel = {c: scale(trim(todos[c]), numerator, denominator) for c in codes}
        font = build_font(sel)
        for c in codes:  # cada glifo se lee tal cual se escribio
            assert decode_font(font, c) == sel[c], (args.source, chr(c))
        salida.append(f'// GNU Unifont 16.0.04 at {16 * numerator // denominator}px: {len(font)} bytes')
        salida.append(f'static const uint8_t {nombre}[{len(font)}] = {{')
        for i in range(0, len(font), 24):
            salida.append('  ' + ', '.join(f'0x{b:02x}' for b in font[i:i + 24]) + ',')
        salida.append('};')
        salida.append('')
        print(f'{nombre}: {len(font)} bytes')
    with open(args.output_header, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(salida).rstrip() + '\n')
    with open(args.output_chars, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(''.join(chr(c) for c in usados) + '\n')
    print(f'{len(usados)} caracteres')


if __name__ == '__main__':
    main()
