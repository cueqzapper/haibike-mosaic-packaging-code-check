#!/usr/bin/env python3
"""Compare the EAN/UPC and the GS1 Digital Link QR code on packaging artwork with an article list.

usage: check.py LIST.csv        columns: sku,gtin,file   (file: png, jpg or pdf, relative to the list)
Offline. Never opens the link. Needs zbarimg; pdftoppm for PDF files.
Exit code: 0 = no findings, 1 = findings, 2 = the list could not be used.
"""
import csv, json, os, re, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit

NS = '{http://zbar.sourceforge.net/2008/barcode}'


def gtin_ok(g):
    """GTIN-8/12/13/14, ASCII digits, valid mod-10 check digit."""
    if not re.fullmatch(r'[0-9]{8}|[0-9]{12,14}', g):
        return False
    g = g.zfill(14)
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(g[:13]))
    return (10 - s % 10) % 10 == int(g[13])


def parse_link(text):
    """-> (14-digit GTIN or None, list of findings)"""
    out = []
    try:
        u = urlsplit(text.strip())
    except ValueError:
        return None, ['not_a_web_link']
    if u.scheme.lower() not in ('http', 'https') or not u.netloc:
        return None, ['not_a_web_link']
    if u.scheme.lower() == 'http':
        out.append('http_not_https')
    seg = [unquote(s) for s in u.path.split('/') if s]
    # The key may follow a company path, so take the first 01 that is followed by digits.
    idx = [i for i, s in enumerate(seg) if s in ('01', 'gtin')]
    if not idx:
        return None, out + ['no_gtin_key_01']
    good = [i for i in idx if i + 1 < len(seg) and re.fullmatch(r'[0-9]+', seg[i + 1])]
    if not good:
        return None, out + ['gtin_not_digits']
    i = good[0]
    g = seg[i + 1]
    # After the GTIN the path is key/value pairs. A second GTIN key makes the link ambiguous.
    if any(k in ('01', 'gtin') for k in seg[i + 2::2]):
        return None, out + ['gtin_key_repeated']
    if seg[i] == 'gtin':
        out.append('alphabetic_key_removed_from_standard')
    if len(g) != 14:
        out.append('gtin_not_14_digits')
    if not gtin_ok(g):
        return None, out + ['gtin_check_digit']
    return g.zfill(14), out


def _zbar(path):
    r = subprocess.run(['zbarimg', '-q', '--xml', path], capture_output=True, text=True)
    if r.returncode not in (0, 4):  # 4 = no symbol found
        raise RuntimeError('cannot read %s: %s' % (path, r.stderr.strip()[:200]))
    if not r.stdout.strip():
        return []
    return [(s.get('type'), s.find(NS + 'data').text or '') for s in ET.fromstring(r.stdout).iter(NS + 'symbol')]


def decode(path):
    if not path.lower().endswith('.pdf'):
        return _zbar(path)
    found = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['pdftoppm', '-r', '300', '-png', path, d + '/p'], check=True, capture_output=True)
        for f in sorted(os.listdir(d)):
            found += _zbar(os.path.join(d, f))
    return found


def check(gtin, path):
    if not gtin_ok(gtin):
        return ['list_gtin_invalid']
    if not os.path.isfile(path):
        return ['file_missing']
    want, out = gtin.zfill(14), []
    codes = decode(path)
    eans = {d for t, d in codes if t.startswith(('EAN', 'UPC'))}
    qrs = {d for t, d in codes if t == 'QR-Code'}
    if not eans:
        out.append('no_readable_ean')
    if any(e.zfill(14) != want for e in eans):
        out.append('ean_is_other_article')
    if not qrs:
        out.append('no_readable_qr')
    if len(qrs) > 1:
        out.append('different_qr_codes')
    for q in sorted(qrs):
        g, p = parse_link(q)
        out += p
        if g and g != want:
            out.append('qr_is_other_article')
    return sorted(set(out))


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    if not shutil.which('zbarimg'):
        print('zbarimg not found (package zbar or zbar-tools)', file=sys.stderr)
        return 2
    base, bad, seen = os.path.dirname(os.path.abspath(argv[1])), 0, {}
    try:
        with open(argv[1], newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f, strict=True)
            rows, head = list(reader), reader.fieldnames or []
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        print('list not usable: %s' % e, file=sys.stderr)
        return 2
    if not rows or not {'sku', 'gtin', 'file'} <= set(rows[0]):
        print('list needs the columns sku,gtin,file and at least one row', file=sys.stderr)
        return 2
    if len(set(head)) != len(head):
        print('list has a column twice: ' + ', '.join(sorted({h for h in head if head.count(h) > 1})), file=sys.stderr)
        return 2
    if any(None in r or None in r.values() for r in rows):
        print('list has a row with more or fewer fields than the header', file=sys.stderr)
        return 2
    for r in rows:
        sku, gtin, name = (r[k] or '' for k in ('sku', 'gtin', 'file'))
        gtin = gtin.strip()
        try:
            res = check(gtin, os.path.join(base, name))
        except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
            res = ['file_unreadable: ' + str(e)[:120]]
        k = gtin.zfill(14)
        if k in seen:
            res.append('same_gtin_as_' + seen[k])
        seen.setdefault(k, sku)
        bad += bool(res)
        print(json.dumps({'sku': sku, 'findings': res}, ensure_ascii=False))
    print('%d of %d articles with findings' % (bad, len(rows)), file=sys.stderr)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
